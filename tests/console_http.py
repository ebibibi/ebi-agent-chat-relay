"""Build an isolated Console API double and an aiohttp client for a real Console."""

from unittest.mock import MagicMock

from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.server import ConsoleServer


def console_api() -> MagicMock:
    """An empty board, with no Discord channels, session store or lineage."""
    api = MagicMock()
    api.default_channel_id = None
    api.lineage_repo = None
    api.session_repo = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    return api


def console_http(console: ConsoleServer) -> TestClient:
    """TestServer owns the HTTP listener, so it must also run Console cleanup.

    The board version reader has its own connection outside the SQLite pool.
    """

    async def stop(_app) -> None:
        await console.stop()

    console.app.on_cleanup.append(stop)
    return TestClient(TestServer(console.app))
