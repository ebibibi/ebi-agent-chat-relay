"""SchedulerCog — SQLite-backed periodic Claude Code task executor.

Design:
- Tasks are stored in ``scheduled_tasks`` DB table and registered via REST API
  (Claude Code calls POST /api/tasks from within a chat session).
- A single 30-second master loop checks for due tasks and spawns them.
- ``discord.ext.tasks`` is used only for the master loop — individual tasks
  are not @tasks.loop decorated (they are runtime-dynamic).
- Claude handles all domain logic (what to check, how to deduplicate).
  ccdb only manages scheduling.

See: Issue #90, CLAUDE.md §Key Design Decisions #7-9.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import AbstractAsyncContextManager, nullcontext
from typing import TYPE_CHECKING, Any

from discord.ext import commands, tasks

from claude_code_core.frontend import ConversationSurface, Notice, NoticeLevel

from .. import anonymize_policy
from ..backend_settings import session_is_resumable
from ..conversation_reach import frontend_router
from ..cross_backend_handoff import ConversationHistoryReader, carry_history_across_backends
from ..database.task_run_repo import (
    STATUS_CANCELLED,
    STATUS_FAILED,
    STATUS_INTERRUPTED,
    STATUS_SUCCESS,
    STATUS_WAITING,
    TRIGGER_MANUAL,
    TRIGGER_SCHEDULE,
)
from ..frontend import DiscordFrontend
from ..scheduled_marker import ScheduledThreadMarker
from ._run_helper import run_claude_with_config
from .event_processor import _backend_name_from_runner
from .headless_backend import build_headless_runner
from .run_config import RunConfig, RunReport

if TYPE_CHECKING:
    from claude_code_core.backend import SessionBackend
    from claude_code_core.frontend import SessionFrontend

    from ..backend_factory import BackendFactory
    from ..backend_settings import BackendSettings
    from ..database.repository import SessionRecord, SessionRepository
    from ..database.task_repo import TaskRepository
    from ..database.wait_repo import WaitRepository
    from ..pause_offer import PauseOffers

logger = logging.getLogger(__name__)

# How often the master loop wakes up to check for due tasks.
MASTER_LOOP_INTERVAL_SECONDS = 30


def run_status(report: RunReport) -> tuple[str, str | None]:
    """How a run ended, as (status, error). Never "success" without the runner's word for it."""
    if report.error:
        return STATUS_FAILED, report.error
    if report.asked:
        return STATUS_WAITING, None
    if report.interrupted:
        return STATUS_CANCELLED, None
    if report.completed:
        return STATUS_SUCCESS, None
    return STATUS_FAILED, "The run ended without a result."


class SchedulerCog(commands.Cog):
    """Cog that periodically runs Claude Code tasks stored in SQLite.

    Args:
        bot: The Discord bot instance.
        runner: Base ClaudeRunner to clone per task execution.
        repo: TaskRepository for reading/updating scheduled tasks.
    """

    def __init__(
        self,
        bot: commands.Bot,
        runner: SessionBackend,
        *,
        repo: TaskRepository,
        session_repo: SessionRepository | None = None,
        backend_factory: BackendFactory | None = None,
        backend_settings: BackendSettings | None = None,
        frontend: SessionFrontend | None = None,
        wait_repo: WaitRepository | None = None,
        conversation_history: ConversationHistoryReader | None = None,
        pause_offers: PauseOffers | None = None,
    ) -> None:
        self.bot = bot
        # Threads with an active wait (/api/waits) will also be posted into
        # later, so they share the ⏰ marker. One reconciler owns the marker —
        # two would keep undoing each other's renames.
        self.wait_repo = wait_repo
        self.runner = runner
        self.repo = repo
        # Asks the person about a recurring task that keeps failing (#2861).
        self.pause_offers = pause_offers
        self.session_repo = session_repo
        self.backend_factory = backend_factory
        self.backend_settings = backend_settings
        # Reads the old transcript when a follow-up runs on a different backend
        # than the one that created the thread's session.
        self._conversation_history = conversation_history or ConversationHistoryReader()
        # Where scheduled runs are posted. Defaults to Discord so an existing
        # deployment needs no wiring; a Teams deployment passes its own and
        # this Cog does not change.
        self.frontend: SessionFrontend = frontend or DiscordFrontend(bot)
        # Track in-flight tasks to avoid double-running the same task_id.
        self._running: set[int] = set()
        # Strong references: the event loop keeps only weak ones to running tasks.
        self._run_tasks: set[asyncio.Task[None]] = set()
        # Shows which threads are waiting on a follow-up task (the ⏰ title).
        self.thread_marker = ScheduledThreadMarker(bot)
        self._marker_task: asyncio.Task[None] | None = None

    async def cog_load(self) -> None:
        """Start the master loop when the Cog is loaded."""
        try:
            cut_off = await self.repo.runs.interrupt_running()
            if cut_off:
                logger.warning("SchedulerCog: %d run(s) were cut off by a restart", cut_off)
        except Exception:
            logger.exception("SchedulerCog: could not settle the runs a restart cut off")
        self._master_loop.start()
        logger.info("SchedulerCog loaded — master loop started")

    def cog_unload(self) -> None:
        """Cancel the master loop when the Cog is unloaded."""
        self._master_loop.cancel()
        logger.info("SchedulerCog unloaded — master loop stopped")

    @tasks.loop(seconds=MASTER_LOOP_INTERVAL_SECONDS)
    async def _master_loop(self) -> None:
        """Wake up every 30 s, find due tasks, and spawn them concurrently."""
        due = await self.repo.get_due()
        if due:
            logger.info("SchedulerCog: %d task(s) due", len(due))
        for task in due:
            task_id: int = task["id"]
            if task_id in self._running:
                logger.debug("Task %d still running — skipping", task_id)
                continue

            # Settle the schedule *before* spawning: advance next_run_at so a later tick
            # cannot start a duplicate, and use up a one-time task whatever its run does.
            if task["one_shot"]:
                if not await self.repo.claim_one_shot(task_id):
                    continue
            else:
                await self.repo.update_next_run(task_id, interval_seconds=task["interval_seconds"])
            self._spawn(task, TRIGGER_SCHEDULE)

        self._start_marker_reconcile()

    def _spawn(self, task: dict, trigger: str) -> None:
        # Claimed here, not only inside _run_task, so the marker reconcile and a second
        # request already see the task as running.
        self._running.add(task["id"])
        run = asyncio.create_task(
            self._run_task(task, trigger=trigger), name=f"ccdb-scheduler-{task['id']}"
        )
        self._run_tasks.add(run)
        run.add_done_callback(self._run_tasks.discard)

    @property
    def running_ids(self) -> frozenset[int]:
        return frozenset(self._running)

    async def run_now(self, task_id: int) -> bool:
        """Run a task once because a person asked, paused or not. False while it is running.

        A recurring schedule does not move. A one-time task still waiting is used up: its
        one time is now. Raises LookupError for an unknown task.
        """
        task = await self.repo.get(task_id)
        if task is None:
            raise LookupError(f"unknown task {task_id}")
        if task_id in self._running:
            return False
        self._running.add(task_id)
        try:
            await self.repo.claim_one_shot(task_id)
            await self.repo.mark_run(task_id)
        except BaseException:
            self._running.discard(task_id)
            raise
        self._spawn(task, TRIGGER_MANUAL)
        return True

    def _start_marker_reconcile(self) -> None:
        """Sync thread titles with the pending tasks, in the background.

        Backgrounded because discord.py sleeps through a rename rate limit (two
        per ten minutes per thread) and the master loop must not wait on that —
        a due task would be late by the length of the sleep.  A reconcile still
        in flight makes this tick skip; the next tick picks up whatever changed.
        """
        if self._marker_task is not None and not self._marker_task.done():
            return
        self._marker_task = asyncio.create_task(
            self._reconcile_markers(), name="ccdb-scheduler-thread-marker"
        )

    async def _reconcile_markers(self) -> None:
        try:
            await self.thread_marker.reconcile(await self._pending_thread_ids())
        except Exception:
            logger.exception("SchedulerCog: failed to update scheduled thread markers")

    async def _pending_thread_ids(self) -> set[int]:
        """Threads an enabled task will post into later.

        A one-shot that is already running is no longer *waiting* — it will be
        disabled when it finishes — so its thread drops out as soon as it fires.
        A recurring task keeps its thread pending while it runs.
        """
        pending = {
            task["thread_id"]
            for task in await self.repo.get_all()
            if task["enabled"]
            and task.get("thread_id")
            and not (task["one_shot"] and task["id"] in self._running)
        }
        if self.wait_repo is not None:
            pending |= await self.wait_repo.active_thread_ids()
        return pending

    @_master_loop.before_loop
    async def _before_master_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def _prepare_resume(
        self, record: SessionRecord, runner: SessionBackend, prompt: str
    ) -> tuple[str | None, str]:
        """Return the (session_id, prompt) to run a follow-up with.

        Claude and Codex keep separate session stores. If the global backend
        was switched after the thread's session was created, resuming it makes
        the CLI exit instantly ("No conversation found") on every scheduled
        run. Start fresh instead, carrying the old transcript as text — the
        same handoff ClaudeChatCog does for a human reply.
        """
        current = _backend_name_from_runner(runner)
        if session_is_resumable(record.backend, current):
            return record.session_id, prompt
        logger.info(
            "SchedulerCog: thread %d session %s was created by %s but this run uses %s "
            "— starting a fresh session with the transcript handed over",
            record.thread_id,
            record.session_id,
            record.backend,
            current,
        )
        handoff = await carry_history_across_backends(
            self._conversation_history, record, current, prompt
        )
        return None, handoff

    async def _run_task(self, task: dict, *, trigger: str = TRIGGER_SCHEDULE) -> None:
        """Execute a single scheduled task and keep a record of how it ended.

        When ``thread_id`` is set, posts into that existing thread (follow-up
        mode) and optionally resumes the previous session.  Otherwise, creates
        a new thread in the parent channel (original behavior).

        A ``one_shot`` task is used up before it runs, so a failure cannot repeat it.
        """
        task_id: int = task["id"]
        self._running.add(task_id)
        run_id: int | None = None
        report = RunReport()
        status, error = STATUS_FAILED, None
        try:
            # Read before any waiting: the setting belongs to the name the task has now.
            policy = anonymize_policy.current()
            protect = policy is not None and await policy.task_on(task["name"])
            run_id = await self._record_start(task, trigger)
            if task.get("one_shot"):
                await self.repo.claim_one_shot(task_id)
            surface, opened = await self._conversation_for(task)
            if surface is None:
                error = f"Could not open a conversation under {task['channel_id']}."
                return
            await self._record_thread(run_id, surface.thread_key)
            if policy is not None and protect:  # before the prompt is written into it
                await policy.protect(surface.thread_key, anonymize_policy.SOURCE_TASK)
            async with self._turn(surface, task["prompt"], opened=opened):
                await self._run_in(surface, task, report, opened=opened)
            status, error = run_status(report)
        except asyncio.CancelledError:
            status = STATUS_INTERRUPTED
            raise
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            logger.exception("SchedulerCog: task %d (%s) failed", task_id, task["name"])
        finally:
            self._running.discard(task_id)
            await self._record_end(run_id, status, error, report.text)
            await self._offer_pause(task, status)

    # The record must never decide whether the work happens: a history that cannot be written
    # is logged, and the task still runs.

    async def _record_start(self, task: dict, trigger: str) -> int | None:
        try:
            return await self.repo.runs.start(task, trigger)
        except Exception:
            logger.exception("SchedulerCog: could not record the start of task %d", task["id"])
            return None

    async def _record_thread(self, run_id: int | None, thread_id: int) -> None:
        if run_id is None:
            return
        try:
            await self.repo.runs.set_thread(run_id, thread_id)
        except Exception:
            logger.exception("SchedulerCog: could not link run %d to its conversation", run_id)

    async def _record_end(
        self, run_id: int | None, status: str, error: str | None, text: str | None
    ) -> None:
        if run_id is None:
            return
        try:
            await self.repo.runs.finish(run_id, status, error=error, summary=text)
        except Exception:
            logger.exception("SchedulerCog: could not record the end of run %d", run_id)

    async def _offer_pause(self, task: dict, status: str) -> None:
        if self.pause_offers is None or task.get("one_shot"):
            return
        try:
            await self.pause_offers.after_run(task["id"], status)
        except Exception:
            logger.exception("SchedulerCog: could not ask about failing task %d", task["id"])

    async def _conversation_for(self, task: dict) -> tuple[ConversationSurface | None, bool]:
        """Where the task runs, and whether the conversation was opened for this run."""
        thread_id = task.get("thread_id")
        if thread_id:
            surface = await self.frontend.resolve_surface(thread_id)
            if surface is not None:
                return surface, False
            logger.warning(
                "SchedulerCog: conversation %d not found for task %d (%s) — falling back",
                thread_id,
                task["id"],
                task["name"],
            )
        return await self._open_new_conversation(task), True

    def _turn(
        self, surface: ConversationSurface, prompt: str, *, opened: bool
    ) -> AbstractAsyncContextManager[Any]:
        """The host's hold on the conversation while the run uses it, where a host offers one."""
        router = frontend_router(self.bot)
        host = router.host(surface.frontend) if router is not None else None
        scheduled_turn = getattr(host, "scheduled_turn", None)
        if scheduled_turn is None:
            return nullcontext()
        return scheduled_turn(surface.thread_key, prompt, opened=opened)

    async def _run_in(
        self, surface: ConversationSurface, task: dict, report: RunReport, *, opened: bool
    ) -> None:
        """Run the task's prompt in *surface*, resuming its session in follow-up mode."""
        record: SessionRecord | None = None
        if not opened:
            await surface.send_notice(
                Notice(level=NoticeLevel.INFO, body=f"🔄 **[Follow-up]** `{task['name']}`")
            )
            if self.session_repo is not None:
                record = await self.session_repo.get(task["thread_id"])

        cloned = await build_headless_runner(
            self.runner,
            factory=self.backend_factory,
            settings=self.backend_settings,
            thread_id=surface.thread_key,
            working_dir=task.get("working_dir"),
            backend_override=task.get("backend"),
            model_override=task.get("model"),
        )

        prompt: str = task["prompt"]
        session_id = record.session_id if record is not None else None
        if record is not None and session_id is not None:
            logger.info(
                "SchedulerCog: resuming session %s in thread %d", session_id, surface.thread_key
            )
            session_id, prompt = await self._prepare_resume(record, cloned, prompt)

        await run_claude_with_config(
            RunConfig(
                surface=surface,
                runner=cloned,
                repo=self.session_repo,
                prompt=prompt,
                session_id=session_id,
                registry=getattr(self.bot, "session_registry", None),
                backend_settings=self.backend_settings,
                session_origin=surface.frontend,
                report=report,
            )
        )

    async def _open_new_conversation(self, task: dict) -> ConversationSurface | None:
        """Start a fresh conversation under the task's parent channel.

        A missing or unusable parent is a configuration problem, not a
        transient one, so it is logged and the task is skipped — the master
        loop must survive one badly configured task.
        """
        try:
            return await self.frontend.create_surface(
                parent_id=str(task["channel_id"]),
                title=f"🔄 [Scheduled] {task['name']}",
            )
        except LookupError:
            logger.warning(
                "SchedulerCog: cannot open a conversation under %s for task %d (%s)",
                task["channel_id"],
                task["id"],
                task["name"],
            )
            return None
