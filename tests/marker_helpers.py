"""Discord thread doubles and opt-in fixtures for the marker endpoints."""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_code_core.memory_surface import MemorySurface
from claude_discord.cogs.run_config import RunConfig
from claude_discord.database.lineage_repo import ThreadLineageRepository
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.discord_ui.chunker import DISCORD_CAPABILITIES
from claude_discord.ext.api_server import ApiServer


def editable_thread(name: str, *, thread_id: int | None = None) -> MagicMock:
    thread = MagicMock(spec=discord.Thread)
    if thread_id is not None:
        thread.id = thread_id
    thread.name = name
    thread.edit = AsyncMock()
    return thread


@pytest.fixture
def bot() -> MagicMock:
    bot = MagicMock()
    bot.cogs = {}
    bot.get_channel.return_value = None
    bot.fetch_channel = AsyncMock(side_effect=RuntimeError("Unknown Channel"))
    return bot


@pytest.fixture
async def api_client(
    bot: MagicMock, api_notifications: NotificationRepository
) -> AsyncIterator[TestClient]:
    api = ApiServer(repo=api_notifications, bot=bot, default_channel_id=1, host="127.0.0.1", port=0)
    async with TestClient(TestServer(api.app)) as client:
        yield client


def marker_config(
    prompt: str, *, api_port: int | None = 8080, discord_surface: bool = True
) -> RunConfig:
    runner = MagicMock()
    runner.working_dir = "/tmp/example"
    runner.api_port = api_port
    surface = (
        MemorySurface(capabilities=DISCORD_CAPABILITIES) if discord_surface else MemorySurface()
    )
    return RunConfig(surface=surface, runner=runner, prompt=prompt)


def completion_server(
    notifications: NotificationRepository, lineage: ThreadLineageRepository
) -> ApiServer:
    bot = MagicMock()
    bot.cogs = {"ClaudeChatCog": MagicMock(_active_runners={})}
    bot.session_registry = None
    return ApiServer(
        repo=notifications,
        bot=bot,
        default_channel_id=1,
        host="127.0.0.1",
        port=0,
        lineage_repo=lineage,
    )
