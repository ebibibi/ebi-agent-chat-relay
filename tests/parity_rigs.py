"""One test double per frontend, so a parity scenario is written once (ADR-0040, #1841).

A rig is a deployment in which people use one frontend: the real adapter for
that frontend (``DiscordFrontend``, ``ConsoleFrontend``, ``TeamsFrontend``) on
fakes of its platform, the process host the feature code reads (``rig.bot``),
the ``FrontendRouter`` composed the way production composes it, and that
frontend's real inbound path for a human reply. Only the agent run itself is
replaced: every turn that would start a CLI is recorded in ``rig.turns``.

What each rig composes mirrors production on purpose, because that is where
the gaps are:

* Discord: the router's primary is Discord (``setup.py``).
* Console: a headless deployment, Console primary (``console/server.py``).
* Teams: Discord stays primary and Teams is added (``main.py``), because a
  deployment cannot select Teams alone yet.
"""

from __future__ import annotations

import abc
import asyncio
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord

from claude_code_core.frontend import SessionFrontend
from claude_code_core.session_repo import SessionRepository
from claude_discord.cogs.claude_chat import ClaudeChatCog
from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.host import ConsoleSessionHost
from claude_discord.console.surface import ConsoleFrontend
from claude_discord.database.conversation_label_repo import ConversationLabelRepository
from claude_discord.database.frontend_thread_repo import FrontendThreadRepository
from claude_discord.database.models import init_db
from claude_discord.database.pending_opening_repo import PendingOpeningRepository
from claude_discord.frontend import DiscordFrontend
from claude_discord.teams_integration import FrontendRouter, TeamsSessionHost
from claude_discord.utils.tasks import drain_tasks
from claude_teams.activity import parse_activity
from claude_teams.frontend import TeamsFrontend
from tests.test_teams_frontend import SERVICE_URL, Creator, FakeLedger

__all__ = ["RIGS", "ConsoleRig", "DiscordRig", "ParityRig", "TeamsRig", "Turn", "build_rig"]

BOT_USER_ID = 7000
DISCORD_CHANNEL_ID = 4001
TEAMS_APP_ID = "bot-id"
TEAMS_CHANNEL = "19:team-channel@thread.tacv2"


@dataclass(frozen=True)
class Turn:
    """An agent turn that would have started: where, with what, resuming what."""

    frontend: str
    thread_key: int
    prompt: str
    session_id: str | None


def _not_found() -> discord.NotFound:
    return discord.NotFound(MagicMock(status=404), "Unknown Channel")


def _backend_settings() -> MagicMock:
    settings = MagicMock()
    settings.current_backend = AsyncMock(return_value="claude")
    settings.current_model = AsyncMock(return_value=None)
    settings.current_effort = AsyncMock(return_value=None)
    settings.pin_thread = AsyncMock()
    settings.for_children = MagicMock(return_value=settings)
    settings.repo = None
    return settings


class ParityRig(abc.ABC):
    """What a scenario may touch. Subclasses wire one frontend."""

    name: str
    #: The frontend under test (the real adapter on platform fakes).
    frontend: SessionFrontend
    #: The router as production composes it for this deployment.
    router: FrontendRouter
    #: The process host feature code reads (``bot.cogs``, ``bot.get_channel``...).
    bot: Any
    #: Where new conversations open on this frontend.
    parent_id: str
    #: Set on a deployment whose control plane knows Console conversations.
    console_conversations: ConversationRepository | None = None

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self.sessions = SessionRepository(db_path)
        self.turns: list[Turn] = []

    async def record_run(self, config: Any) -> str | None:
        """Stands in for ``run_claude_with_config``: note the turn, start nothing."""
        self.turns.append(
            Turn(
                frontend=config.surface.frontend,
                thread_key=config.surface.thread_key,
                prompt=config.prompt,
                session_id=config.session_id,
            )
        )
        return config.session_id

    async def open_conversation(self, title: str = "parity") -> int:
        surface = await self.frontend.create_surface(parent_id=self.parent_id, title=title)
        return int(surface.thread_key)

    @abc.abstractmethod
    async def reply(self, thread_key: int, text: str) -> None:
        """A person replies in the conversation, through this frontend's inbound path."""

    @abc.abstractmethod
    async def visible_text(self, thread_key: int) -> list[str]:
        """What a person reading the conversation sees, one entry per message."""

    @abc.abstractmethod
    async def title(self, thread_key: int) -> str | None:
        """The name the conversation is listed under, where the frontend has one."""

    async def drain(self) -> None:  # noqa: B027 - most rigs run turns inline
        """Wait for turns started in the background."""


# ---------------------------------------------------------------------------
# Discord
# ---------------------------------------------------------------------------


class _DiscordBot:
    """Just enough discord.py ``Bot`` for the frontend, the chat cog and the API."""

    def __init__(self) -> None:
        self.user = SimpleNamespace(id=BOT_USER_ID)
        self.headless = False
        self.channel_id = DISCORD_CHANNEL_ID
        self.frontend_router: Any = None
        self.console_sessions = None
        self.cogs: dict[str, Any] = {}
        self.channels: dict[int, Any] = {}
        self.posted: dict[int, list[str]] = {}
        self._next_thread_id = 5001
        self.channels[DISCORD_CHANNEL_ID] = self._channel()

    def _channel(self) -> MagicMock:
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = DISCORD_CHANNEL_ID
        seed = MagicMock(spec=discord.Message)
        seed.create_thread = AsyncMock(side_effect=self._create_thread)
        channel.send = AsyncMock(return_value=seed)
        channel.create_thread = AsyncMock(side_effect=self._create_thread)
        return channel

    async def _create_thread(self, name: str, **_: object) -> MagicMock:
        thread = MagicMock(spec=discord.Thread)
        thread.id = self._next_thread_id
        self._next_thread_id += 1
        thread.name = name
        thread.parent_id = DISCORD_CHANNEL_ID
        thread.owner_id = BOT_USER_ID
        self.posted[thread.id] = []
        thread.send = AsyncMock(side_effect=self._recorder(thread.id))
        thread.history = self._history(thread.id)

        async def edit(**fields: Any) -> MagicMock:
            if "name" in fields:
                thread.name = fields["name"]
            return thread

        thread.edit = AsyncMock(side_effect=edit)
        thread.add_user = AsyncMock()
        self.channels[thread.id] = thread
        return thread

    def _recorder(self, thread_id: int) -> Any:
        async def send(content: str | None = None, **kwargs: Any) -> MagicMock:
            embed = kwargs.get("embed")
            text = content if content is not None else getattr(embed, "description", None)
            self.posted[thread_id].append(str(text or ""))
            message = MagicMock(spec=discord.Message)
            message.id = len(self.posted[thread_id])
            return message

        return send

    def _history(self, thread_id: int) -> Any:
        """What the bot posted, oldest first (the rig does not record human messages)."""

        async def history(**_: object) -> Any:
            for text in list(self.posted[thread_id]):
                message = MagicMock(spec=discord.Message)
                message.author = SimpleNamespace(bot=True)
                message.content = text
                yield message

        return history

    def get_channel(self, channel_id: int) -> Any:
        return self.channels.get(channel_id)

    async def fetch_channel(self, channel_id: int) -> Any:
        found = self.channels.get(channel_id)
        if found is None:
            raise _not_found()
        return found

    async def wait_until_ready(self) -> None:
        return None


class DiscordRig(ParityRig):
    name = "discord"
    parent_id = str(DISCORD_CHANNEL_ID)

    def __init__(self, db_path: str) -> None:
        super().__init__(db_path)
        self.bot = _DiscordBot()
        self.frontend = DiscordFrontend(self.bot)  # type: ignore[arg-type]
        self.router = FrontendRouter(self.frontend)
        self.bot.frontend_router = self.router
        self.chat = ClaudeChatCog(bot=self.bot, repo=self.sessions, runner=MagicMock())  # type: ignore[arg-type]
        # Everything after the decision to run a turn is Discord rendering and the CLI.
        self.chat._run_claude = self._run_claude  # type: ignore[method-assign]
        self.chat._schedule_clear_done_marker = lambda thread: None  # type: ignore[method-assign]
        self.chat._schedule_retitle = lambda thread, text: None  # type: ignore[method-assign]
        self.bot.cogs["ClaudeChatCog"] = self.chat
        self._inflight = 0
        self.chat.deliver_relayed_message = self._track(self.chat.deliver_relayed_message)  # type: ignore[method-assign]

    async def _run_claude(
        self, user_message: Any, thread: Any, prompt: str, session_id: str | None, **_: Any
    ) -> None:
        self.turns.append(Turn("discord", int(thread.id), prompt, session_id))

    async def reply(self, thread_key: int, text: str) -> None:
        message = MagicMock(spec=discord.Message)
        message.id = 900_000 + len(self.turns)
        message.channel = self.bot.get_channel(thread_key)
        message.content = text
        message.attachments = []
        message.author = MagicMock()
        message.author.bot = False
        await self.chat._handle_thread_reply(message)

    async def visible_text(self, thread_key: int) -> list[str]:
        return list(self.bot.posted.get(thread_key, []))

    def _track(self, method: Any) -> Any:
        async def tracked(*args: Any, **kwargs: Any) -> Any:
            self._inflight += 1
            try:
                return await method(*args, **kwargs)
            finally:
                self._inflight -= 1

        return tracked

    async def drain(self) -> None:
        # The API starts a Discord relay with a bare create_task: let it start, then wait.
        await asyncio.sleep(0)
        for _ in range(500):
            if not self._inflight:
                return
            await asyncio.sleep(0.01)

    async def title(self, thread_key: int) -> str | None:
        thread = self.bot.channels.get(thread_key)
        return None if thread is None else str(thread.name)


# ---------------------------------------------------------------------------
# Ebi AI Console
# ---------------------------------------------------------------------------


class ConsoleRig(ParityRig):
    name = "console"
    parent_id = "1000"

    def __init__(self, db_path: str, files_dir: Path) -> None:
        super().__init__(db_path)
        self.console_conversations = ConversationRepository(db_path)
        self.frontend = ConsoleFrontend(
            self.console_conversations, FrontendThreadRepository(db_path), files_dir=files_dir
        )
        self.host = ConsoleSessionHost(
            frontend=self.frontend,
            session_repo=self.sessions,
            backend_factory=MagicMock(),
            backend_settings=_backend_settings(),
            run_session=self.record_run,
        )
        # A headless deployment: no Discord login, the Console is primary.
        self.bot = SimpleNamespace(
            headless=True,
            console_sessions=self.host,
            cogs={},
            get_channel=lambda channel_id: None,
            fetch_channel=AsyncMock(side_effect=_not_found()),
            wait_until_ready=AsyncMock(),
        )
        self.router = FrontendRouter(DiscordFrontend(self.bot))  # type: ignore[arg-type]
        self.router.replace_primary(self.frontend)
        self.router.attach_host(self.frontend.name, self.host)  # as console/server.py does
        self.bot.frontend_router = self.router

    async def setup(self) -> None:
        await self.console_conversations.init_db()

    async def reply(self, thread_key: int, text: str) -> None:
        await self.host.reply(thread_key, text, "owner", metered=True)
        await self.drain()

    async def visible_text(self, thread_key: int) -> list[str]:
        return [m.content for m in await self.console_conversations.history(thread_key, 200)]

    async def title(self, thread_key: int) -> str | None:
        conversation = await self.console_conversations.get(thread_key)
        return None if conversation is None else conversation.name

    async def drain(self) -> None:
        await drain_tasks(self.host._tasks)


# ---------------------------------------------------------------------------
# Teams
# ---------------------------------------------------------------------------


class _RecordingConnector:
    """The Bot Connector, remembering what each conversation was sent."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []

    async def send_activity(self, ref: Any, body: Any) -> str:
        self.sent.append((ref.conversation_id, body))
        return f"activity-{len(self.sent)}"

    async def update_activity(self, ref: Any, activity_id: str, body: Any) -> None:
        self.sent.append((ref.conversation_id, body))


class TeamsRig(ParityRig):
    name = "teams"
    parent_id = TEAMS_CHANNEL

    def __init__(self, db_path: str) -> None:
        super().__init__(db_path)
        self.connector = _RecordingConnector()
        self.ledger = FakeLedger()
        self.frontend = TeamsFrontend(
            self.connector,  # type: ignore[arg-type]
            self.ledger,  # type: ignore[arg-type]
            create_conversation=Creator(),
            default_service_url=SERVICE_URL,
        )
        runner = SimpleNamespace(command="claude", working_dir="/work")
        self.host = TeamsSessionHost(
            app_id=TEAMS_APP_ID,
            frontend=self.frontend,
            ledger=self.ledger,
            session_repo=self.sessions,
            backend_factory=SimpleNamespace(
                build=MagicMock(return_value=runner), codex_command="codex"
            ),
            backend_settings=_backend_settings(),
            run_session=self.record_run,
            labels=ConversationLabelRepository(db_path),
            openings=PendingOpeningRepository(db_path),
        )
        # Teams runs beside Discord: the chat cog is loaded, the Discord thread is not there.
        chat = MagicMock()
        chat.deliver_relayed_message = AsyncMock()
        self.bot = SimpleNamespace(
            headless=False,
            console_sessions=None,
            cogs={"ClaudeChatCog": chat},
            get_channel=lambda channel_id: None,
            fetch_channel=AsyncMock(side_effect=_not_found()),
            wait_until_ready=AsyncMock(),
        )
        self.router = FrontendRouter(DiscordFrontend(self.bot))  # type: ignore[arg-type]
        self.router.add(self.frontend)
        self.router.attach_host(self.frontend.name, self.host)  # as main.py does
        self.bot.frontend_router = self.router
        # A deployment that runs automation in Teams names the channel (CCDB_EVENT_PARENT_ID).
        self.bot.event_parent_id = TEAMS_CHANNEL

    async def reply(self, thread_key: int, text: str) -> None:
        entry = self.ledger.rows[thread_key]
        activity = parse_activity(
            {
                "type": "message",
                "id": f"activity-in-{len(self.turns)}",
                "serviceUrl": SERVICE_URL,
                "conversation": {"id": entry.external_id, "conversationType": "channel"},
                "from": {"id": "user-1", "name": "User"},
                "recipient": {"id": TEAMS_APP_ID},
                "text": f"<at>Relay</at> {text}",
                "entities": [
                    {
                        "type": "mention",
                        "mentioned": {"id": TEAMS_APP_ID},
                        "text": "<at>Relay</at>",
                    }
                ],
                "channelData": {"channel": {"id": TEAMS_CHANNEL}, "tenant": {"id": "tenant-1"}},
            }
        )
        await self.host.handle(activity)

    async def visible_text(self, thread_key: int) -> list[str]:
        entry = self.ledger.rows.get(thread_key)
        if entry is None:
            return []
        return [
            str(body)
            for conversation, body in self.connector.sent
            if conversation == entry.external_id
        ]

    async def title(self, thread_key: int) -> str | None:
        return None  # a Teams reply chain has no name; marks are said in the conversation

    async def drain(self) -> None:
        await self.host.drain()


# ---------------------------------------------------------------------------


RIGS: tuple[str, ...] = ("discord", "console", "teams")


async def build_rig(name: str, tmp_path: Path) -> ParityRig:
    """A fresh rig on its own database under *tmp_path*."""
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    db_path = str(root / "sessions.db")
    await init_db(db_path)
    if name == "discord":
        return DiscordRig(db_path)
    if name == "console":
        rig = ConsoleRig(db_path, root / "console_files")
        await rig.setup()
        return rig
    if name == "teams":
        return TeamsRig(db_path)
    raise ValueError(f"no parity rig for {name!r}")
