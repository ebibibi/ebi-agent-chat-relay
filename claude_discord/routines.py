"""Explicit, in-process, non-AI routines. No discovery or invocation by path."""

import asyncio
import json
import logging
import re
import sqlite3
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Any, Literal

import aiosqlite
from aiohttp import web

Handler = Callable[[], Awaitable[Literal["success", "pending", "failed"] | None]]
Notify = Callable[[str, str], Awaitable[None]]
logger = logging.getLogger(__name__)
NOT_USABLE = "This job cannot be used here at the moment."


@dataclass(frozen=True)
class Routine:
    handler: Handler
    name: str
    interval_seconds: int
    timeout_seconds: int
    retries: int
    enabled: bool


_registry: dict[str, Routine] = {}


def _register(
    registry: dict[str, Routine],
    job_id: str,
    handler: Handler,
    *,
    name: str,
    interval_seconds: int,
    timeout_seconds: int = 60,
    retries: int = 0,
    enabled: bool = False,
) -> None:
    """Register once at trusted application startup, before the Console starts."""
    if not re.fullmatch("[a-z][a-z0-9_-]{0,63}", job_id) or job_id in registry:
        raise ValueError("Invalid or duplicate routine ID")
    if (
        not callable(handler)
        or not isinstance(name, str)
        or not 1 <= len(name.strip()) <= 120
        or type(enabled) is not bool
    ):
        raise ValueError("Invalid routine")
    for value, low, high in (
        (interval_seconds, 10, 31536000),
        (timeout_seconds, 1, 86400),
        (retries, 0, 5),
    ):
        if type(value) is not int or not low <= value <= high:
            raise ValueError("Invalid routine schedule")
    registry[job_id] = Routine(handler, name, interval_seconds, timeout_seconds, retries, enabled)


def register_routine(
    job_id: str,
    handler: Handler,
    *,
    name: str,
    interval_seconds: int,
    timeout_seconds: int = 60,
    retries: int = 0,
    enabled: bool = False,
) -> None:
    """Register trusted application-wide routines before starting the Console."""
    _register(
        _registry,
        job_id,
        handler,
        name=name,
        interval_seconds=interval_seconds,
        timeout_seconds=timeout_seconds,
        retries=retries,
        enabled=enabled,
    )


def _iso(timestamp: float | None) -> str | None:
    return datetime.fromtimestamp(timestamp, UTC).isoformat() if timestamp is not None else None


class Engine:
    """One exclusive SQLite owner. Persist the running marker before dispatch."""

    def __init__(self, path: str, notify: Notify):
        self.path = ":memory:" if str(path) == ":memory:" else str(path) + ".routines"
        self.unavailable = False
        self.notify = notify
        self.jobs: dict[str, Routine] = {}
        # Built-ins capture a particular server. Never share them across instances.
        self.builtins: dict[str, Routine] = {}
        self.add = partial(_register, self.builtins)
        #: Built-ins that need something optional: whether they can be used right now.
        self.guards: dict[str, Callable[[], Awaitable[bool]]] = {}
        self.state: dict[str, dict[str, Any]] = {}
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.active: dict[str, asyncio.Task[Any]] = {}
        self.lock = asyncio.Lock()
        self.db: aiosqlite.Connection
        self.closing = False
        self._stop_timer = asyncio.Event()
        self._timer: asyncio.Task[None] | None = None

    @asynccontextmanager
    async def open(self) -> AsyncIterator[None]:
        if _registry.keys() & self.builtins.keys():
            raise ValueError("Routine ID reserved for a Console feature")
        self.jobs = {**_registry, **self.builtins}
        if not self.jobs:
            yield
            return
        async with aiosqlite.connect(self.path, timeout=0, isolation_level=None) as db:
            self.db = db
            await db.execute("PRAGMA locking_mode=EXCLUSIVE")
            await db.execute("BEGIN EXCLUSIVE")
            await db.execute(
                "CREATE TABLE IF NOT EXISTS routines(id TEXT PRIMARY KEY, state TEXT NOT NULL)"
            )
            await db.commit()
            for key, job in self.jobs.items():
                records = list(
                    await db.execute_fetchall("SELECT state FROM routines WHERE id=?", (key,))
                )
                state = (
                    json.loads(records[0][0])
                    if records
                    else {
                        "enabled": job.enabled,
                        "due": time.time() + job.interval_seconds if job.enabled else None,
                        "attempt": 1,
                        "history": [],
                    }
                )
                if state["history"] and state["history"][0]["status"] == "running":
                    state["history"][0].update(status="interrupted", finished_at=_iso(time.time()))
                    state.update(
                        due=time.time() + job.interval_seconds if state["enabled"] else None,
                        attempt=1,
                    )
                    alerted = state.get("alerted", False)
                    state["alerted"] = True
                    await self._save(key, state)
                    if not alerted:
                        await self._alert(key, "interrupted")
                else:
                    if state["attempt"] > job.retries + 1:
                        state.update(
                            attempt=1,
                            due=time.time() + job.interval_seconds if state["enabled"] else None,
                        )
                    await self._save(key, state)
            try:
                yield
            finally:
                async with self.lock:
                    self.closing = True
                    for task in self.active.values():
                        task.cancel()
                await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    async def _save(self, key: str, state: dict[str, Any]) -> None:
        await self.db.execute(
            "INSERT OR REPLACE INTO routines VALUES (?,?)", (key, json.dumps(state))
        )
        self.state[key] = state

    async def _alert(self, key: str, status: str) -> None:
        logger.warning("Routine %s: %s", key, status)
        try:
            async with asyncio.timeout(10):
                await self.notify(key, status)
        except Exception:
            logger.warning("Routine alert unavailable for %s", key)

    async def rows(self) -> list[dict[str, Any]]:
        async with self.lock:
            return [
                dict(
                    id=k,
                    name=j.name,
                    interval_seconds=j.interval_seconds,
                    timeout_seconds=j.timeout_seconds,
                    retries=j.retries,
                    enabled=self.state[k]["enabled"],
                    running=k in self.active,
                    next_run_at=_iso(self.state[k]["due"]),
                    history=self.state[k]["history"],
                )
                for k, j in self.jobs.items()
            ]

    async def enable(self, key: str, enabled: bool) -> None:
        async with self.lock:
            state = self.state[key]
            if state["enabled"] != enabled:
                due = (
                    time.time() + self.jobs[key].interval_seconds
                    if enabled and key not in self.active
                    else None
                )
                await self._save(key, dict(state, enabled=enabled, due=due, attempt=1))
            if not enabled and key in self.active:
                self.active[key].cancel()

    async def tick(self, now: float) -> None:
        for key in self.jobs:
            await self.run(key, now)

    async def run(self, key: str, now: float | None = None) -> bool:
        async with self.lock:
            state = self.state[key]
            if self.closing or key in self.tasks or key in self.active:
                return False
            if now is not None and (state["due"] is None or state["due"] > now):
                return False
            attempt = 1 if now is None else state["attempt"]
            entry = dict(
                status="running", started_at=_iso(time.time()), finished_at=None, attempt=attempt
            )
            await self._save(key, dict(state, due=None, history=[entry, *state["history"][:19]]))
            self.active[key] = asyncio.create_task(self._invoke(self.jobs[key]))
            self.tasks[key] = asyncio.create_task(self._finish(key, attempt))
            return True

    async def _invoke(self, job: Routine) -> str:
        deadline = asyncio.timeout(job.timeout_seconds)
        try:
            async with deadline:
                result = await job.handler()
            if deadline.expired():
                return "timeout"
            if result is None or result == "success":
                return "success"
            return "pending" if result == "pending" else "failed"
        except TimeoutError:
            return "timeout"
        except Exception:
            return "failed"

    async def _finish(self, key: str, attempt: int) -> None:
        try:
            try:
                status = await self.active[key]
            except asyncio.CancelledError:
                status = "cancelled"
            async with self.lock:
                job = self.jobs[key]
                state = self.state[key]
                history = state["history"]
                entry = dict(history[0], status=status, finished_at=_iso(time.time()))
                failed = status in ("failed", "timeout")
                retry = failed and state["enabled"] and attempt <= job.retries
                # Only success proves recovery. Keep the incident open through
                # pending review, cancellation, retries and process restarts.
                alerted = state.get("alerted", False)
                alert = failed and not retry and not alerted
                delay = 10 * 2 ** (attempt - 1) if retry else job.interval_seconds
                due = time.time() + delay if state["enabled"] else None
                await self._save(
                    key,
                    dict(
                        state,
                        due=due,
                        alerted=(alerted or alert) and status != "success",
                        attempt=attempt + 1 if retry else 1,
                        history=[entry, *history[1:]],
                    ),
                )
                del self.active[key]
            if alert:
                await self._alert(key, status)
        except Exception:
            logger.error("Could not finalize routine %s; dispatch suspended", key)
        finally:
            self.tasks.pop(key, None)

    async def lifecycle(self, app: web.Application) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            try:
                await stack.enter_async_context(self.open())
            except sqlite3.OperationalError as error:
                if getattr(error, "sqlite_errorcode", None) not in (
                    sqlite3.SQLITE_BUSY,
                    sqlite3.SQLITE_LOCKED,
                ):
                    raise
                logger.warning("Routines unavailable: another process holds the database lock")
                self.unavailable = True
                yield
                return
            try:
                yield
            finally:
                self._stop_timer.set()
                if self._timer is not None:
                    await self._timer

    def start_timer(self) -> None:
        """Dispatch only after the Console has successfully bound its listener."""
        if self.unavailable or not self.jobs or self._timer is not None:
            return
        self._timer = asyncio.create_task(self._timer_loop())

    async def _timer_loop(self) -> None:
        while not self._stop_timer.is_set():
            try:
                await self.tick(time.time())
            except Exception:
                logger.error("Routine dispatch unavailable")
            with suppress(TimeoutError):
                await asyncio.wait_for(self._stop_timer.wait(), 1)

    def register(self, app: web.Application, prefix: str) -> None:
        app.cleanup_ctx.append(self.lifecycle)
        url = prefix + "/automation/routines"
        app.router.add_get(url, self.list_jobs)
        app.router.add_put(url + "/{key}", self.change)
        app.router.add_post(url + "/{key}/run", self.change)

    async def list_jobs(self, request: web.Request) -> web.Response:
        if self.unavailable:
            return web.json_response({"error": "Routine database busy"}, status=503)
        rows = await self.rows()
        # No switch that cannot work. One that is on stays, so that it can be switched off.
        shown = [row for row in rows if row["enabled"] or await self._usable(row["id"])]
        return web.json_response({"routines": shown})

    async def _usable(self, key: str) -> bool:
        guard = self.guards.get(key)
        return guard is None or await guard()

    async def change(self, request: web.Request) -> web.Response:
        if self.unavailable:
            return web.json_response({"error": "Routine database busy"}, status=503)
        key = request.match_info["key"]
        if key not in self.jobs:
            return web.json_response({"error": "Unknown routine"}, status=404)
        try:
            data = await request.json()
        except (ValueError, RecursionError):
            data = None
        starts = data == {} if request.method == "POST" else data == {"enabled": True}
        if starts and not await self._usable(key):
            return web.json_response({"error": NOT_USABLE}, status=409)
        if (
            request.method == "PUT"
            and isinstance(data, dict)
            and set(data) == {"enabled"}
            and type(data["enabled"]) is bool
        ):
            await self.enable(key, data["enabled"])
        elif request.method == "POST" and data == {}:
            if not await self.run(key):
                return web.json_response({"error": "Routine busy"}, status=409)
        else:
            return web.json_response({"error": "Invalid routine request"}, status=400)
        return web.json_response({"ok": True})
