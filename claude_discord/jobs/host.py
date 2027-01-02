"""Which process runs the private jobs: the Console, or ``ccdb jobs serve`` (ADR-0061).

The system's own file locks decide, and it frees them when a process dies, so there is neither a
moment with two engines nor a stale lock. One lock belongs to the database. The other is on the job
folder itself: a second relay with a database of its own must not run the same files again.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .engine import BEAT_SECONDS, JobEngine
from .store import JobStore

logger = logging.getLogger(__name__)

DIR_ENV, HOST_ENV = "CCDB_JOBS_DIR", "CCDB_JOBS_HOST"
HOST_CONSOLE, HOST_PROCESS, HOST_AUTO = "console", "process", "auto"
#: Without a heartbeat for this long, the engine counts as stopped.
STALE_SECONDS = 90.0
#: A notice older than this is no news any more.
NOTICE_SECONDS = 86_400.0

STATE_UNUSED, STATE_RUNNING, STATE_STOPPED = "unused", "running", "stopped"


class HostError(RuntimeError):
    """This process cannot run the jobs; the message says who does or what to change."""


@dataclass(frozen=True)
class JobPaths:
    folder: Path
    database: Path
    lock: Path
    logs: Path

    @classmethod
    def beside(cls, relay_db: str | Path, env: Mapping[str, str] | None = None) -> JobPaths:
        """The files that belong to the relay database *relay_db*."""
        env = os.environ if env is None else env
        base = Path(relay_db).absolute()
        chosen = env.get(DIR_ENV, "").strip()
        folder = Path(chosen).expanduser().absolute() if chosen else base.parent / "jobs.d"
        return cls(
            folder=folder,
            database=base.with_name(base.name + ".jobs"),
            lock=base.with_name(base.name + ".jobs.lock"),
            logs=base.with_name(base.name + ".job-logs"),
        )

    def used(self) -> bool:
        """Whether there is, or was, anything to run. Otherwise no file is created at all."""
        if self.database.exists():
            return True
        try:
            return any(self.folder.glob("*.toml"))
        except OSError:
            return False


def wanted_host(env: Mapping[str, str] | None = None) -> str:
    value = (os.environ if env is None else env).get(HOST_ENV, "").strip().lower() or HOST_AUTO
    if value not in (HOST_AUTO, HOST_CONSOLE, HOST_PROCESS):
        raise HostError(f"{HOST_ENV} must be {HOST_CONSOLE} or {HOST_PROCESS}, not {value!r}")
    return value


# -- the locks ---------------------------------------------------------------------------------
def _try_lock(descriptor: int) -> bool:
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


class _Locks:
    """Held until :meth:`release` or the end of the process. Not inherited by commands."""

    def __init__(self) -> None:
        self._database: int | None = None
        self._folder: int | None = None

    def take_database(self, path: Path) -> bool:
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        if not _try_lock(descriptor):
            os.close(descriptor)
            return False
        self._database = descriptor
        return True

    def take_folder(self, folder: Path) -> bool:
        """Hold *folder* as it is now, also after it was replaced; True when it is ours.

        Windows cannot lock a folder. There, each deployment needs a job folder of its own.
        """
        if os.name != "posix":
            return True
        try:
            descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            return True  # Nothing to run from here. Reading it reports why.
        if self._folder is not None and os.path.sameopenfile(descriptor, self._folder):
            os.close(descriptor)
            return True
        if not _try_lock(descriptor):
            os.close(descriptor)
            return False
        if self._folder is not None:
            os.close(self._folder)
        self._folder = descriptor
        return True

    def release(self) -> None:
        for descriptor in (self._folder, self._database):
            if descriptor is not None:
                os.close(descriptor)
        self._database = self._folder = None


# -- running and watching ----------------------------------------------------------------------
@asynccontextmanager
async def hosting(paths: JobPaths, host: str) -> AsyncIterator[JobEngine]:
    """Own the jobs for as long as this is open, or raise :class:`HostError`."""
    paths.database.parent.mkdir(parents=True, exist_ok=True)
    locks = _Locks()
    if not locks.take_database(paths.lock):
        raise HostError(await _owner_text(paths))
    try:
        async with JobStore(paths.database).open(create=True) as store:
            engine = JobEngine(store, paths.folder, paths.logs, may_use=locks.take_folder)
            now = time.time()
            try:
                await engine.start(now)
                await store.set_meta("owner", {"host": host, "pid": os.getpid(), "since": now})
                await engine.beat(now)
                yield engine
            finally:
                await engine.close()
                # A clean end is known at once. A crash shows when the heartbeat gets old.
                await store.set_meta("beat", 0.0)
    finally:
        locks.release()


async def _owner_text(paths: JobPaths) -> str:
    owner = None
    if paths.database.exists():
        async with JobStore(paths.database).open() as store:
            owner = await store.meta("owner")
    if not owner:
        return "Another process runs the private jobs."
    name = "The Console" if owner["host"] == HOST_CONSOLE else "ccdb jobs serve"
    text = f"{name} (process {owner['pid']}) runs the private jobs."
    if owner["host"] == HOST_CONSOLE:
        text += f" To run them here, set {HOST_ENV}={HOST_PROCESS} for it and restart it first."
    return text


async def status(store: JobStore, now: float | None = None) -> dict[str, Any]:
    """Whether an engine is at work, by its heartbeat."""
    now = time.time() if now is None else now
    owner, beat = await store.meta("owner"), await store.meta("beat") or 0.0
    alive = abs(now - beat) <= STALE_SECONDS
    return {
        "state": STATE_RUNNING if alive else STATE_STOPPED,
        "host": owner["host"] if owner else None,
        "since": owner["since"] if owner and alive else None,
        # Asked to stop: it starts nothing more and waits for what runs.
        "stopping": bool(alive and owner and owner.get("stopping")),
        "beat": beat or None,
        "problems": await store.meta("problems") or [],
    }


#: ``(job ID, job name, status)``; the ID is ``None`` when the engine itself stopped.
Tell = Callable[[str | None, str, str], Awaitable[None]]


class FailureEvents(Protocol):
    """Where a job's failure goes besides the notification."""

    async def ready(self) -> bool: ...

    def publish(self, run: dict[str, Any]) -> None: ...


class ConsoleJobs:
    """The Console's side: run the jobs when nobody else should, show and control them always."""

    def __init__(self, relay_db: str, tell: Tell, events: FailureEvents | None = None) -> None:
        self.paths = JobPaths.beside(relay_db) if relay_db != ":memory:" else None
        self._tell = tell
        self._events = events
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        #: Why this Console does not run the jobs, when nobody does.
        self.reason: str | None = None
        self._was_alive = False

    def start(self) -> None:
        if self.paths is not None and self._task is None:
            self._task = asyncio.create_task(self._watch())

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            await self._task
            self._task = None

    @asynccontextmanager
    async def store(self) -> AsyncIterator[JobStore | None]:
        """The shared record, or ``None`` when this relay has never had a private job."""
        if self.paths is None or not self.paths.database.exists():
            yield None
            return
        async with JobStore(self.paths.database).open() as store:
            yield store

    async def _pause(self) -> None:
        with suppress(TimeoutError):
            await asyncio.wait_for(self._stop.wait(), BEAT_SECONDS / 2)

    async def _watch(self) -> None:
        while not self._stop.is_set():
            try:
                if self.paths is not None and self.paths.used():
                    await self._host_or_look(self.paths)
            except HostError as exc:
                if self.reason != str(exc):  # Asked again every few seconds.
                    logger.info("jobs: %s", exc)
                self.reason = str(exc)
                await self._tell_for_another()
            except Exception:
                self.reason = "The private jobs could not be started. The relay's log says why."
                logger.exception("jobs: the engine could not run in the Console")
            await self._pause()

    async def _should_host(self) -> bool:
        wanted = wanted_host()
        if wanted != HOST_AUTO:
            return wanted == HOST_CONSOLE
        async with self.store() as store:
            owner = await store.meta("owner") if store is not None else None
        # Whoever moved the jobs out of the Console did so because they are long. While that
        # process restarts, the Console must not take them back.
        return owner is None or owner["host"] != HOST_PROCESS

    async def _host_or_look(self, paths: JobPaths) -> None:
        if await self._should_host():
            async with hosting(paths, HOST_CONSOLE) as engine:
                self.reason = None
                logger.info("jobs: the Console runs the private jobs")
                notices = asyncio.create_task(self._keep_telling(engine.store))
                try:
                    await engine.serve(self._stop)
                finally:
                    await notices
            return
        async with self.store() as store:
            if store is None:
                self.reason = "ccdb jobs serve has not run yet."
                return
            state = await status(store)
            alive = state["state"] == STATE_RUNNING
            self.reason = (
                None
                if alive
                else "ccdb jobs serve is not running, so no private job starts. Start it again, "
                f"or set {HOST_ENV}={HOST_CONSOLE} and restart the Console."
            )
            if self._was_alive and not alive:
                await self._say(None, "", STATE_STOPPED)
            self._was_alive = alive
            await self._tell_new(store)

    async def _keep_telling(self, store: JobStore) -> None:
        while not self._stop.is_set():
            try:
                await self._tell_new(store)
            except Exception:
                logger.exception("jobs: the notifications could not be sent")
            await self._pause()

    async def _tell_for_another(self) -> None:
        """Another process runs the jobs although this Console should: still report for it."""
        try:
            async with self.store() as store:
                if store is not None:
                    await self._tell_new(store)
        except Exception:
            logger.exception("jobs: the notifications could not be sent")

    async def _raise_failures(self, store: JobStore) -> None:
        if self._events is None:
            return
        failures = await store.failures()
        if not failures or not await self._events.ready():
            return
        for run in failures:
            await store.raised(run["job_id"], run["id"])  # First the mark, as below.
            try:
                self._events.publish(run)
            except Exception:
                logger.exception("jobs: the failure of %s could not be raised", run["job_id"])

    async def _tell_new(self, store: JobStore) -> None:
        await self._raise_failures(store)
        for run in await store.notices():
            # First the mark: a notification that is lost is better than one every few seconds.
            await store.noticed(run["id"])
            if (run["finished_at"] or 0) >= time.time() - NOTICE_SECONDS:
                await self._say(run["job_id"], run["job_name"], run["status"])

    async def _say(self, job_id: str | None, name: str, state: str) -> None:
        logger.info("jobs: %s: %s", job_id or "engine", state)
        try:
            async with asyncio.timeout(10):
                await self._tell(job_id, name, state)
        except Exception:
            logger.warning("jobs: a notification could not be sent")
