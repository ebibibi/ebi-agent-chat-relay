"""Session slot scheduler — the concurrency limit, with a queue people can steer.

``MAX_CONCURRENT_SESSIONS`` used to be a bare ``asyncio.Semaphore``: first come,
first served, and nothing anyone could do about it.  When every slot is busy
the operator usually knows better than arrival order — *this* thread is urgent,
*that* long-running one can wait.  This module keeps the same limit but makes
the queue reorderable:

- **prioritize**: a waiting run jumps ahead of every non-prioritized waiter.
- **defer**: a waiting run steps back behind everyone else and starts on its
  own once nobody is ahead of it.
- **pause**: a *running* session is interrupted to free its slot and re-queued
  as deferred, so it resumes automatically (same CLI session, via ``--resume``)
  when a slot is free again.  Pausing is refused when nobody is waiting —
  freeing a slot nobody will take only restarts the same session at once.
- **hold**: no waiter starts, however many slots are free.  A reserved
  restart holds the queue so the running sessions can finish while new
  requests wait; each waiter keeps the prompt it would run, so the queue can
  be carried across the restart (see ``restart_reservation``).

The scheduler is frontend-neutral and lives in one process-wide instance so
every entry point (chat, scheduler, webhooks, REST ingest) shares one limit,
exactly as the semaphore did.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import IntEnum

logger = logging.getLogger(__name__)


#: Bounds for a limit changed at runtime (from a UI or the REST API).
MIN_SLOTS = 1
MAX_SLOTS = 32


class SlotPriority(IntEnum):
    """Queue order. Higher starts first; equal priority keeps arrival order."""

    DEFERRED = -1
    NORMAL = 0
    PRIORITIZED = 1


@dataclass
class SlotEntry:
    """One run that holds, or is waiting for, a session slot."""

    thread_key: int
    label: str
    seq: int
    priority: SlotPriority = SlotPriority.NORMAL
    running: bool = False
    pause_requested: bool = False
    resumed_from_pause: bool = False
    # What this run would send if it had to start over in a new process.
    resume_prompt: str | None = None
    enqueued_at: float = field(default_factory=time.time)
    started_at: float | None = None
    on_pause: Callable[[], Awaitable[None]] | None = None
    _granted: asyncio.Future[None] | None = None


@dataclass(frozen=True)
class SlotInfo:
    """Read-only view of an entry, for UIs and the REST API."""

    thread_key: int
    label: str
    running: bool
    priority: SlotPriority
    position: int | None
    resumed_from_pause: bool
    pause_requested: bool
    since: float

    def as_dict(self) -> dict[str, object]:
        return {
            "thread_id": str(self.thread_key),
            "label": self.label,
            "state": "running" if self.running else "waiting",
            "priority": self.priority.name.lower(),
            "position": self.position,
            "resumed_from_pause": self.resumed_from_pause,
            "pause_requested": self.pause_requested,
            "since": self.since,
        }


class SlotActionError(Exception):
    """A queue action that cannot apply to the thread's current state."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


class SessionSlotScheduler:
    """Concurrency limiter whose waiting queue can be reordered at runtime."""

    def __init__(self, max_slots: int, *, allowed_user_ids: set[int] | None = None) -> None:
        if max_slots < 1:
            raise ValueError("max_slots must be >= 1")
        self._max_slots = max_slots
        # Who may steer the queue from a frontend. ``None`` = everyone who can
        # reach the bot, the same rule as /skill.
        self._allowed_user_ids = allowed_user_ids
        self._running: list[SlotEntry] = []
        self._waiting: list[SlotEntry] = []
        self._seq = itertools.count()
        self._held = False
        # Turns whose CLI run has ended (slot released) but whose end-of-turn
        # work — outcome markers, completion checks, result delivery — is still
        # going. A reserved restart waits for these too (see ``begin_finishing``).
        self._finishing: dict[int, int] = {}

    @property
    def max_slots(self) -> int:
        return self._max_slots

    def set_max_slots(self, value: int) -> None:
        """Change the limit at runtime.

        Raising it starts waiting runs at once; lowering it never interrupts a
        running session — the extra ones simply finish before anyone new starts.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("max_slots must be an integer")
        if not MIN_SLOTS <= value <= MAX_SLOTS:
            raise ValueError(f"max_slots must be {MIN_SLOTS}..{MAX_SLOTS}")
        if value != self._max_slots:
            logger.info("Slot limit: %d -> %d", self._max_slots, value)
        self._max_slots = value
        self._dispatch()

    @property
    def running_count(self) -> int:
        return len(self._running)

    @property
    def finishing_count(self) -> int:
        """Turns that gave their slot back but are still wrapping up."""
        return sum(self._finishing.values())

    def begin_finishing(self, thread_key: int) -> Callable[[], None]:
        """Mark a turn as wrapping up; returns an idempotent function that ends it.

        Call it just before releasing the slot, so there is no moment in which
        the turn is neither running nor finishing. ``running_count == 0`` alone
        let a reserved restart cut a turn between its last answer and its
        bookkeeping, and the cut turn was then resumed with a needless
        "the bot restarted" prompt.
        """
        self._finishing[thread_key] = self._finishing.get(thread_key, 0) + 1
        done = False

        def end() -> None:
            nonlocal done
            if done:
                return
            done = True
            left = self._finishing.get(thread_key, 0) - 1
            if left > 0:
                self._finishing[thread_key] = left
            else:
                self._finishing.pop(thread_key, None)

        return end

    @property
    def held(self) -> bool:
        """True while no waiter may start (a restart is pending)."""
        return self._held

    def hold(self) -> None:
        """Stop starting waiters. Running sessions are not touched."""
        if not self._held:
            logger.info("Slot queue: held (no new run starts)")
        self._held = True

    def unhold(self) -> None:
        """Start waiters again, filling every free slot."""
        if self._held:
            logger.info("Slot queue: hold released")
        self._held = False
        self._dispatch()

    def is_authorized(self, user_id: int) -> bool:
        """Whether a frontend user may reorder or pause sessions."""
        return self._allowed_user_ids is None or user_id in self._allowed_user_ids

    # ------------------------------------------------------------------
    # Acquire / release
    # ------------------------------------------------------------------

    def would_wait(
        self, priority: SlotPriority = SlotPriority.NORMAL, *, thread_key: int | None = None
    ) -> bool:
        """True if a new run with ``priority`` could not start right now."""
        if self._held or len(self._running) >= self._max_slots:
            return True
        if thread_key is not None and self.is_running(thread_key):
            return True
        return any(
            w.priority >= priority and not self.is_running(w.thread_key) for w in self._waiting
        )

    async def acquire(
        self,
        thread_key: int,
        *,
        label: str = "",
        priority: SlotPriority = SlotPriority.NORMAL,
        resumed_from_pause: bool = False,
        resume_prompt: str | None = None,
    ) -> SlotEntry:
        """Wait for a slot and return the entry that now holds it.

        Cancellation while waiting removes the entry from the queue; if the
        slot was granted in the same tick it is handed on, never leaked.
        """
        loop = asyncio.get_running_loop()
        entry = SlotEntry(
            thread_key=thread_key,
            label=label or str(thread_key),
            seq=next(self._seq),
            priority=priority,
            resumed_from_pause=resumed_from_pause,
            resume_prompt=resume_prompt,
            _granted=loop.create_future(),
        )
        self._waiting.append(entry)
        self._dispatch()
        try:
            await entry._granted  # type: ignore[misc]
        except asyncio.CancelledError:
            if entry in self._waiting:
                self._waiting.remove(entry)
            elif entry.running:
                self.release(entry)
            raise
        return entry

    def release(self, entry: SlotEntry) -> None:
        """Give the slot back and start the next eligible waiter."""
        if entry in self._running:
            self._running.remove(entry)
        entry.running = False
        entry.on_pause = None
        self._dispatch()

    def _ordered_waiting(self) -> list[SlotEntry]:
        return sorted(self._waiting, key=lambda e: (-e.priority, e.seq))

    def _dispatch(self) -> None:
        if self._held:
            return
        while len(self._running) < self._max_slots and self._waiting:
            # Different entry points (e.g. chat and scheduler) can submit the
            # same conversation. Never give its CLI session two writers, and
            # let unrelated conversations pass a blocked follow-up.
            nxt = next(
                (e for e in self._ordered_waiting() if not self.is_running(e.thread_key)), None
            )
            if nxt is None:
                return
            self._waiting.remove(nxt)
            nxt.running = True
            nxt.started_at = time.time()
            self._running.append(nxt)
            if nxt._granted is not None and not nxt._granted.done():
                nxt._granted.set_result(None)

    # ------------------------------------------------------------------
    # Queue actions
    # ------------------------------------------------------------------

    def _find_waiting(self, thread_key: int) -> SlotEntry | None:
        return next((e for e in self._waiting if e.thread_key == thread_key), None)

    def _find_running(self, thread_key: int) -> SlotEntry | None:
        return next((e for e in self._running if e.thread_key == thread_key), None)

    def _require_waiting(self, thread_key: int) -> SlotEntry:
        entry = self._find_waiting(thread_key)
        if entry is not None:
            return entry
        if self._find_running(thread_key) is not None:
            raise SlotActionError("already_running", "This thread is already running.")
        raise SlotActionError("not_queued", "This thread is not waiting for a slot.")

    def prioritize(self, thread_key: int) -> SlotEntry:
        """Move a waiting run ahead of every non-prioritized waiter."""
        entry = self._require_waiting(thread_key)
        entry.priority = SlotPriority.PRIORITIZED
        logger.info("Slot queue: prioritized thread %d", thread_key)
        self._dispatch()
        return entry

    def defer(self, thread_key: int) -> SlotEntry:
        """Move a waiting run behind everyone else; it still starts on its own."""
        entry = self._require_waiting(thread_key)
        entry.priority = SlotPriority.DEFERRED
        logger.info("Slot queue: deferred thread %d", thread_key)
        return entry

    async def pause(self, thread_key: int) -> SlotEntry:
        """Interrupt a running session so its slot goes to the queue.

        The caller that owns the run sees ``pause_requested`` once the
        interrupted stream ends and re-queues the session as deferred.
        """
        entry = self._find_running(thread_key)
        if entry is None:
            if self._find_waiting(thread_key) is not None:
                raise SlotActionError(
                    "not_running", "This thread is still waiting; use defer instead."
                )
            raise SlotActionError("not_running", "This thread is not running.")
        if entry.pause_requested:
            raise SlotActionError("already_pausing", "This thread is already being paused.")
        if entry.on_pause is None:
            raise SlotActionError("not_pausable", "This run cannot be paused.")
        if self._held:
            raise SlotActionError(
                "held",
                "A restart is pending, so a freed slot would stay empty. "
                "Let this run finish, or use Stop to end it.",
            )
        if not self._waiting:
            raise SlotActionError(
                "nothing_waiting",
                "No other session is waiting for a slot, so pausing would only "
                "restart this one. Use Stop to end it instead.",
            )
        entry.pause_requested = True
        logger.info("Slot queue: pausing thread %d", thread_key)
        await entry.on_pause()
        return entry

    async def stop(self, thread_key: int) -> SlotEntry:
        """Interrupt a running session for good: unlike pause, it is not re-queued."""
        entry = self._find_running(thread_key)
        if entry is None:
            raise SlotActionError("not_running", "This thread is not running.")
        if entry.on_pause is None:
            raise SlotActionError("not_stoppable", "This run cannot be stopped.")
        logger.info("Slot queue: stopping thread %d", thread_key)
        await entry.on_pause()
        return entry

    def is_running(self, thread_key: int) -> bool:
        """Whether *thread_key* holds a slot right now."""
        return self._find_running(thread_key) is not None

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def position(self, thread_key: int) -> int | None:
        """1-based queue position of a waiting thread, or None."""
        for index, entry in enumerate(self._ordered_waiting(), start=1):
            if entry.thread_key == thread_key:
                return index
        return None

    def is_waiting(self, thread_key: int) -> bool:
        """Whether *thread_key* is queued (not running)."""
        return self._find_waiting(thread_key) is not None

    def waiting_entries(self) -> list[SlotEntry]:
        """The queue in the order it would start."""
        return self._ordered_waiting()

    def snapshot(self) -> list[SlotInfo]:
        """Running entries (oldest first) followed by the queue in start order."""
        running = [
            SlotInfo(
                thread_key=e.thread_key,
                label=e.label,
                running=True,
                priority=e.priority,
                position=None,
                resumed_from_pause=e.resumed_from_pause,
                pause_requested=e.pause_requested,
                since=e.started_at or e.enqueued_at,
            )
            for e in self._running
        ]
        waiting = [
            SlotInfo(
                thread_key=e.thread_key,
                label=e.label,
                running=False,
                priority=e.priority,
                position=index,
                resumed_from_pause=e.resumed_from_pause,
                pause_requested=False,
                since=e.enqueued_at,
            )
            for index, e in enumerate(self._ordered_waiting(), start=1)
        ]
        return running + waiting


# ---------------------------------------------------------------------------
# Process-wide instance
# ---------------------------------------------------------------------------
_scheduler: SessionSlotScheduler | None = None


def configure_session_slots(
    max_slots: int, *, allowed_user_ids: set[int] | None = None
) -> SessionSlotScheduler:
    """Create the process-wide scheduler. Called once from ``setup_bridge()``."""
    global _scheduler  # noqa: PLW0603
    _scheduler = SessionSlotScheduler(max_slots, allowed_user_ids=allowed_user_ids)
    return _scheduler


def get_session_slots() -> SessionSlotScheduler | None:
    """The process-wide scheduler, or None when no limit was configured."""
    return _scheduler


def set_session_slots(scheduler: SessionSlotScheduler | None) -> None:
    """Replace the process-wide scheduler (tests and embedders)."""
    global _scheduler  # noqa: PLW0603
    _scheduler = scheduler
