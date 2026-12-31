"""Run agent turns for console conversations, with no chat platform in between.

The console's counterpart of ``TeamsSessionHost``: it builds the runner the
same way, resumes the same session, and hands the turn to the same session
runner Discord uses. Only the surface differs.

Turns for one conversation run one at a time. A human's reply that arrives
while a turn is running goes into that turn when its agent can take input
(Claude Code), the way the CLI's own UI does; otherwise it waits for the turn
to finish. A reply never interrupts.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from claude_code_core.account_pool import AccountTurn

from .. import anonymize_policy, live_runs
from ..account_turns import (
    failover_notice,
    plan_account_turn,
    plan_notice,
    refresh_codex_usage,
)
from ..cogs._run_helper import run_claude_with_config
from ..cogs.run_config import SLOT_QUEUE_STAGE, RunConfig
from ..conversation_reach import ResumeSession
from ..cross_backend_handoff import ConversationHistoryReader
from ..execution_settings import thread_execution_mode
from ..opening_material import with_opening
from ..session_turns import ResultSink, SessionTurns
from ..thread_marker import (
    OUTCOME_ACTION,
    OUTCOME_ERROR,
    OUTCOME_REVIEW,
    OUTCOME_WAITING,
    family_code,
    mark_parent_thread_name,
    mark_spawned_thread_name,
    thread_outcome,
)
from ..turn_ai import TurnAI
from .attention import console_activity
from .conversations import CONSOLE_FRONTEND
from .live import LiveActivity
from .starter import (
    BRIEF_AUTHOR,
    SPAWN_AUTHOR,
    TURN_FAILED_TEXT,
    UNSTARTED_MESSAGES,
    posts_before_first_turn,
)
from .surface import AGENT_AUTHOR, ConsoleFrontend, ConsoleSurface, apply_outcome

if TYPE_CHECKING:
    from claude_code_core.account_router import AccountRouter, Failover
    from claude_code_core.attention_repo import AttentionRecorder

    from ..crash_recovery import InflightTracker
    from .work_repo import WorkItemRepository

logger = logging.getLogger(__name__)

STARTUP_TIMEOUT_SECONDS = 300

#: The author a scheduled follow-up's instruction is stored under.
SCHEDULE_AUTHOR = "schedule"

#: Marks that need the person even after they pressed Done.
_NEEDS_PERSON = frozenset({OUTCOME_WAITING, OUTCOME_REVIEW, OUTCOME_ACTION, OUTCOME_ERROR})


@dataclass(frozen=True, slots=True)
class StopResult:
    """Whether Stop interrupted a live turn and its note reached the transcript."""

    stopped: bool
    transcript_persisted: bool


class ConsoleSessionHost(SessionTurns):
    """Start and continue console conversations."""

    def __init__(
        self,
        *,
        frontend: ConsoleFrontend,
        session_repo: Any,
        backend_factory: Any,
        backend_settings: Any,
        run_session: Callable[[RunConfig], Awaitable[str | None]] = run_claude_with_config,
        lounge_repo: Any = None,
        ask_repo: Any = None,
        usage_repo: Any = None,
        registry: Any = None,
        worktree_manager: Any = None,
        conversation_history: ConversationHistoryReader | None = None,
        account_router: AccountRouter | None = None,
        attention_recorder: AttentionRecorder | None = None,
        events: Any = None,
        work_repo: WorkItemRepository | None = None,
        inflight: InflightTracker | None = None,
    ) -> None:
        self.frontend = frontend
        # Records running turns so a killed process can resume them. The cog's own
        # tracker: a second one would read these rows as another process's.
        self._inflight = inflight
        self._running: set[int] = set()
        # Where a person's Done lives; None leaves verdicts as they were given.
        self._work_repo = work_repo
        # The core event bus: a new conversation is announced on it
        # (``conversation.started``) the way Discord announces a new thread.
        self._events = events
        # Human-activity metering (docs/attention.md). Only turns a caller marks
        # ``metered`` — what a person typed — are recorded.
        self._attention_recorder = attention_recorder
        # Account pools (CCDB_ACCOUNT_POOLS_FILE), the same router Discord turns
        # use. None = one implicit login per backend.
        self._account_router = account_router
        super().__init__(
            session_repo=session_repo,
            backend_factory=backend_factory,
            backend_settings=backend_settings,
            run_session=run_session,
            lounge_repo=lounge_repo,
            ask_repo=ask_repo,
            usage_repo=usage_repo,
            registry=registry,
            worktree_manager=worktree_manager,
            conversation_history=conversation_history,
        )
        # Conversations whose next turn already has the first post in its prompt.
        self._complete_prompts: set[int] = set()

    async def owns(self, thread_key: int) -> bool:
        return await self.frontend.owns(thread_key)

    @property
    def running_threads(self) -> frozenset[int]:
        """Conversations with a turn under way, for the shutdown and crash records."""
        return frozenset(self._running)

    async def post_notice(self, thread_key: int, text: str, *, outcome: str | None = None) -> None:
        """Tell a conversation something without starting a turn, and mark it if *outcome*."""
        surface = await self.frontend.resolve_surface(thread_key)
        if surface is not None:
            await surface.send_text(text)
            if outcome is not None:
                await surface.set_outcome(outcome)

    async def stop(self, thread_key: int, who: str) -> StopResult:
        """Press Stop and report transcript persistence separately from interruption."""
        if not await self.frontend.live.stop(thread_key):
            return StopResult(stopped=False, transcript_persisted=False)
        try:
            # The CLI's own interruption output is a diagnostic; say plainly what happened.
            await self.frontend.repo.append(
                thread_key, author=who, is_bot=False, content=f"⏹ Stopped by {who}"
            )
        except Exception:
            # Stop has already succeeded. Do not retry a non-idempotent audit append or
            # turn the accepted interruption into an HTTP failure; preserve the failure
            # in logs and let the API report that the note is missing.
            logger.exception(
                "console: stop succeeded but transcript persistence failed for %d",
                thread_key,
            )
            return StopResult(stopped=True, transcript_persisted=False)
        return StopResult(stopped=True, transcript_persisted=True)

    async def spawn(
        self,
        *,
        prompt: str,
        title: str,
        auto_start: bool = True,
        attachments: list[tuple[str, bytes]] | None = None,
        parent_thread_id: int | None = None,
        lineage_repo: Any = None,
        result_sink: ResultSink | None = None,
        ai: TurnAI | tuple[str, str | None, str | None] | None = None,
    ) -> int:
        """Create native agent work, storing preferences and lineage before its first turn.

        *ai* — a :class:`TurnAI` or ``(backend, model, effort)`` — is stored as the
        conversation's own settings before its first turn, so later turns keep it (``/api/spawn``'s
        ``ai``). Otherwise a child inherits its parent's
        child preferences.
        """
        import uuid

        from claude_code_core.frontend import OutboundFile

        child_ai = TurnAI(*ai) if isinstance(ai, tuple) else ai
        if child_ai is None and parent_thread_id is not None:
            preferences = self._settings.for_children()
            backend = await preferences.current_backend(parent_thread_id)
            child_ai = TurnAI(
                backend=backend,
                model=await preferences.current_model(backend, parent_thread_id),
                effort=await preferences.current_effort(backend, parent_thread_id),
            )
        surface = await self.frontend.open(
            external_id="spawn:" + uuid.uuid4().hex,
            title=mark_spawned_thread_name(title, parent_thread_id=parent_thread_id),
        )
        key = surface.thread_key
        self._announce_started(key, title)
        if child_ai is not None:
            await self._settings.pin_thread(
                key, child_ai.backend, child_ai.model, child_ai.effort, child_ai.connection
            )
        if parent_thread_id is not None:
            await self._record_lineage(key, parent_thread_id, lineage_repo)
            await anonymize_policy.carry(parent_thread_id, key, anonymize_policy.SOURCE_PARENT)
        await self.frontend.repo.append(key, author=SPAWN_AUTHOR, is_bot=False, content=prompt)
        if attachments:
            await surface.deliver_files(
                [OutboundFile(display_name=name, blob=data) for name, data in attachments]
            )
        if auto_start:
            self._complete_prompts.add(key)
            self._spawn(surface, prompt, result_sink=result_sink)
        return key

    async def open_session(
        self,
        *,
        near: int | None,
        title: str,
        prompt: str,
        resume: ResumeSession,
        ai: TurnAI | None = None,
        auto_start: bool = True,
        parent_thread_id: int | None = None,
        lineage_repo: Any = None,
        result_sink: ResultSink | None = None,
    ) -> tuple[int, str]:
        """Open a conversation that resumes an existing session (``/fork``, ``/resume``, #1870).

        The session is recorded for the new conversation before its first turn,
        so that turn resumes it; a fork branches it on that turn and leaves the
        conversation it came from unchanged. *near* is not needed here: every
        Console conversation lives in the same list. *parent_thread_id* files it
        under that thread the way a spawned child is (completion follow-ups, ADR-0044).
        """
        import uuid

        surface = await self.frontend.open(external_id="session:" + uuid.uuid4().hex, title=title)
        key = surface.thread_key
        await self._save_resume(key, resume)
        if ai is not None:
            await self._settings.pin_thread(key, ai.backend, ai.model, ai.effort, ai.connection)
        if resume.fork:
            self._forks.add(key)
        if parent_thread_id is not None:
            await self._record_lineage(key, parent_thread_id, lineage_repo)
        self._announce_started(key, title)
        await self.frontend.repo.append(
            key,
            author="agent session" if auto_start else AGENT_AUTHOR,
            is_bot=not auto_start,
            content=prompt,
        )
        if auto_start:
            self._spawn(surface, prompt, result_sink=result_sink)
        return key, title

    async def _record_lineage(self, key: int, parent_thread_id: int, lineage_repo: Any) -> None:
        """File *key* under its parent and tag a Console parent's title with its family."""
        if lineage_repo is not None:
            await lineage_repo.record(key, parent_thread_id, family_code(parent_thread_id))
        parent = await self.frontend.repo.get(parent_thread_id)
        if parent is not None:
            await self.frontend.repo.set_name(
                parent_thread_id, mark_parent_thread_name(parent.name, parent_thread_id)
            )

    async def start(
        self,
        *,
        external_id: str,
        title: str,
        prompt: str,
        author: str,
        brief: str | None = None,
        metered: bool = False,
        prepare: Callable[[int], Awaitable[None]] | None = None,
    ) -> int:
        """Open a conversation for *external_id* and start its first turn.

        Returns as soon as the conversation exists; the turn runs in the
        background. *brief* goes to the agent with the prompt (see ``_submit``).
        *metered* marks *prompt* as typed by a person (see ``_meter``).
        *prepare* runs with the new thread key before the first turn is submitted
        (e.g. a per-thread setting its system prompt must already see); when it
        fails the conversation still starts, without it.
        """
        surface = await self.frontend.open(external_id=external_id, title=title)
        if prepare is not None:
            try:
                await prepare(surface.thread_key)
            except anonymize_policy.AnonymizeError:
                raise  # Starting without it would send what a person asked to protect.
            except Exception:
                logger.warning(
                    "Preparing conversation %s failed", surface.thread_key, exc_info=True
                )
        self._announce_started(surface.thread_key, title)
        await self._submit(surface, prompt, author, brief=brief, metered=metered)
        return surface.thread_key

    def _announce_started(self, key: int, title: str) -> None:
        """Publish ``conversation.started`` (context links and other handlers)."""
        if self._events is None:
            return
        from ..core_events import KIND_CONVERSATION_STARTED, CoreEvent

        try:
            self._events.publish(
                CoreEvent(
                    kind=KIND_CONVERSATION_STARTED,
                    name=title,
                    data={"thread_key": int(key), "frontend": "console"},
                    source="console",
                )
            )
        except Exception:
            logger.warning("Could not announce conversation %s", key, exc_info=True)

    async def reply(
        self,
        thread_key: int,
        prompt: str,
        author: str,
        *,
        into_running_turn: bool = False,
        brief: str | None = None,
        metered: bool = False,
        ai: TurnAI | None = None,
        automatic: bool = False,
    ) -> bool:
        """Continue a conversation with *prompt*, by default a person's message.

        *automatic*: no person is behind it (a wait result, a restart, another session's
        message), so what the conversation said about whose move it is still stands (#2789).

        *ai* — the AI chosen on the screen that sent it — runs this turn only; nothing is
        stored, so the thread's next turn uses its own settings again.

        Returns True when the message went into the turn already running,
        False when it was queued as a turn of its own. *metered* marks *prompt*
        as typed by a person; waits, restarts and relays leave it off.
        """
        surface = await self.frontend.resolve_surface(thread_key)
        if surface is None:
            raise LookupError(f"unknown console conversation {thread_key}")
        if automatic:
            await self._begin_automatic(thread_key)
        else:
            # A reply answers whatever the marker asked; clear it like a chat reply would.
            await apply_outcome(self.frontend.repo, thread_key, None)
        return await self._submit(
            surface,
            prompt,
            author,
            into_running_turn=into_running_turn,
            brief=brief,
            metered=metered,
            ai=ai,
        )

    async def _begin_automatic(self, thread_key: int) -> None:
        """Keep the marker for a turn no person started, except a failure it now retries."""
        from ..ext.auto_complete_api import cancel_completion

        cancel_completion(thread_key)
        conversation = await self.frontend.repo.get(thread_key)
        if conversation is not None and thread_outcome(conversation.name) == OUTCOME_ERROR:
            await apply_outcome(self.frontend.repo, thread_key, None)

    async def relay(self, thread_key: int, prompt: str, author: str, *, interrupt: bool) -> str:
        """Deliver another session's message, with the relay API's queue/interrupt meaning.

        ``interrupt`` presses Stop on the running turn first, so the message runs as
        soon as that turn has ended; otherwise it waits behind it. Returns
        ``"interrupted"`` when a running turn was stopped, else ``"queued"``.
        Raises LookupError when *thread_key* is not a console conversation.
        """
        if await self.frontend.resolve_surface(thread_key) is None:
            raise LookupError(f"unknown console conversation {thread_key}")
        # Held from before the stop: the turn it ends must see that this message follows,
        # or it would ask the person what to do with the stopped work.
        with live_runs.queued(thread_key) if interrupt else contextlib.nullcontext():
            stopped = interrupt and await self.frontend.live.stop(thread_key)
            if stopped:
                await self.frontend.repo.append(
                    thread_key,
                    author=AGENT_AUTHOR,
                    is_bot=True,
                    content="⚡ Interrupted by another session's message",
                )
            await self.reply(thread_key, prompt, author, automatic=True)
        return "interrupted" if stopped else "queued"

    async def inject(self, thread_key: int, prompt: str, *, author: str, interrupt: bool) -> str:
        """Run a turn no person typed (a wait result, a relayed message); see :meth:`relay`."""
        return await self.relay(thread_key, prompt, author, interrupt=interrupt)

    async def set_outcome(self, thread_key: int, outcome: str | None) -> Any:
        """Show *outcome* on the conversation's name (``None`` clears it)."""
        from ..conversation_reach import MarkResult

        before = await self.frontend.repo.get(thread_key)
        if before is None:
            raise LookupError(f"unknown console conversation {thread_key}")
        marked = await apply_outcome(self.frontend.repo, thread_key, outcome)
        return MarkResult(name=marked, changed=marked != before.name)

    async def resume_queued(self, thread_key: int, prompt: str) -> None:
        """Run a turn that was queued when the bot restarted.

        The human's message is already in the transcript, so it is not
        appended again.
        """
        surface = await self.frontend.resolve_surface(thread_key)
        if surface is None:
            raise LookupError(f"unknown console conversation {thread_key}")
        await surface.send_text(
            "🔄 Bot restarted. Running the message that was queued before the restart."
        )
        self._complete_prompts.add(thread_key)
        self._spawn(surface, prompt)

    async def _submit(
        self,
        surface: ConsoleSurface,
        prompt: str,
        author: str,
        *,
        into_running_turn: bool = False,
        brief: str | None = None,
        metered: bool = False,
        ai: TurnAI | None = None,
    ) -> bool:
        """Record the human's message and run it.

        *brief* (Workspace instructions) is recorded as a bot message of its own, so
        the conversation keeps only what the person wrote and the Console shows the
        brief under activity. The agent receives both.
        """
        message_id = await self.frontend.repo.append(
            surface.thread_key, author=author, is_bot=False, content=prompt
        )
        if metered:
            await self._meter(surface.thread_key, message_id, author, prompt)
        if brief:
            await self.frontend.repo.append(
                surface.thread_key, author=BRIEF_AUTHOR, is_bot=True, content=brief
            )
            prompt = f"{prompt}\n\n{brief}"
        # A turn already running keeps its own AI: a screen AI needs a turn of its own.
        if into_running_turn and ai is None and await self._inject(surface.thread_key, prompt):
            return True
        self._spawn(surface, prompt, ai=ai)
        return False

    async def _with_opening(self, thread_key: int, prompt: str) -> str:
        """Add what was posted before the agent first ran (``auto_start: false``).

        Asked when the turn runs, not when the reply arrives: a reply that waited behind
        the first one finds the session that turn made and goes as it is.
        """
        if thread_key in self._complete_prompts:
            self._complete_prompts.discard(thread_key)
            return prompt
        try:
            if await self._session_repo.get(thread_key) is not None:
                return prompt
            messages = await self.frontend.repo.beginning(thread_key, UNSTARTED_MESSAGES)
            return with_opening(prompt, posts_before_first_turn(messages))
        except Exception:
            # The person's message still runs; the agent just has to ask what it refers to.
            logger.exception("console: could not read the first post of %d", thread_key)
            return prompt

    async def _meter(self, thread_key: int, message_id: int, author: str, prompt: str) -> None:
        """Record the human message as attention metadata; never stops the turn.

        The row is keyed by the transcript's message id, the key
        ``backfill_console`` derives from history, so the two never double up.
        """
        recorder = self._attention_recorder
        if recorder is None or not recorder.enabled or not message_id:
            return
        try:
            conversation = await self.frontend.repo.get(thread_key)
            activity = console_activity(
                thread_key=thread_key,
                message_id=message_id,
                author_id=recorder.config.console_author or author,
                content=prompt,
                occurred_at=datetime.now(UTC),
                title=conversation.name if conversation is not None else None,
            )
        except Exception:
            logger.exception("console: could not describe message %s for metering", message_id)
            return
        await recorder.record(activity)

    async def _inject(self, thread_key: int, prompt: str) -> bool:
        """Deliver into the running turn, if it runs under this conversation's settings."""
        return await live_runs.try_inject(
            thread_key,
            prompt,
            backend=await self._settings.current_backend(thread_key),
            execution_mode=await thread_execution_mode(
                getattr(self._settings, "repo", None), thread_key
            ),
        )

    def _spawn(
        self,
        surface: ConsoleSurface,
        prompt: str,
        *,
        result_sink: ResultSink | None = None,
        ai: TurnAI | None = None,
    ) -> None:
        # Taken now, not when the task first runs: a reply arriving in between
        # must already see that this one is waiting.
        release = live_runs.hold(surface.thread_key)
        task = asyncio.create_task(
            self._run_queued(surface, prompt, release, result_sink=result_sink, ai=ai)
        )
        self._tasks.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.error("console: turn failed", exc_info=task.exception())

    async def _run_queued(
        self,
        surface: ConsoleSurface,
        prompt: str,
        release: Callable[[], None] = lambda: None,
        *,
        result_sink: ResultSink | None = None,
        ai: TurnAI | None = None,
    ) -> None:
        lock = self._lock(surface.thread_key)
        try:
            async with lock:
                release()
                await self._run_locked(surface, prompt, result_sink=result_sink, ai=ai)
        finally:
            release()

    @asynccontextmanager
    async def _recorded(self, thread_key: int, prompt: str) -> AsyncIterator[None]:
        """Keep the turn on record while it runs (docs/runtime-reliability.md)."""
        self._running.add(thread_key)
        try:
            if self._inflight is not None:
                # Recovery reads the session id from the session store.
                await self._inflight.begin(thread_key, session_id=None, prompt=prompt)
            yield
        finally:
            self._running.discard(thread_key)
            if self._inflight is not None:
                await self._inflight.end(thread_key)

    @asynccontextmanager
    async def scheduled_turn(
        self, thread_key: int, prompt: str, *, opened: bool
    ) -> AsyncIterator[None]:
        """Hold the conversation while the scheduler runs *prompt* in it (#2751).

        The scheduler builds its own runner (a task can pin the backend and the folder), but
        the conversation is this host's: the turn waits behind one already running, its
        instruction is in the transcript, a restart finds it on record, and nothing stays
        "live" after it. *opened*: the conversation was created for this run.
        """
        surface = await self.frontend.resolve_surface(thread_key)
        if surface is None:
            raise LookupError(f"unknown console conversation {thread_key}")
        release = live_runs.hold(thread_key)
        try:
            async with self._lock(thread_key):
                release()
                await self.frontend.repo.append(
                    thread_key,
                    author=SPAWN_AUTHOR if opened else SCHEDULE_AUTHOR,
                    is_bot=False,
                    content=prompt,
                )
                async with self._recorded(thread_key, prompt):
                    try:
                        yield
                    finally:
                        self.frontend.live.clear(thread_key)
        finally:
            release()

    async def _run_locked(
        self,
        surface: ConsoleSurface,
        prompt: str,
        *,
        result_sink: ResultSink | None = None,
        ai: TurnAI | None = None,
    ) -> None:
        # The deadline belongs to the lock holder, never a reply queued behind it.
        key = surface.thread_key
        task = asyncio.current_task()
        assert task is not None
        live = surface.live
        activity = LiveActivity("Preparing conversation")
        live.activities.append(activity)
        deadline = asyncio.timeout(STARTUP_TIMEOUT_SECONDS)
        stopped = False

        async def stop() -> None:
            nonlocal stopped
            stopped = True
            task.cancel()

        def startup(stage: str | None) -> None:
            if activity.done:
                return
            if stage is None:
                deadline.reschedule(None)
                activity.done = True
                if live.stop is stop:
                    live.stop = None
            else:
                if stage == SLOT_QUEUE_STAGE:
                    deadline.reschedule(None)  # busy slots or a reserved restart, not a stall
                elif deadline.when() is None:
                    deadline.reschedule(asyncio.get_running_loop().time() + STARTUP_TIMEOUT_SECONDS)
                activity.title = stage
                logger.info("console: turn %d: %s", key, stage)
            live.touch()

        live.stop = stop
        try:
            async with deadline, self._recorded(key, prompt):
                startup("Preparing conversation history")
                done_before = await self._done_at(key)
                prompt = await self._with_opening(key, prompt)
                startup("Preparing backend and account")
                await self._run(surface, prompt, result_sink=result_sink, ai=ai, startup=startup)
                startup(None)
                await self._keep_done(key, done_before)
        except asyncio.CancelledError:
            if not stopped or task.uncancel():
                raise
            if result_sink is not None:
                await result_sink(None, "Console turn stopped before startup")
        except Exception:
            message = TURN_FAILED_TEXT
            if deadline.expired():
                message = f"Agent startup timed out ({activity.title}). Please try again."
            if result_sink is not None:
                await result_sink(None, message if deadline.expired() else "Console turn failed")
            logger.exception("console: turn for %d failed during %s", key, activity.title)
            await surface.send_text(message)
            await surface.set_outcome(OUTCOME_ERROR)
        finally:
            # What was live is in the transcript now.
            self.frontend.live.clear(surface.thread_key)

    async def _done_at(self, thread_key: int) -> str | None:
        if self._work_repo is None:
            return None
        try:
            return await self._work_repo.done_at(thread_key)
        except Exception:
            logger.warning("console: could not read the verdict on %d", thread_key, exc_info=True)
            return None

    async def _keep_done(self, thread_key: int, done_before: str | None) -> None:
        """A Done pressed during the turn that just ended also covers its last output (#2140).

        The board reads a verdict older than the last message as stale. That is right
        for a later turn or notification, but this turn was already running when the
        person closed it. *done_before* is the verdict the turn started under: work
        that starts after Done must surface. So must a question or a failure.
        """
        done_at = await self._done_at(thread_key)
        if self._work_repo is None or done_at is None or done_at == done_before:
            return
        try:
            conversation = await self.frontend.repo.get(thread_key)
            if conversation is None or thread_outcome(conversation.name) in _NEEDS_PERSON:
                return
            await self._work_repo.extend_done(thread_key, done_at)
        except Exception:
            # The item then shows up as a candidate: a second look, nothing lost.
            logger.warning("console: could not keep %d done", thread_key, exc_info=True)

    async def _run(
        self,
        surface: ConsoleSurface,
        prompt: str,
        *,
        _account_retry: bool = False,
        startup: Callable[[str | None], None] | None = None,
        result_sink: ResultSink | None = None,
        ai: TurnAI | None = None,
    ) -> None:
        turn = await self._prepare_turn(
            surface.thread_key, prompt, ai=ai, account_router=self._account_router
        )
        # The transcript names the model that wrote each answer, and the route it took.
        model_name = getattr(turn.runner, "model", None)
        surface.agent_model = (
            model_name if isinstance(model_name, str) and model_name else turn.backend
        )
        if turn.connection is not None:
            surface.agent_model = f"{surface.agent_model} · {turn.connection.label}"

        account_turn, turn.session_id, turn.prompt = await self._plan_account(
            surface, turn.runner, turn.backend, turn.session_id, turn.prompt
        )
        await self._run_prepared(
            surface,
            turn,
            origin=CONSOLE_FRONTEND,
            startup=startup,
            account_turn=account_turn,
            result_sink=result_sink,
        )
        failover = await self._finish_account_turn(surface, account_turn)
        # Opt-in failover (retry_on_exhaustion): rerun the same message once on
        # the next profile, as a Discord thread does. A second rejection just reports.
        if failover is not None and failover.retry and not _account_retry:
            await self._run(
                surface,
                prompt,
                _account_retry=True,
                startup=startup,
                result_sink=result_sink,
                ai=ai,
            )

    async def _plan_account(
        self,
        surface: ConsoleSurface,
        runner: Any,
        backend: str,
        session_id: str | None,
        prompt: str,
    ) -> tuple[AccountTurn | None, str | None, str]:
        """Choose the pool login for this turn; pass through without a pool."""
        if self._account_router is None:
            return None, session_id, prompt
        try:
            plan, session_id, prompt = await plan_account_turn(
                self._account_router,
                backend=backend,
                thread_id=surface.thread_key,
                session_id=session_id,
                prompt=prompt,
            )
        except Exception:
            # Never lose the person's turn to pool bookkeeping: run on the
            # relay's own login and say so in the log.
            logger.exception("Account pool: planning failed for %d", surface.thread_key)
            return None, session_id, prompt
        if plan is None or not hasattr(runner, "account"):
            return None, session_id, prompt
        runner.account = plan.binding
        notice = plan_notice(plan)
        if notice:
            await surface.send_text(notice)
        return AccountTurn(binding=plan.binding), session_id, prompt

    async def _finish_account_turn(
        self, surface: ConsoleSurface, turn: AccountTurn | None
    ) -> Failover | None:
        """Record a quota rejection, tell the conversation, refresh Codex usage."""
        if turn is None or self._account_router is None:
            return None
        if turn.binding.backend == "codex":
            task = asyncio.create_task(
                refresh_codex_usage(
                    self._account_router, turn.binding, self._factory.codex_command
                ),
                name=f"codex-usage-{turn.binding.profile}",
            )
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        try:
            failover = await self._account_router.finish_turn(turn)
        except Exception:
            logger.exception("Account pool: could not record the outcome of a turn")
            return None
        if failover is not None:
            await surface.send_text(failover_notice(failover, relative=True))
        return failover
