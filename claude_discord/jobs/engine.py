"""Start private jobs when they are due and record how they end (ADR-0061).

Exactly one engine runs per database and per job folder; :mod:`.host` holds the locks. Everything
it decides is on disk before it acts, so a crash loses no result: a run whose end nobody saw is
``interrupted``, never a success, and is not repeated by itself.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from ..schedule_rules import iso
from . import logs, process, timing
from .definitions import NOTIFY_ALL, SETTLE_SECONDS, JobSpec, Loaded, Problem, load
from .process import Outcome
from .store import (
    CANCELLED,
    FAILED,
    INTERRUPTED,
    REQUEST_STOP,
    SUCCESS,
    JobStore,
)

logger = logging.getLogger(__name__)

SCAN_SECONDS = 5.0
#: Read everything again now and then: a parent folder's permissions change without a trace here.
FULL_SCAN_SECONDS = 60.0
PRUNE_SECONDS = 3_600.0
BEAT_SECONDS = 10.0
RETRY_SECONDS = 10

CAUSE_SCHEDULE, CAUSE_STARTUP = "schedule", "startup"
CAUSE_RETRY, CAUSE_HAND = "retry", "manual"
_STOPPED = "The engine stopped while this was running."
_LOST = "The engine ended without seeing how this run ended."


@dataclass
class _Active:
    task: asyncio.Task[None]
    group: str | None
    run_id: int
    #: Why it is being ended, when it is.
    stopping: str | None = None


@dataclass
class _Look:
    """What the clock says about one job."""

    plan: dict[str, Any]
    #: Since when a run is due; ``None`` when none is.
    due: float | None = None
    #: The latest useful start of that run and of its retries.
    deadline: float | None = None
    skipped: list[str] = field(default_factory=list)


def _minutes(schedule: timing.Schedule) -> str:
    return f"Not run: more than {schedule.max_delay_minutes} minutes late."


def view_of(spec: JobSpec) -> dict[str, Any]:
    """What the Console may show of a job. The command stays in the operator's file."""
    return {
        "name": spec.name,
        "group": spec.group,
        "file": spec.file,
        "rule": timing.rule(spec.schedules),
        "schedules": [timing.describe(schedule) for schedule in spec.schedules],
        "timeout_seconds": spec.timeout_seconds,
        "retries": spec.retries,
        "notify_on": spec.notify_on,
        "concurrency_group": spec.concurrency_group,
        "uses_ai": spec.uses_ai,
    }


class JobEngine:
    def __init__(
        self,
        store: JobStore,
        folder: Path,
        log_folder: Path,
        *,
        may_use: Callable[[Path], bool] = lambda _folder: True,
        settle: float = SETTLE_SECONDS,
        grace: float = process.STOP_SECONDS,
    ) -> None:
        self.store = store
        self.folder = folder
        self.log_folder = log_folder
        #: Whether this engine holds the job folder, so no other one runs the same files.
        self._may_use = may_use
        self._settle = settle
        self._grace = grace
        self.specs: dict[str, JobSpec] = {}
        self.active: dict[str, _Active] = {}
        self._texts: dict[str, str] = {}
        self._seen: object = None
        self._scan_at = self._full_at = self._prune_at = 0.0
        self._mark = ""
        self._closing = False
        #: Jobs that still wait for their run at the engine's start.
        self._starting: set[str] = set()

    # -- starting and stopping -----------------------------------------------------------------
    async def start(self, now: float) -> None:
        """Settle what an earlier engine left and read the files. The first tick starts work."""
        logs.make_folder(self.log_folder)
        self._mark = await self.store.meta("instance") or uuid.uuid4().hex
        await self.store.set_meta("instance", self._mark)
        await self._recover(now)
        # "Run now" meant the moment it was pressed, not whenever an engine comes back.
        await self.store.drop_requests()
        self._texts = await self.store.texts()
        # Without waiting for a fresh file to settle: its jobs would miss the engine's start.
        await self._reload(now, settle=0)
        states, today = await self.store.states(), datetime.fromtimestamp(now).date()
        self._starting = {
            job_id
            for job_id, spec in self.specs.items()
            if states[job_id]["enabled"]
            and any(
                schedule.on_startup
                and timing.allowed_on(schedule, today, states[job_id]["last_success"])
                for schedule in spec.schedules
            )
        }

    async def _recover(self, now: float) -> None:
        lost = await self.store.unfinished()
        if not lost:
            return
        found = await process.end_leftovers([self._run_mark(r["id"]) for r in lost], self._grace)
        if found:
            logger.warning("jobs: ended %d processes of interrupted runs", found)
        beat = await self.store.meta("beat") or 0.0
        for run in lost:
            # The last sign of life, not now: the machine may have been off for days.
            ended = min(max(beat, run["started_at"]), now)
            await self.store.finish(run["id"], INTERRUPTED, now=ended, error=_LOST)

    async def drain(self, seconds: float, hurry: asyncio.Event) -> None:
        """Start nothing more and let what runs finish, for *seconds* or until *hurry*.

        Stopping a job by its ID still works. What is left afterwards :meth:`close` interrupts.
        """
        self._closing = True
        owner = await self.store.meta("owner") or {}
        await self.store.set_meta("owner", {**owner, "stopping": True})
        loop = asyncio.get_running_loop()
        end = loop.time() + seconds
        while self.active and not hurry.is_set() and loop.time() < end:
            try:
                await self._requests()
                await self.beat(time.time())
            except Exception:
                logger.exception("jobs: the engine could not do its round while stopping")
            with suppress(TimeoutError):
                await asyncio.wait_for(hurry.wait(), min(1, max(end - loop.time(), 0)))

    async def close(self) -> None:
        """End every run and record it as interrupted."""
        self._closing = True
        tasks = []
        for active in self.active.values():
            self._end(active, INTERRUPTED)
            tasks.append(active.task)
        await asyncio.gather(*tasks, return_exceptions=True)
        for active in list(self.active.values()):  # Cancelled before their first step.
            await self.store.finish(active.run_id, INTERRUPTED, now=time.time(), error=_STOPPED)
        self.active.clear()

    @staticmethod
    def _end(active: _Active, reason: str) -> None:
        if active.stopping is None:
            active.stopping = reason
            active.task.cancel()

    def _run_mark(self, run_id: int) -> str:
        return f"{self._mark}-{run_id}"

    # -- the files -----------------------------------------------------------------------------
    def _look(self) -> object:
        """Changes whenever a file or its permissions do."""
        try:
            entries = [
                (entry.name, *_stamp(entry.stat()))
                for entry in os.scandir(self.folder)
                if entry.name.endswith(".toml")
            ]
            return _stamp(self.folder.stat()), sorted(entries)
        except OSError as exc:
            return type(exc).__name__, exc.errno

    def _load(self, now: float, settle: float) -> tuple[object, Loaded]:
        seen = self._look()
        if not self._may_use(self.folder):
            busy = Problem("", "Another engine runs the jobs of this folder. None run here.")
            return None, Loaded({}, (busy,), dict(self._texts))
        loaded = load(self.folder, self._texts, now=now, settle=settle)
        return seen, loaded

    async def _reload(self, now: float, settle: float | None = None) -> None:
        settle = self._settle if settle is None else settle
        if now < self._full_at and self._seen is not None:
            if await asyncio.to_thread(self._look) == self._seen:
                return
        else:
            self._full_at = now + FULL_SCAN_SECONDS
        started = time.time()
        seen, loaded = await asyncio.to_thread(self._load, now, settle)
        # A file changed just now may be read half-written, or again within the same time stamp.
        self._seen = seen if _quiet(seen, started, self._settle) else None
        problems = [asdict(problem) for problem in loaded.problems]
        if (
            loaded.jobs == self.specs
            and loaded.texts == self._texts
            and problems == await self.store.meta("problems")
        ):
            return
        await self.store.set_definitions(
            {job_id: view_of(spec) for job_id, spec in loaded.jobs.items()},
            loaded.texts,
            problems,
            paused=[job_id for job_id, spec in loaded.jobs.items() if not spec.enabled],
        )
        self.specs, self._texts = loaded.jobs, loaded.texts
        for problem in loaded.problems:
            logger.warning("jobs: %s: %s", problem.file or "folder", problem.message)
        logger.info("jobs: %d private jobs in force", len(self.specs))

    # -- planning ------------------------------------------------------------------------------
    @staticmethod
    def _planned(
        schedule: timing.Schedule, now: float, last_success: float | None
    ) -> dict[str, Any]:
        base = timing.next_run(schedule, now, last_success)
        delay = random.uniform(0, schedule.jitter_minutes * 60) if base is not None else 0
        return {
            "rule": schedule.fingerprint,
            "due": base + delay if base is not None else None,
        }

    def _plan(
        self, spec: JobSpec, state: dict[str, Any], now: float, *, used: bool = False
    ) -> _Look:
        """The next run per schedule and whether one is due. *used* starts it: plan beyond it."""
        look, limits = _Look({}), []
        for schedule in spec.schedules:
            entry = state["plan"].get(schedule.id)
            if entry is None or entry["rule"] != schedule.fingerprint:
                entry = self._planned(schedule, now, state["last_success"])
            elif entry["due"] is not None and entry["due"] <= now:
                today = datetime.fromtimestamp(now).date()
                over = timing.expired(schedule, entry["due"], now)
                limit = timing.deadline(schedule, entry["due"])
                late = limit is not None and now > limit
                # Asked again now: a run by hand may have succeeded since this was planned.
                soon = schedule.every_days is not None and not timing.allowed_on(
                    _only_count(schedule), today, state["last_success"]
                )
                if used or over or late or soon:
                    if not used and not soon:
                        look.skipped.append(
                            "Not run: its last day is over." if over else _minutes(schedule)
                        )
                    entry = self._planned(schedule, now, state["last_success"])
                else:
                    look.due = min(look.due or entry["due"], entry["due"])
                    limits.append(limit)
            look.plan[schedule.id] = entry
        if limits and None not in limits:
            look.deadline = max(limits)
        return look

    # -- one look at the clock -----------------------------------------------------------------
    async def tick(self, now: float) -> None:
        if now >= self._scan_at or self._scan_at > now + SCAN_SECONDS:
            self._scan_at = now + SCAN_SECONDS
            await self._reload(now)
        if now >= self._prune_at or self._prune_at > now + PRUNE_SECONDS:
            self._prune_at = now + PRUNE_SECONDS
            await self.store.prune()
            busy = {active.run_id for active in self.active.values()}
            await asyncio.to_thread(logs.prune, self.log_folder, busy, now)
        states = await self.store.states()
        asked = await self._requests()
        ready: list[tuple[float, str, str, int]] = []
        limits: dict[str, float | None] = {}
        for job_id, spec in self.specs.items():
            state = states.get(job_id)
            if state is None:
                continue
            if job_id in asked and job_id not in self.active:
                ready.append((0.0, job_id, CAUSE_HAND, 1))
                continue
            if not state["enabled"]:
                self._starting.discard(job_id)
                continue
            look = self._plan(spec, state, now)
            limits[job_id], skipped = look.deadline, look.skipped
            if job_id in self._starting and job_id not in self.active:
                ready.append((0.0, job_id, CAUSE_STARTUP, 1))
            elif job_id in self.active:
                # A time that passes during the job's own run is skipped, not queued.
                if look.due is not None:
                    look = self._plan(spec, state, now, used=True)
            elif look.due is not None:
                ready.append((look.due, job_id, CAUSE_SCHEDULE, 1))
            elif state["retry_at"] is not None and state["retry_at"] <= now:
                limits[job_id] = state["deadline"]
                if state["deadline"] is not None and now > state["deadline"]:
                    await self.store.skip_retry(
                        job_id, spec.name, "Not tried again: too late.", now
                    )
                else:
                    ready.append((state["retry_at"], job_id, CAUSE_RETRY, state["attempt"]))
            if look.plan != state["plan"]:
                await self.store.set_plan(
                    job_id, look.plan, name=spec.name, skipped=skipped, now=now
                )
                state["plan"] = look.plan
        # The longest waiting first, so nobody starves in a concurrency group.
        for _, job_id, cause, attempt in sorted(ready):
            limit = limits.get(job_id) if cause in (CAUSE_SCHEDULE, CAUSE_RETRY) else None
            await self._begin(self.specs[job_id], states[job_id], cause, attempt, now, limit)

    async def _requests(self) -> set[str]:
        asked = set()
        for request in await self.store.requests():
            job_id = request["job_id"]
            if request["action"] == REQUEST_STOP:
                if job_id in self.active:
                    self._end(self.active[job_id], CANCELLED)
                await self.store.drop_request(request["id"])
            elif job_id in self.specs and job_id not in self.active:
                asked.add(job_id)
            else:
                await self.store.drop_request(request["id"])
        return asked

    async def _begin(
        self,
        spec: JobSpec,
        state: dict[str, Any],
        cause: str,
        attempt: int,
        now: float,
        deadline: float | None,
    ) -> None:
        busy = {active.group for active in self.active.values() if active.group is not None}
        if self._closing or spec.id in self.active or spec.concurrency_group in busy:
            return
        by_hand = cause == CAUSE_HAND
        plan = None if by_hand else self._plan(spec, state, now, used=True).plan
        run_id = await self.store.begin(
            spec.id, spec.name, cause, attempt=attempt, now=now, plan=plan, by_hand=by_hand
        )
        self._starting.discard(spec.id)
        if run_id is None:
            return
        # A job run by hand while it is paused gets one attempt, like a paused routine.
        retries = spec.retries if state["enabled"] else 0
        for name in spec.pass_env:
            if name not in os.environ:
                logger.warning("jobs: %s: pass_env names %s, which is not set", spec.id, name)
        task = asyncio.create_task(self._run(spec, run_id, attempt, retries, deadline))
        self.active[spec.id] = _Active(task, spec.concurrency_group, run_id)

    async def _run(
        self, spec: JobSpec, run_id: int, attempt: int, retries: int, deadline: float | None
    ) -> None:
        finish = partial(self.store.finish, run_id, notify_all=spec.notify_on == NOTIFY_ALL)
        try:
            try:
                outcome = await process.execute(
                    spec.command,
                    cwd=spec.working_dir,
                    env=process.environment(self._run_mark(run_id), spec.pass_env),
                    log_file=logs.log_path(self.log_folder, run_id),
                    timeout_seconds=spec.timeout_seconds,
                    grace=self._grace,
                )
            except asyncio.CancelledError:
                reason = self.active[spec.id].stopping or INTERRUPTED
                await finish(
                    reason,
                    now=time.time(),
                    error=_STOPPED if reason == INTERRUPTED else None,
                )
                return
            except Exception as exc:
                logger.exception("jobs: %s could not be run", spec.id)
                outcome = Outcome(FAILED, error=f"The engine failed: {type(exc).__name__}.")
            now = time.time()
            retry_at = now + RETRY_SECONDS * 2 ** (attempt - 1)
            again = outcome.status != SUCCESS and attempt <= retries
            if deadline is not None and retry_at > deadline:
                again = False  # Too late to be of use: this failure is the final one.
            await finish(
                outcome.status,
                now=now,
                exit_code=outcome.exit_code,
                error=outcome.error,
                retry_at=retry_at if again else None,
                deadline=deadline,
            )
            if outcome.status == SUCCESS:
                await self._replan(spec, now)
        except Exception:
            # The row stays "running"; the next start turns it into "interrupted".
            logger.exception("jobs: the result of %s could not be stored", spec.id)
        finally:
            self.active.pop(spec.id, None)

    async def _replan(self, spec: JobSpec, now: float) -> None:
        """A success moves the schedules that count days since the last one."""
        counted = {s.id for s in spec.schedules if s.every_days is not None}
        state = (await self.store.states()).get(spec.id)
        if not counted or state is None:
            return
        kept = {key: entry for key, entry in state["plan"].items() if key not in counted}
        look = self._plan(spec, {**state, "plan": kept}, now)
        await self.store.set_plan(spec.id, look.plan, name=spec.name, skipped=look.skipped, now=now)

    # -- the loop ------------------------------------------------------------------------------
    async def beat(self, now: float) -> None:
        await self.store.set_meta("beat", now)

    async def serve(self, stop: asyncio.Event) -> None:
        """Look at the clock every second until *stop*; the heartbeat follows real work only."""
        beaten = 0.0
        while not stop.is_set():
            now = time.time()
            try:
                await self.tick(now)
                if not 0 <= now - beaten < BEAT_SECONDS:
                    await self.beat(now)
                    beaten = now
            except Exception:
                # No heartbeat either, so an outside check notices when this goes on.
                logger.exception("jobs: the engine could not do its round at %s", iso(now))
            try:
                await asyncio.wait_for(stop.wait(), 1)
            except TimeoutError:
                continue


def _only_count(schedule: timing.Schedule) -> timing.Schedule:
    """Only the count of days: a missed Monday may be caught up on a Tuesday."""
    return timing.Schedule(id=schedule.id, every_days=schedule.every_days)


def _stamp(info: os.stat_result) -> tuple[int, ...]:
    return info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_ino


def _quiet(seen: object, now: float, settle: float) -> bool:
    """Whether every change in *seen* is old enough for its time stamp to tell it from a new one."""
    if not isinstance(seen, tuple) or not isinstance(seen[0], tuple):
        return False
    folder, entries = seen
    newest = max([folder[1], *(entry[2] for entry in entries)])
    return newest / 1e9 < now - max(settle, 1.0)
