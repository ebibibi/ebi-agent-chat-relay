"""Common turn preparation for the Console and Teams session hosts."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from claude_code_core.frontend import ConversationSurface

from .account_turns import history_reader_at, session_home
from .backend_settings import session_is_resumable
from .cogs.run_config import RunConfig
from .connection_choice import apply_connection
from .cross_backend_handoff import ConversationHistoryReader, carry_history_across_backends
from .execution_settings import apply_thread_execution_mode
from .turn_ai import TurnAI

if TYPE_CHECKING:
    from claude_code_core.account_pool import AccountTurn
    from claude_code_core.account_router import AccountRouter
    from claude_code_core.connections import Connection

    from .conversation_reach import ResumeSession

ResultSink = Callable[[str | None, str | None], Awaitable[None]]


@dataclass
class PreparedTurn:
    """Resolved settings and resume state for a single invocation."""

    runner: Any
    backend: str
    connection: Connection | None
    session_id: str | None
    prompt: str


class SessionTurns:
    """Prepare and dispatch turns. Each host owns its queue and delivery policy."""

    def __init__(
        self,
        *,
        session_repo: Any,
        backend_factory: Any,
        backend_settings: Any,
        run_session: Callable[[RunConfig], Awaitable[str | None]],
        lounge_repo: Any,
        ask_repo: Any,
        usage_repo: Any,
        registry: Any,
        worktree_manager: Any,
        conversation_history: ConversationHistoryReader | None,
    ) -> None:
        self._conversation_history = conversation_history or ConversationHistoryReader()
        self._session_repo = session_repo
        self._factory = backend_factory
        self._settings = backend_settings
        self._run_session = run_session
        self._lounge_repo = lounge_repo
        self._ask_repo = ask_repo
        self._usage_repo = usage_repo
        self._registry = registry
        self._worktree_manager = worktree_manager
        self._locks: dict[int, asyncio.Lock] = {}
        # Strong references: the loop keeps only weak ones to running tasks.
        self._tasks: set[asyncio.Task[Any]] = set()
        # Conversations whose next turn branches the session they resume (/fork).
        self._forks: set[int] = set()

    def _lock(self, thread_key: int) -> asyncio.Lock:
        """One turn at a time per conversation, whether a person or a wait started it."""
        return self._locks.setdefault(thread_key, asyncio.Lock())

    async def _save_resume(self, key: int, resume: ResumeSession) -> None:
        await self._session_repo.save(
            thread_id=key,
            session_id=resume.session_id,
            working_dir=resume.working_dir,
            origin=resume.origin,
            summary=resume.summary,
            backend=resume.backend,
        )

    async def _prepare_turn(
        self,
        thread_key: int,
        prompt: str,
        *,
        ai: TurnAI | None = None,
        account_router: AccountRouter | None = None,
    ) -> PreparedTurn:
        record = await self._session_repo.get(thread_key)
        # A per-turn AI decides this turn only; the thread's settings are not touched.
        backend = ai.backend if ai is not None else await self._settings.current_backend(thread_key)
        model = (
            ai.model
            if ai is not None and ai.model
            else await self._settings.current_model(backend, thread_key)
        )
        runner = self._factory.build(backend=backend, model=model, thread_id=thread_key)
        await apply_thread_execution_mode(runner, getattr(self._settings, "repo", None), thread_key)

        session_id = None
        if record is not None and session_is_resumable(record.backend, backend):
            session_id = record.session_id
            if record.working_dir:
                runner.working_dir = record.working_dir
            if thread_key in self._forks and hasattr(runner, "fork_session"):
                runner.fork_session = True
        else:
            # A new backend cannot resume the old session natively; carry its
            # text so the conversation continues instead of starting blank.
            # Read it where it was written: a pool profile's home, not the
            # ambient one. Before planning, which re-pins to the new backend.
            reader = self._conversation_history
            if account_router is not None and record is not None and record.backend:
                home = await session_home(account_router, thread_key, record.backend)
                if home is not None:
                    reader = history_reader_at(home)
            prompt = await carry_history_across_backends(reader, record, backend, prompt)

        # Only the first turn branches; the next ones continue the branch it made.
        self._forks.discard(thread_key)
        effort = (
            ai.effort
            if ai is not None and ai.effort
            else await self._settings.current_effort(backend, thread_key)
        )
        if effort is not None and hasattr(runner, "effort"):
            runner.effort = effort
        connection = await apply_connection(
            runner, self._settings, backend, thread_key, chosen=ai.connection if ai else None
        )

        return PreparedTurn(runner, backend, connection, session_id, prompt)

    async def _run_prepared(
        self,
        surface: ConversationSurface,
        turn: PreparedTurn,
        *,
        origin: str,
        account_turn: AccountTurn | None = None,
        result_sink: ResultSink | None = None,
        startup: Callable[[str | None], None] | None = None,
    ) -> None:
        await self._run_session(
            RunConfig(
                surface=surface,
                runner=turn.runner,
                repo=self._session_repo,
                prompt=turn.prompt,
                session_id=turn.session_id,
                lounge_repo=self._lounge_repo,
                ask_repo=self._ask_repo,
                usage_repo=self._usage_repo,
                registry=self._registry,
                worktree_manager=self._worktree_manager,
                backend_settings=self._settings,
                codex_command=self._factory.codex_command,
                claude_command=turn.runner.command,
                session_origin=origin,
                account_turn=account_turn,
                result_sink=result_sink,
                startup=startup,
            )
        )
