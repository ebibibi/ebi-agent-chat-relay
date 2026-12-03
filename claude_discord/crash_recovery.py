"""Resume turns that a crash (SIGKILL, OOM) cut off, without resuming them forever.

The clean-shutdown path (``ClaudeChatCog.cog_unload``) and this one meet in
``pending_resumes``: a crashed turn is turned into the same kind of row a clean
shutdown would have written, so the startup resume loop, its delete-before-spawn
guarantee and its handling of console and headless deployments apply unchanged.

Three rules decide what happens to a turn found by ``take_orphans``:

1. A thread that already has a pending resume was shut down cleanly (or asked
   for its own restart); that row wins and the crash row is dropped.
2. A turn whose process went silent more than the resume TTL ago (default
   5 minutes, the same window as ``pending_resumes``) is not run again on its
   own — after a long outage the user may have moved on. The thread is told.
3. A turn that already crashed the bot ``max_resumes`` times in a row is not
   run again either; a turn that kills the process every time would otherwise
   restart it in a loop. The thread is told.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import uuid
from dataclasses import dataclass, field
from typing import Any

from .database.inflight_repo import InflightTurn, InflightTurnRepository

logger = logging.getLogger(__name__)

#: ``pending_resumes.reason`` for a turn recovered after the process died.
CRASH_RESUME_REASON = "crash_recovery"

#: Automatic resumes of the same turn in a row before ccdb stops and asks.
DEFAULT_MAX_CRASH_RESUMES = 2

#: How often a live process refreshes its in-flight rows.
HEARTBEAT_SECONDS = 60.0

#: Pauses between background retries of a turn record that hit a locked
#: database (issue #1534). Each attempt also waits up to the connection timeout.
BEGIN_RETRY_DELAYS: tuple[float, ...] = (1.0, 2.0, 4.0, 8.0, 15.0)


def _is_lock_error(exc: BaseException) -> bool:
    """True for SQLite's transient write-contention errors (locked / busy)."""
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    message = str(exc).lower()
    return "locked" in message or "busy" in message


_PROMPT_EXCERPT_CHARS = 800


@dataclass(frozen=True)
class CrashNotice:
    """A crashed turn that is not resumed automatically, and why."""

    thread_id: int
    #: ``"stale"`` (silent longer than the TTL) or ``"limit"`` (crashed too often).
    reason: str
    crash_count: int


@dataclass
class CrashRecoveryPlan:
    """What startup recovery decided."""

    #: thread_id -> crash count to carry into the resumed turn.
    resumed: dict[int, int] = field(default_factory=dict)
    notices: list[CrashNotice] = field(default_factory=list)


def crash_resume_prompt(original_prompt: str | None, attempt: int, max_resumes: int) -> str:
    """The prompt that continues a turn the crash cut off."""
    excerpt = (original_prompt or "").strip()
    if len(excerpt) > _PROMPT_EXCERPT_CHARS:
        excerpt = excerpt[:_PROMPT_EXCERPT_CHARS] + "…"
    quoted = (
        f"\n\nThe message that turn was handling:\n> {excerpt.replace(chr(10), chr(10) + '> ')}"
    )
    return (
        "The bot process was killed (for example out of memory) while this turn was "
        "running, so it ended without a clean shutdown. "
        "Check what was already done, report where things stand, then continue. "
        f"This is automatic resume {attempt} of at most {max_resumes}: if this work "
        "may be what is crashing the bot (large memory use, a runaway process), "
        "stop and tell the user instead of repeating it. "
        "⚠️ Before making any code changes, commits, or PRs, re-confirm with the user "
        "that they want you to proceed." + (quoted if excerpt else "")
    )


def crash_notice_text(notice: CrashNotice) -> str:
    """What the thread is told when its crashed turn is not resumed automatically."""
    if notice.reason == "limit":
        why = (
            f"It has stopped the bot {notice.crash_count} times in a row, "
            "so it was not restarted automatically."
        )
    else:
        why = "The bot was down for a while, so it was not restarted automatically."
    return (
        "⚠️ **The bot stopped unexpectedly while this thread was working.** "
        f"{why} Reply here to continue."
    )


async def plan_crash_recovery(
    *,
    inflight: InflightTurnRepository,
    resumes: Any,
    sessions: Any,
    boot_id: str,
    ttl_seconds: float,
    max_resumes: int = DEFAULT_MAX_CRASH_RESUMES,
) -> CrashRecoveryPlan:
    """Turn the rows a dead process left into pending resumes or notices."""
    plan = CrashRecoveryPlan()
    orphans = await inflight.take_orphans(boot_id)
    if not orphans:
        return plan
    already_pending = {p.thread_id for p in await resumes.get_pending()}
    for turn in orphans:
        if turn.thread_id in already_pending:
            continue
        attempt = turn.crash_count + 1
        if attempt > max_resumes:
            plan.notices.append(CrashNotice(turn.thread_id, "limit", turn.crash_count))
        elif turn.silent_seconds > ttl_seconds:
            plan.notices.append(CrashNotice(turn.thread_id, "stale", turn.crash_count))
        else:
            await _mark_resume(turn, resumes, sessions, attempt, max_resumes)
            plan.resumed[turn.thread_id] = attempt
    logger.warning(
        "Crash recovery: %d turn(s) left by a dead process (%d resumed, %d not)",
        len(orphans),
        len(plan.resumed),
        len(plan.notices),
    )
    return plan


async def _mark_resume(
    turn: InflightTurn, resumes: Any, sessions: Any, attempt: int, max_resumes: int
) -> None:
    # The session id saved while the turn streamed is newer than the one it
    # started with (a new thread starts with none).
    session_id = turn.session_id
    try:
        record = await sessions.get(turn.thread_id)
        if record is not None and record.session_id:
            session_id = record.session_id
    except Exception:
        logger.warning("Crash recovery: no session record for thread %d", turn.thread_id)
    await resumes.mark(
        turn.thread_id,
        session_id=session_id,
        reason=CRASH_RESUME_REASON,
        resume_prompt=crash_resume_prompt(turn.prompt, attempt, max_resumes),
    )


class InflightTracker:
    """The cog's handle on ``inflight_turns``: one per process, never raises.

    Bookkeeping must not cost the user a turn, so every database error is
    logged and swallowed — the worst case is the pre-existing behaviour (a
    crashed turn is not resumed).

    A record that fails only because another connection holds the write lock
    is retried in the background (``begin_retry_delays``) instead of being
    dropped, without delaying the turn. ``end`` and a newer ``begin`` for the
    same thread cancel and await that retry first, so a finished or replaced
    turn is never written back afterwards.
    """

    def __init__(
        self,
        inflight: InflightTurnRepository,
        *,
        boot_id: str | None = None,
        max_resumes: int = DEFAULT_MAX_CRASH_RESUMES,
        begin_retry_delays: tuple[float, ...] = BEGIN_RETRY_DELAYS,
    ) -> None:
        self._inflight = inflight
        self.boot_id = boot_id or uuid.uuid4().hex
        self.max_resumes = max_resumes
        self._carried: dict[int, int] = {}
        self._recovered = False
        self._begin_retry_delays = begin_retry_delays
        self._pending: dict[int, asyncio.Task[None]] = {}

    async def begin(self, thread_id: int, *, session_id: str | None, prompt: str | None) -> None:
        """Record a starting turn, carrying the crash count of a resumed one."""
        await self._cancel_pending(thread_id)
        record = {
            "boot_id": self.boot_id,
            "session_id": session_id,
            "prompt": prompt,
            "crash_count": self._carried.pop(thread_id, 0),
        }
        try:
            await self._inflight.begin(thread_id, **record)
        except Exception as exc:
            if _is_lock_error(exc) and self._begin_retry_delays:
                logger.info(
                    "In-flight turn of thread %d hit a locked database; retrying", thread_id
                )
                self._pending[thread_id] = asyncio.create_task(
                    self._retry_begin(thread_id, record),
                    name=f"inflight-begin-retry-{thread_id}",
                )
                return
            logger.warning("Could not record in-flight turn of thread %d", thread_id, exc_info=True)

    async def _retry_begin(self, thread_id: int, record: dict[str, Any]) -> None:
        """Retry a locked-out record with backoff; give up with a warning."""
        try:
            for delay in self._begin_retry_delays:
                await asyncio.sleep(delay)
                try:
                    await self._inflight.begin(thread_id, **record)
                except Exception as exc:
                    if _is_lock_error(exc):
                        continue
                    logger.warning(
                        "Could not record in-flight turn of thread %d", thread_id, exc_info=True
                    )
                    return
                logger.info("Recorded in-flight turn of thread %d after retrying", thread_id)
                return
            logger.warning(
                "Could not record in-flight turn of thread %d: database stayed locked "
                "after %d retries; a crash during this turn will not be resumed",
                thread_id,
                len(self._begin_retry_delays),
            )
        finally:
            if self._pending.get(thread_id) is asyncio.current_task():
                self._pending.pop(thread_id, None)

    async def _cancel_pending(self, thread_id: int) -> None:
        """Stop a background retry and wait until it can no longer write."""
        task = self._pending.pop(thread_id, None)
        if task is None or task.done():
            return
        task.cancel()
        # asyncio.wait neither re-raises the task's CancelledError nor swallows
        # a cancellation of the caller itself.
        await asyncio.wait([task])

    async def wait_pending(self) -> None:
        """Wait for every background retry to finish (tests, orderly shutdown)."""
        tasks = list(self._pending.values())
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def end(self, thread_id: int) -> None:
        """Forget a finished turn."""
        await self._cancel_pending(thread_id)
        try:
            await self._inflight.end(thread_id, boot_id=self.boot_id)
        except Exception:
            logger.warning("Could not clear in-flight turn of thread %d", thread_id, exc_info=True)

    async def recover_once(
        self, *, resumes: Any, sessions: Any, ttl_seconds: float
    ) -> CrashRecoveryPlan:
        """Run startup recovery the first time only (``on_ready`` fires on every reconnect)."""
        if self._recovered:
            return CrashRecoveryPlan()
        self._recovered = True
        try:
            plan = await plan_crash_recovery(
                inflight=self._inflight,
                resumes=resumes,
                sessions=sessions,
                boot_id=self.boot_id,
                ttl_seconds=ttl_seconds,
                max_resumes=self.max_resumes,
            )
        except Exception:
            logger.error("Crash recovery failed", exc_info=True)
            return CrashRecoveryPlan()
        self._carried.update(plan.resumed)
        return plan

    async def heartbeat_forever(self, interval: float = HEARTBEAT_SECONDS) -> None:
        """Keep this process's rows fresh until cancelled."""
        while True:
            await asyncio.sleep(interval)
            try:
                await self._inflight.heartbeat(self.boot_id)
            except Exception:
                logger.warning("In-flight heartbeat failed", exc_info=True)
