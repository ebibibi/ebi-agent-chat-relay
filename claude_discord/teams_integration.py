"""Run the private half of the Teams relay beside the Discord bot.

The Azure-facing receiver is deliberately not part of this module.  This side
opens no port: it polls the verified-activity queue, resolves a Teams surface,
and passes the message to the same session runner Discord uses.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from claude_code_core.attention import HumanActivity
from claude_code_core.attention_repo import AttentionRecorder
from claude_code_core.frontend import ConversationSurface, SessionFrontend, ThreadKey

from .backend_settings import session_is_resumable
from .cogs._run_helper import run_claude_with_config
from .cogs.run_config import RunConfig
from .commands import TEAMS, CommandContext, CommandRegistry, default_registry
from .connection_choice import apply_connection
from .conversation_reach import ResumeSession
from .cross_backend_handoff import ConversationHistoryReader, carry_history_across_backends
from .execution_settings import apply_thread_execution_mode

if TYPE_CHECKING:
    from aiohttp import ClientSession

    from claude_teams.activity import InboundActivity
    from claude_teams.frontend import TeamsFrontend
    from claude_teams.relay import ActivityPuller

logger = logging.getLogger(__name__)

__all__ = [
    "FrontendRouter",
    "TeamsRuntime",
    "TeamsSessionHost",
    "build_teams_runtime",
    "parse_frontends",
    "parse_teams_user_ids",
    "teams_activity",
]

_KNOWN_FRONTENDS = frozenset({"discord", "teams", "console"})


def parse_frontends(value: str) -> tuple[str, ...]:
    """Parse ``CCDB_FRONTENDS``, keeping the historical Discord default."""
    if not value.strip():
        return ("discord",)
    names = tuple(part.strip().lower() for part in value.split(",") if part.strip())
    if not names:
        raise ValueError("CCDB_FRONTENDS must select at least one frontend")
    unknown = set(names) - _KNOWN_FRONTENDS
    if unknown:
        names_text = ", ".join(sorted(unknown))
        raise ValueError(f"CCDB_FRONTENDS contains unknown frontend(s): {names_text}")
    if len(names) != len(set(names)):
        raise ValueError("CCDB_FRONTENDS must not contain duplicate frontend names")
    return names


class FrontendRouter:
    """Resolve across several frontends while creating on the primary one."""

    name = "multi"

    def __init__(self, primary: SessionFrontend) -> None:
        self._primary = primary
        self._frontends: dict[str, SessionFrontend] = {primary.name: primary}
        # The session host of each frontend that keeps its own ledger of
        # conversations (Console, Teams): what runs a turn that no person
        # typed — a wait result, a relayed message, a spawned child (#1846).
        self._hosts: dict[str, Any] = {}

    def add(self, frontend: SessionFrontend) -> None:
        if frontend.name in self._frontends:
            raise ValueError(f"frontend {frontend.name!r} is already registered")
        self._frontends[frontend.name] = frontend

    async def start(self) -> None:
        for frontend in self._frontends.values():
            await frontend.start()

    async def close(self) -> None:
        for frontend in reversed(tuple(self._frontends.values())):
            await frontend.close()

    async def resolve_surface(self, thread_key: ThreadKey) -> ConversationSurface | None:
        for frontend in self._frontends.values():
            surface = await frontend.resolve_surface(thread_key)
            if surface is not None:
                return surface
        return None

    async def create_surface(self, *, parent_id: str, title: str) -> ConversationSurface:
        """Open a conversation on the frontend *parent_id* belongs to.

        A parent another frontend recognises as its own (a Teams channel id)
        opens there; anything else opens on the primary, as before.
        """
        owner = self.frontend_for_parent(parent_id)
        frontend = self._frontends[owner] if owner is not None else self._primary
        return await frontend.create_surface(parent_id=parent_id, title=title)

    async def standing_surface(self, external_id: str, title: str) -> ConversationSurface | None:
        """The primary frontend's long-lived conversation *external_id*, opened on first use.

        Only a frontend that can reopen a conversation by its own id (the
        Console's ``open``) has one; elsewhere this is None and the caller
        keeps its old path (#1868).
        """
        opener = getattr(self._primary, "open", None)
        if opener is None:
            return None
        return await opener(external_id=external_id, title=title)

    def frontend_for_parent(self, parent_id: object) -> str | None:
        """The non-primary frontend whose own channel id *parent_id* is, or None."""
        if not isinstance(parent_id, str) or not parent_id:
            return None
        for name, frontend in self._frontends.items():
            if frontend is self._primary:
                continue
            claims = getattr(frontend, "claims_parent", None)
            if claims is not None and claims(parent_id):
                return name
        return None

    def attach_host(self, frontend_name: str, host: Any) -> None:
        """Let *host* run turns, marks and children for *frontend_name*'s conversations."""
        if frontend_name not in self._frontends:
            raise ValueError(f"frontend {frontend_name!r} is not registered")
        self._hosts[frontend_name] = host

    def host(self, frontend_name: str) -> Any:
        """The session host attached for *frontend_name*, or None."""
        return self._hosts.get(frontend_name)

    async def locate(self, thread_key: ThreadKey) -> Any:
        """The :class:`~claude_discord.conversation_reach.Located` conversation, or None.

        Only frontends with an attached host are asked: they answer from their
        own ledger, while asking Discord costs an API call per unknown key and
        is left to the caller's Discord path.
        """
        from .conversation_reach import Located

        for name, host in self._hosts.items():
            frontend = self._frontends.get(name)
            if frontend is None:
                continue
            surface = await frontend.resolve_surface(thread_key)
            if surface is not None:
                return Located(frontend=name, surface=surface, host=host)
        return None

    @property
    def primary(self) -> str:
        return self._primary.name

    def replace_primary(self, frontend: SessionFrontend) -> None:
        """Make *frontend* the one new conversations open on, dropping the old primary.

        A headless deployment builds the router around Discord (setup_bridge
        always does) and then hands it to the console: Discord cannot resolve
        or create anything without a login, so it must not stay in the chain.
        """
        self._frontends.pop(self._primary.name, None)
        self._hosts.pop(self._primary.name, None)
        self._frontends[frontend.name] = frontend
        self._primary = frontend


class TeamsSessionHost:
    """Turn trusted relayed activities into ordinary ccdb session turns."""

    def __init__(
        self,
        *,
        app_id: str,
        frontend: TeamsFrontend,
        ledger: Any,
        session_repo: Any,
        backend_factory: Any,
        backend_settings: Any,
        run_session: Callable[[RunConfig], Awaitable[str | None]] = run_claude_with_config,
        lounge_repo: Any = None,
        ask_repo: Any = None,
        usage_repo: Any = None,
        registry: Any = None,
        worktree_manager: Any = None,
        attention_recorder: AttentionRecorder | None = None,
        conversation_history: ConversationHistoryReader | None = None,
        commands: CommandRegistry | None = None,
        allowed_user_ids: frozenset[str] | None = None,
        operator_restricted: bool = False,
        labels: Any = None,
    ) -> None:
        self._app_id = app_id
        # Where this host keeps the name and outcome marker of a conversation
        # Teams gives no title (ConversationLabelRepository); None keeps none.
        self._labels = labels
        self._locks: dict[int, asyncio.Lock] = {}
        # Strong references to injected turns: the loop keeps only weak ones.
        self._tasks: set[asyncio.Task[Any]] = set()
        # Conversations whose next turn branches the session they resume (/fork).
        self._forks: set[int] = set()
        # The shared command registry (#1845): a message that names one of its
        # commands is answered here instead of going to the agent.
        self._commands = commands if commands is not None else default_registry()
        self._allowed_user_ids = allowed_user_ids
        self._operator_restricted = operator_restricted
        self._conversation_history = conversation_history or ConversationHistoryReader()
        self._attention_recorder = attention_recorder
        self._frontend = frontend
        self._ledger = ledger
        self._session_repo = session_repo
        self._factory = backend_factory
        self._settings = backend_settings
        self._run_session = run_session
        self._lounge_repo = lounge_repo
        self._ask_repo = ask_repo
        self._usage_repo = usage_repo
        self._registry = registry
        self._worktree_manager = worktree_manager

    async def handle(self, activity: InboundActivity) -> None:
        """Route one already-verified activity from the relay queue."""
        self._frontend.remember(activity.conversation_id, activity.service_url)

        if activity.type == "invoke":
            self._handle_invoke(activity)
            return
        if not activity.is_message or activity.is_from(self._app_id):
            return
        if activity.conversation_type != "personal" and not activity.mentions_bot(self._app_id):
            return

        prompt = activity.clean_text.strip()
        if not prompt:
            return

        parent_id = activity.channel_id or activity.team_id
        thread_key = await self._ledger.register(
            "teams",
            activity.conversation_id,
            parent_external_id=parent_id,
        )
        surface = await self._frontend.resolve_surface(thread_key)
        if surface is None:
            raise LookupError(f"Teams conversation {activity.conversation_id!r} cannot be resolved")
        await self._record_attention(activity, parent_id=parent_id, text=prompt)

        found = self._commands.match(prompt, TEAMS)
        if found is not None:
            spec, args = found
            reply = await self._commands.run(
                spec, self._command_context(thread_key, activity, surface), args
            )
            logger.info("Teams command /%s answered (ok=%s)", spec.name, reply.ok)
            if reply.text:
                await surface.send_text(reply.text)
            if reply.prompt is None:
                return
            prompt = reply.prompt

        # A person answered: whatever the marker asked for is no longer pending.
        await self._clear_outcome(thread_key)
        async with self._lock(thread_key):
            await self._run_turn(thread_key, surface, prompt)

    def _lock(self, thread_key: int) -> asyncio.Lock:
        """One turn at a time per conversation, whether a person or a wait started it."""
        return self._locks.setdefault(thread_key, asyncio.Lock())

    async def _run_turn(self, thread_key: int, surface: ConversationSurface, prompt: str) -> None:
        record = await self._session_repo.get(thread_key)
        backend = await self._settings.current_backend(thread_key)
        model = await self._settings.current_model(backend, thread_key)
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
            prompt = await carry_history_across_backends(
                self._conversation_history, record, backend, prompt
            )

        # Only the first turn branches; the next ones continue the branch it made.
        self._forks.discard(thread_key)
        effort = await self._settings.current_effort(backend, thread_key)
        if effort is not None and hasattr(runner, "effort"):
            runner.effort = effort
        await apply_connection(runner, self._settings, backend, thread_key)

        await self._run_session(
            RunConfig(
                surface=surface,
                runner=runner,
                repo=self._session_repo,
                prompt=prompt,
                session_id=session_id,
                lounge_repo=self._lounge_repo,
                ask_repo=self._ask_repo,
                usage_repo=self._usage_repo,
                registry=self._registry,
                worktree_manager=self._worktree_manager,
                backend_settings=self._settings,
                codex_command=self._factory.codex_command,
                claude_command=runner.command,
                session_origin="teams",
            )
        )

    # -- turns that no person typed (#1846) ------------------------------------

    async def inject(self, thread_key: int, prompt: str, *, author: str, interrupt: bool) -> str:
        """Run *prompt* as a turn here: a wait result, another session's message.

        Returns at once; the turn runs in the background behind any turn
        already running in the conversation. Teams has no Stop for a turn
        started elsewhere yet, so *interrupt* queues like a normal delivery.
        Raises LookupError when *thread_key* is not a Teams conversation.
        """
        from .conversation_reach import DELIVERY_QUEUED

        surface = await self._frontend.resolve_surface(thread_key)
        if surface is None:
            raise LookupError(f"unknown Teams conversation {thread_key}")
        logger.info(
            "Teams conversation %d: turn from %s (interrupt=%s)", thread_key, author, interrupt
        )
        self._background(thread_key, surface, prompt)
        return DELIVERY_QUEUED

    async def set_outcome(self, thread_key: int, outcome: str | None) -> Any:
        """Keep *outcome* in this conversation's label and say it in the conversation.

        A Teams reply chain has no title to prefix, so the marker a Discord
        title would show is posted as one line instead — the only place the
        person reading the conversation looks.
        """
        from .conversation_reach import MarkResult
        from .thread_marker import set_outcome_thread_name

        surface = await self._frontend.resolve_surface(thread_key)
        if surface is None:
            raise LookupError(f"unknown Teams conversation {thread_key}")
        current = await self._label(thread_key)
        marked = set_outcome_thread_name(current, outcome)
        if marked == current:
            return MarkResult(name=current, changed=False)
        if self._labels is not None:
            await self._labels.set(thread_key, marked)
        if outcome is not None:
            await surface.send_text(_outcome_line(marked, outcome))
        return MarkResult(name=marked, changed=True)

    async def spawn(
        self,
        *,
        parent_id: str,
        prompt: str,
        title: str,
        auto_start: bool = True,
        attachments: list[tuple[str, bytes]] | None = None,
        parent_thread_id: int | None = None,
        ai: Any = None,
    ) -> tuple[int, str]:
        """Open a new conversation under the Teams channel *parent_id* and start it.

        The child keeps *ai* as its own settings; without one it inherits the
        parent's child preferences, as a Console or Discord child does.
        Returns the new conversation's key and the name it is shown under.
        """
        from claude_code_core.frontend import OutboundFile

        from .thread_marker import mark_spawned_thread_name

        name = mark_spawned_thread_name(title, parent_thread_id=parent_thread_id)
        surface = await self._frontend.create_surface(parent_id=parent_id, title=name)
        key = int(surface.thread_key)
        if self._labels is not None:
            await self._labels.set(key, name)
        await self._pin_child_ai(key, ai, parent_thread_id)
        await surface.send_text(prompt)
        if attachments:
            await surface.deliver_files(
                [OutboundFile(display_name=n, blob=data) for n, data in attachments]
            )
        if auto_start:
            self._background(key, surface, prompt)
        return key, name

    async def open_session(
        self,
        *,
        near: int | None,
        title: str,
        prompt: str,
        resume: ResumeSession,
        ai: Any = None,
        auto_start: bool = True,
    ) -> tuple[int, str]:
        """Open a conversation that resumes an existing session (``/fork``, ``/resume``, #1870).

        It opens as a new reply chain in the channel of *near*, the
        conversation the command was typed in. A personal chat has no channel
        to open one in, so it raises LookupError there.
        """
        entry = await self._ledger.resolve(near) if near is not None else None
        parent_id = getattr(entry, "parent_external_id", None)
        if not parent_id:
            raise LookupError(
                "A new conversation can only be opened from a Teams channel, not a personal chat."
            )
        surface = await self._frontend.create_surface(parent_id=parent_id, title=title)
        key = int(surface.thread_key)
        await self._session_repo.save(
            thread_id=key,
            session_id=resume.session_id,
            working_dir=resume.working_dir,
            origin=resume.origin,
            summary=resume.summary,
            backend=resume.backend,
        )
        if self._labels is not None:
            await self._labels.set(key, title)
        await self._pin_child_ai(key, ai, None)
        if resume.fork:
            self._forks.add(key)
        await surface.send_text(f"**{title}**\n\n{prompt}")
        if auto_start:
            self._background(key, surface, prompt)
        return key, title

    async def _pin_child_ai(self, key: int, ai: Any, parent_thread_id: int | None) -> None:
        if ai is None and parent_thread_id is not None and hasattr(self._settings, "for_children"):
            preferences = self._settings.for_children()
            backend = await preferences.current_backend(parent_thread_id)
            model = await preferences.current_model(backend, parent_thread_id)
            effort = await preferences.current_effort(backend, parent_thread_id)
            await self._settings.pin_thread(key, backend, model, effort, None)
            return
        if ai is not None:
            await self._settings.pin_thread(
                key, ai.backend, ai.model, ai.effort, getattr(ai, "connection", None)
            )

    def _background(self, thread_key: int, surface: ConversationSurface, prompt: str) -> None:
        async def run() -> None:
            async with self._lock(thread_key):
                await self._run_turn(thread_key, surface, prompt)

        task = asyncio.create_task(run(), name=f"ccdb-teams-turn-{thread_key}")
        self._tasks.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.error("A Teams turn failed", exc_info=task.exception())

    async def drain(self) -> None:
        """Wait for every turn started in the background (tests, shutdown)."""
        while self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    async def _label(self, thread_key: int) -> str:
        stored = await self._labels.get(thread_key) if self._labels is not None else None
        return stored or _DEFAULT_LABEL

    async def _clear_outcome(self, thread_key: int) -> None:
        if self._labels is None:
            return
        try:
            current = await self._labels.get(thread_key)
            if current is None:
                return
            from .thread_marker import set_outcome_thread_name

            cleared = set_outcome_thread_name(current, None)
            if cleared != current:
                await self._labels.set(thread_key, cleared)
        except Exception:
            logger.warning("Could not clear the marker of Teams conversation %d", thread_key)

    def is_authorized(self, user_id: str) -> bool:
        """Whether *user_id* may run privileged commands (``/backend``, ``/sandbox`` …).

        ``CCDB_TEAMS_ALLOWED_USER_IDS`` names them. Without it, Teams follows the
        deployment: open when Discord is open (no ``allowed_user_ids``), closed
        when Discord is restricted — Teams never grants what Discord withholds.
        """
        if self._allowed_user_ids is not None:
            return bool(user_id) and user_id in self._allowed_user_ids
        return not self._operator_restricted

    def _command_context(
        self, thread_key: int, activity: InboundActivity, surface: ConversationSurface
    ) -> CommandContext:
        aad = activity.raw.get("from")
        aad_id = aad.get("aadObjectId") if isinstance(aad, dict) else None
        ids = [i for i in (activity.from_id, aad_id) if isinstance(i, str) and i]
        return CommandContext(
            frontend=TEAMS,
            thread_key=thread_key,
            authorized=any(self.is_authorized(i) for i in ids),
            services=_TeamsServices(self),
            actor_id=activity.from_id,
            extras={"post": surface.send_text},
        )

    async def _record_attention(
        self, activity: InboundActivity, *, parent_id: str | None, text: str
    ) -> None:
        recorder = self._attention_recorder
        if recorder is None or not recorder.enabled or not activity.id:
            return
        await recorder.record(teams_activity(activity, parent_id=parent_id, text=text))

    def _handle_invoke(self, activity: InboundActivity) -> None:
        if activity.raw.get("name") != "adaptiveCard/action":
            return
        value = activity.raw.get("value")
        action = value.get("action") if isinstance(value, dict) else None
        data = action.get("data") if isinstance(action, dict) else None
        if not self._frontend.interactions.resolve(activity.conversation_id, data):
            logger.info("A relayed Teams card action did not match a live prompt")


_DEFAULT_LABEL = "Teams conversation"

#: What each outcome asks of the person, said in the conversation itself.
_OUTCOME_LINES = {
    "candidate": "This work looks finished and is ready to close.",
    "done": "Closed.",
    "waiting": "Waiting for your reply.",
    "review": "Ready for you to look over.",
    "action": "Waiting for you to do something outside this chat.",
    "error": "The last turn ended in an error.",
}


def _outcome_line(marked: str, outcome: str) -> str:
    marker = marked.split(" ", 1)[0]
    return f"{marker} {_OUTCOME_LINES.get(outcome, outcome)}"


class _TeamsServices:
    """What a command may reach from a Teams conversation: the host's own stores."""

    def __init__(self, host: TeamsSessionHost) -> None:
        self.session_repo = host._session_repo
        #: Opens conversations that resume a session (/fork, /resume, /sync-sessions).
        self.session_host = host
        self.backend_settings = host._settings
        self.settings_repo = getattr(host._settings, "repo", None)
        self.usage_repo = host._usage_repo
        recorder = host._attention_recorder
        self.attention_repo = getattr(recorder, "repo", None)
        self.attention_params = getattr(getattr(recorder, "config", None), "params", None)
        self.worktree_manager = host._worktree_manager
        self.session_registry = host._registry


def parse_teams_user_ids(value: str) -> frozenset[str] | None:
    """``CCDB_TEAMS_ALLOWED_USER_IDS``: comma-separated Teams or Entra object ids."""
    ids = frozenset(part.strip() for part in value.split(",") if part.strip())
    return ids or None


def teams_activity(activity: InboundActivity, *, parent_id: str | None, text: str) -> HumanActivity:
    """Describe a Teams message as human activity — metadata only, never the text."""
    conversation = activity.raw.get("conversation")
    title = conversation.get("name") if isinstance(conversation, dict) else None
    attachments = activity.raw.get("attachments")
    # Teams repeats the message body as a text/html attachment; that is not a file.
    files = (
        [a for a in attachments if isinstance(a, dict) and a.get("contentType") != "text/html"]
        if isinstance(attachments, list)
        else []
    )
    raw_time = activity.raw.get("timestamp")
    try:
        occurred_at = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
        if occurred_at.tzinfo is None:
            raise ValueError("naive timestamp")
    except ValueError:
        occurred_at = datetime.now(UTC)
    return HumanActivity(
        frontend="teams",
        conversation_id=activity.conversation_id,
        parent_id=parent_id,
        thread_title=title if isinstance(title, str) and title else None,
        author_id=activity.from_id,
        occurred_at=occurred_at,
        char_count=len(text),
        attachment_count=len(files),
        message_id=activity.id,
    )


class TeamsRuntime:
    """Resources whose lifetime matches the normal bot process."""

    def __init__(
        self,
        *,
        frontend: TeamsFrontend,
        puller: ActivityPuller,
        session: ClientSession,
        host: TeamsSessionHost | None = None,
    ):
        self.frontend = frontend
        #: Runs turns no person typed (waits, relays, spawns); attached to the router.
        self.host = host
        self._puller = puller
        self._session = session
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    async def start(self) -> None:
        await self._puller.start()
        self._running = True

    async def close(self) -> None:
        await self._puller.close()
        await self._session.close()
        self._running = False


async def build_teams_runtime(
    env: Mapping[str, str],
    *,
    components: Any,
    backend_factory: Any,
    registry: Any = None,
    worktree_manager: Any = None,
    operator_restricted: bool = False,
) -> TeamsRuntime:
    """Assemble the private-side Teams transport from existing components."""
    from aiohttp import ClientSession

    from claude_teams.config import TeamsConfig
    from claude_teams.connector import BotConnector
    from claude_teams.frontend import TeamsFrontend
    from claude_teams.http import bytes_putter, form_poster, json_poster, json_putter
    from claude_teams.relay import ActivityPuller
    from claude_teams.relay.storage_queue import StorageQueue, aiohttp_request
    from claude_teams.token import OutboundTokenProvider

    from .database.conversation_label_repo import ConversationLabelRepository

    config = TeamsConfig.from_env(env)
    if config.app_password is None:
        raise ValueError("CCDB_TEAMS_APP_PASSWORD is required on the private session host")
    queue_url = env.get("CCDB_TEAMS_QUEUE_URL", "").strip()
    if not queue_url:
        raise ValueError("CCDB_TEAMS_QUEUE_URL is required for the Teams frontend")

    session = ClientSession()
    try:
        connector = BotConnector(
            OutboundTokenProvider(
                config.tenant_id,
                config.app_id,
                config.app_password,
                form_poster(session),
            ),
            json_poster(session),
            json_putter(session),
        )
        frontend = TeamsFrontend(
            connector,
            components.frontend_threads,
            default_service_url=config.service_url or None,
        )
        host = TeamsSessionHost(
            app_id=config.app_id,
            frontend=frontend,
            ledger=components.frontend_threads,
            session_repo=components.session_repo,
            backend_factory=backend_factory,
            backend_settings=components.backend_settings,
            lounge_repo=components.lounge_repo,
            ask_repo=components.ask_repo,
            usage_repo=components.usage_repo,
            registry=registry,
            worktree_manager=worktree_manager,
            attention_recorder=getattr(components, "attention_recorder", None),
            commands=getattr(components, "command_registry", None),
            allowed_user_ids=parse_teams_user_ids(env.get("CCDB_TEAMS_ALLOWED_USER_IDS", "")),
            operator_restricted=operator_restricted,
            labels=ConversationLabelRepository(components.frontend_threads.db_path),
        )
        queue = StorageQueue(queue_url, aiohttp_request(session))
        puller = ActivityPuller(queue, host.handle, on_service_url=frontend.remember)
        # Keep the upload transport constructed beside the connector. File-consent
        # dispatch is added here once its relay-specific acknowledgement contract
        # can be represented without pretending the private host owns the HTTP reply.
        _ = bytes_putter(session)
        return TeamsRuntime(frontend=frontend, puller=puller, session=session, host=host)
    except Exception:
        with contextlib.suppress(Exception):
            await session.close()
        raise
