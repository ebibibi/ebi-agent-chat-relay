"""Running ccdb with no Discord login (``CCDB_FRONTENDS`` without ``discord``)."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

import pytest

from claude_code_core.memory_surface import MemoryFrontend
from claude_discord.bot import ClaudeDiscordBot
from claude_discord.main import headless_problems, load_config
from claude_discord.teams_integration import FrontendRouter, parse_frontends

CONSOLE_ENV = {"API_PORT": "8099", "CCDB_CONSOLE_PORT": "8100"}


def test_console_is_a_known_frontend() -> None:
    assert parse_frontends("console") == ("console",)
    assert parse_frontends("console,teams") == ("console", "teams")


class TestHeadlessProblems:
    def test_a_console_deployment_with_its_ports_is_fine(self) -> None:
        assert headless_problems(("console",), CONSOLE_ENV) == []

    def test_the_console_needs_both_ports(self) -> None:
        problems = headless_problems(("console",), {})
        assert any("API_PORT" in p for p in problems)
        assert any("CCDB_CONSOLE_PORT" in p for p in problems)

    def test_teams_alone_is_reachable(self) -> None:
        assert headless_problems(("teams",), {}) == []


class TestLoadConfig:
    def test_discord_credentials_are_not_required_without_discord(self) -> None:
        env = {"CCDB_FRONTENDS": "console", **CONSOLE_ENV}
        with patch("claude_discord.main.load_dotenv"), patch.dict("os.environ", env, clear=True):
            config = load_config()
        assert config["frontends"] == "console"
        assert config["token"] == ""

    def test_an_unreachable_headless_deployment_is_refused(self) -> None:
        env = {"CCDB_FRONTENDS": "console"}
        with (
            patch("claude_discord.main.load_dotenv"),
            patch.dict("os.environ", env, clear=True),
            pytest.raises(SystemExit),
        ):
            load_config()

    def test_discord_still_requires_its_token(self) -> None:
        env = {"CCDB_FRONTENDS": "discord,console", "DISCORD_CHANNEL_ID": "1", **CONSOLE_ENV}
        with (
            patch("claude_discord.main.load_dotenv"),
            patch.dict("os.environ", env, clear=True),
            pytest.raises(SystemExit),
        ):
            load_config()


async def test_a_headless_bot_waits_for_frontends_but_not_a_discord_login() -> None:
    from claude_discord.main import _resume_headless_sessions

    bot = ClaudeDiscordBot(channel_id=0, headless=True)
    ready = asyncio.create_task(bot.wait_until_ready())
    try:
        await asyncio.sleep(0)
        assert not ready.done(), "scheduled work must wait for frontend setup and adoption"
        await _resume_headless_sessions(bot)
        await asyncio.wait_for(ready, timeout=1)
        # Later callers must also pass without a Discord login.
        await asyncio.wait_for(bot.wait_until_ready(), timeout=1)
    finally:
        ready.cancel()
        await asyncio.gather(ready, return_exceptions=True)


async def test_scheduler_does_not_claim_due_work_before_headless_frontends_are_ready() -> None:
    from unittest.mock import AsyncMock

    from claude_discord.cogs.scheduler import SchedulerCog
    from claude_discord.main import _resume_headless_sessions

    bot = ClaudeDiscordBot(channel_id=0, headless=True)
    checked = asyncio.Event()

    async def get_due():
        checked.set()
        return []

    repo = MagicMock(get_due=AsyncMock(side_effect=get_due))
    cog = SchedulerCog(bot, MagicMock(), repo=repo)
    cog._start_marker_reconcile = MagicMock()
    await cog.cog_load()
    try:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(checked.wait(), timeout=0.05)
        repo.get_due.assert_not_awaited()
        await _resume_headless_sessions(bot)
        await asyncio.wait_for(checked.wait(), timeout=1)
        repo.get_due.assert_awaited_once()
    finally:
        loop_task = cog._master_loop.get_task()
        cog.cog_unload()
        if loop_task is not None:
            await asyncio.gather(loop_task, return_exceptions=True)


class TestReplacePrimary:
    async def test_new_conversations_open_on_the_new_primary(self) -> None:
        discord = MemoryFrontend(name="discord")
        console = MemoryFrontend(name="console")
        router = FrontendRouter(discord)

        router.replace_primary(console)
        surface = await router.create_surface(parent_id="tasks", title="nightly")

        assert router.primary == "console"
        assert surface.frontend == "console"
        assert discord.created_titles == []

    async def test_the_old_primary_no_longer_resolves(self) -> None:
        discord = MemoryFrontend(name="discord")
        old = await discord.create_surface(parent_id="c", title="t")
        router = FrontendRouter(discord)
        router.replace_primary(MemoryFrontend(name="console"))
        assert await router.resolve_surface(old.thread_key) is None


async def test_the_console_becomes_primary_on_a_headless_bot(tmp_path) -> None:
    from claude_discord.console.conversations import ConversationRepository
    from claude_discord.console.server import _build_session_host
    from claude_discord.database.frontend_thread_repo import FrontendThreadRepository
    from claude_discord.database.models import init_db

    db = str(tmp_path / "sessions.db")
    await init_db(db)
    router = FrontendRouter(MemoryFrontend(name="discord"))
    api = MagicMock()
    api.bot.headless = True
    api.components.frontend = router
    api.components.frontend_threads = FrontendThreadRepository(db)
    conversations = ConversationRepository(db)
    await conversations.init_db()

    host = await _build_session_host(api, conversations)

    assert host is not None
    assert router.primary == "console"


async def test_headless_startup_restores_pending_sessions_after_host_is_ready() -> None:
    from unittest.mock import AsyncMock

    from claude_discord.main import _resume_headless_sessions

    bot = MagicMock()
    cog = MagicMock()
    cog.on_ready = AsyncMock()
    bot.get_cog.return_value = cog
    await _resume_headless_sessions(bot)
    cog.on_ready.assert_awaited_once()
    bot.start.assert_not_called()


def test_headless_config_ignores_leftover_discord_identifiers() -> None:
    env = {
        "CCDB_FRONTENDS": "console",
        **CONSOLE_ENV,
        "DISCORD_CHANNEL_ID": "unused-channel",
        "DISCORD_OWNER_ID": "unused-owner",
    }
    with patch("claude_discord.main.load_dotenv"), patch.dict("os.environ", env, clear=True):
        config = load_config()
    assert config["channel_id"] == ""
    assert config["owner_id"] == ""
