"""Shared HTTP clients for tests of Console pages and switches."""

from unittest.mock import MagicMock

import aiosqlite
import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_code_core import sqlite_pool
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.pages_repo import PageRepository
from claude_discord.database.switches_repo import SwitchRepository
from claude_discord.ext.api_server import ApiServer

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}


@pytest.fixture
async def page_repo(tmp_path):
    pages = PageRepository(str(tmp_path / "sessions.db"))
    await pages.init_db()
    yield pages
    await sqlite_pool.close_all()


def _api(repo: PageRepository | SwitchRepository) -> ApiServer:
    """Attach the repository after route registration, as in the running relay."""
    bot = MagicMock()
    bot.get_channel.return_value = None
    bot.cogs = {}
    api = ApiServer(repo=MagicMock(), bot=bot, port=0)
    if isinstance(repo, PageRepository):
        api.page_repo = repo
    else:
        api.switch_repo = repo
    return api


@pytest.fixture(name="rest")
async def rest_client(repo):
    async with TestClient(TestServer(_api(repo).app)) as client:
        yield client


@pytest.fixture(name="console")
async def console_client(tmp_path, repo, monkeypatch):
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path / "empty-vault"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    work = WorkItemRepository(str(tmp_path / "sessions.db"))
    await work.init_db()
    auth = ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN))
    server = ConsoleServer(_api(repo), work, auth, port=0)
    async with TestClient(TestServer(server.app)) as client:
        yield client


@pytest.fixture
async def legacy_page_repo(tmp_path):
    """Open a database created before the posting and card fields were added."""
    db = str(tmp_path / "old.db")
    async with aiosqlite.connect(db) as conn:
        await conn.executescript(
            """
            CREATE TABLE console_pages (
                slug TEXT PRIMARY KEY, title TEXT NOT NULL,
                open_label TEXT NOT NULL DEFAULT '', done_label TEXT NOT NULL DEFAULT '',
                skip_label TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE console_page_items (
                page_slug TEXT NOT NULL, key TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
                url TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
                state TEXT NOT NULL DEFAULT 'open', resolved_by TEXT NOT NULL DEFAULT '',
                result_url TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
                resolved_at TEXT NOT NULL DEFAULT '', PRIMARY KEY (page_slug, key));
            INSERT INTO console_pages VALUES ('x-posts', 'X', '', '', '', 0, 't', 't');
            INSERT INTO console_page_items (page_slug, key, body, created_at)
                VALUES ('x-posts', 'old', 'kept', '2026-11-01T00:00:00Z');
            """
        )
        await conn.commit()
    pages = PageRepository(db)
    await pages.init_db()
    yield pages
    await sqlite_pool.close_all()
