"""Closing a test client also releases the board's dedicated version connection."""

import pytest

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from tests.console_http import console_api, console_http


async def test_client_closes_board_reader_even_on_error(tmp_path):
    work = WorkItemRepository(str(tmp_path / "sessions.db"))
    await work.init_db()
    auth = ConsoleAuthenticator(ConsoleAuthConfig(token="t" * 40))
    console = ConsoleServer(console_api(), work, auth, port=0)
    with pytest.raises(RuntimeError, match="test failed"):
        async with console_http(console):
            assert await console._db_version.read() is not None
            reader = console._db_version._conn
            raise RuntimeError("test failed")
    try:
        assert reader is not None
        assert console._db_version._conn is None
        with pytest.raises(ValueError):
            await reader.execute_fetchall("SELECT 1")
    finally:
        await console.stop()
