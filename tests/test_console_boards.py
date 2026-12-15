"""Board pages (ADR-0048): written over /api/pages, shown in the Console behind a preview."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import aiosqlite
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from claude_code_core import sqlite_pool
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.pages_boards import get_board, put_board
from claude_discord.database.pages_repo import PageError, PageNotFoundError, PageRepository
from claude_discord.database.settings_repo import SettingsRepository
from claude_discord.ext import pages_api

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
API = "/console/api"
BOARD: dict[str, Any] = {
    "schema": 1,
    "count": 3,
    "sections": [{"id": "a", "widgets": [{"type": "stat", "label": "Sales", "value": 1}]}],
}


@pytest.fixture(autouse=True)
async def _close_pooled_connections():
    yield
    await sqlite_pool.close_all()


@pytest.fixture
async def repo(tmp_path) -> PageRepository:
    pages = PageRepository(str(tmp_path / "sessions.db"))
    await pages.init_db()
    return pages


@pytest.fixture
async def console(tmp_path, repo):
    path = str(tmp_path / "sessions.db")
    work = WorkItemRepository(path)
    await work.init_db()
    settings = SettingsRepository(path)
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS settings"
            " (key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)"
        )
        await db.commit()
    api = MagicMock()
    api.default_channel_id = None
    api.lineage_repo = None
    api.session_repo = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    api.page_repo = repo
    api.components = SimpleNamespace(backend_settings=SimpleNamespace(repo=settings))
    server = ConsoleServer(api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    async with TestClient(TestServer(server.app)) as client:
        yield client


@pytest.fixture
async def rest(repo):
    app = web.Application(client_max_size=64 * 1024 * 1024)
    app.router.add_put("/b/{slug}", lambda r: pages_api.handle_put_board(r, repo))
    app.router.add_get("/b/{slug}", lambda r: pages_api.handle_get_board(r, repo))
    async with TestClient(TestServer(app)) as client:
        yield client


async def preview(console, on: bool) -> None:
    res = await console.post(f"{API}/preview/boards", headers=WRITE, json={"enabled": on})
    assert res.status == 200


async def listed(console) -> list[str]:
    data = await (await console.get(f"{API}/board", headers=AUTH)).json()
    return [p["slug"] for p in data["pages"]]


async def test_a_page_stays_a_list_unless_it_says_board(repo) -> None:
    assert (await repo.put_page("posts", {"title": "Posts"})).kind == "list"
    assert (await repo.put_page("sales", {"title": "Sales", "kind": "board"})).kind == "board"
    # A generator that does not know kinds leaves the page what it is.
    assert (await repo.put_page("sales", {"title": "Sales 2"})).kind == "board"
    with pytest.raises(PageError, match="delete it first"):
        await repo.put_page("posts", {"title": "Posts", "kind": "board"})
    with pytest.raises(PageError, match="kind must be one of"):
        await repo.put_page("x", {"title": "X", "kind": "html"})


async def test_a_board_needs_a_board_page_and_items_need_a_list(repo) -> None:
    await repo.put_page("posts", {"title": "Posts"})
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    with pytest.raises(PageError, match="is a list"):
        await put_board(repo, "posts", BOARD)
    with pytest.raises(PageNotFoundError):
        await put_board(repo, "nothing", BOARD)
    with pytest.raises(PageError, match="is a board"):
        await repo.add_item("sales", {"key": "a", "title": "A"})
    assert await repo.list_items("sales") == []


async def test_writing_again_replaces_the_board_and_moves_its_version(repo) -> None:
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    assert (await get_board(repo, "sales")).body is None
    first, _ = await put_board(repo, "sales", BOARD)
    second, _ = await put_board(repo, "sales", {"schema": 1, "sections": []})

    assert (first.open_count, second.open_count) == (3, 0)
    assert first.board_version and first.board_version != second.board_version
    assert (await get_board(repo, "sales")).body == {"schema": 1, "state": "ready", "sections": []}


async def test_deleting_the_page_deletes_its_board(repo) -> None:
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    await put_board(repo, "sales", BOARD)
    await repo.delete_page("sales")
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    assert (await get_board(repo, "sales")).body is None


async def test_pages_made_before_kinds_are_lists(tmp_path) -> None:
    path = str(tmp_path / "old.db")
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "CREATE TABLE console_pages (slug TEXT PRIMARY KEY, title TEXT NOT NULL,"
            " open_label TEXT NOT NULL DEFAULT '', done_label TEXT NOT NULL DEFAULT '',"
            " skip_label TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL DEFAULT 0,"
            " created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        await db.execute(
            "INSERT INTO console_pages (slug, title, created_at, updated_at)"
            " VALUES ('old', 'Old', '2026-01-01', '2026-01-01')"
        )
        await db.commit()
    pages = PageRepository(path)
    await pages.init_db()
    page = await pages.get_page("old")
    assert page is not None and (page.kind, page.board_version) == ("list", "")


async def test_the_api_answers_warnings_and_clear_errors(repo, rest) -> None:
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    odd = {"schema": 1, "sections": [{"id": "a", "widgets": [{"type": "map"}]}]}
    answer = await (await rest.put("/b/sales", json=odd)).json()
    assert answer["status"] == "stored" and "'map'" in answer["warnings"][0]
    stored = await (await rest.get("/b/sales")).json()
    assert stored["board"]["sections"][0]["widgets"][0]["unsupported"] is True

    for body in (b"{", b"\xff", b"[" * 100_000, b'{"schema": ' + b"9" * 5000 + b"}"):
        res = await rest.put("/b/sales", data=body)
        assert res.status == 400, body[:20]
        assert "error" in await res.json()
    res = await rest.put("/b/sales", data=b" " * (5 * 1024 * 1024))
    assert res.status == 400
    assert (await rest.put("/b/none", json=BOARD)).status == 404


async def test_without_the_preview_the_console_shows_no_board(repo, console) -> None:
    await repo.put_page("posts", {"title": "Posts"})
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    await put_board(repo, "sales", BOARD)

    assert await listed(console) == ["posts"]
    assert (await console.get(f"{API}/pages/sales/board", headers=AUTH)).status == 404

    await preview(console, True)
    assert await listed(console) == ["posts", "sales"]
    data = await (await console.get(f"{API}/pages/sales/board", headers=AUTH)).json()
    assert data["page"] == {"slug": "sales", "title": "Sales"}
    assert data["board"]["sections"][0]["widgets"][0]["value"] == "1"

    await preview(console, False)
    assert await listed(console) == ["posts"]


async def test_an_unchanged_board_answers_without_a_body(repo, console) -> None:
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    await put_board(repo, "sales", BOARD)
    await preview(console, True)
    url = f"{API}/pages/sales/board"
    sig = (await (await console.get(url, headers=AUTH)).json())["sig"]
    again = await (await console.get(f"{url}?since={sig}", headers=AUTH)).json()
    assert again["unchanged"] is True and "board" not in again


async def test_the_board_and_the_switch_need_a_sign_in(console) -> None:
    assert (await console.get(f"{API}/pages/sales/board")).status == 401
    assert (await console.get(f"{API}/preview/boards")).status == 401
    res = await console.post(f"{API}/preview/boards", headers=AUTH, json={"enabled": True})
    assert res.status == 403
    for body in ({}, {"enabled": "on"}, []):
        res = await console.post(f"{API}/preview/boards", headers=WRITE, json=body)
        assert res.status == 400


async def test_a_list_page_has_no_board_in_the_console(repo, console) -> None:
    await repo.put_page("posts", {"title": "Posts"})
    await preview(console, True)
    assert (await console.get(f"{API}/pages/posts/board", headers=AUTH)).status == 400
    assert (await console.get(f"{API}/pages/nothing/board", headers=AUTH)).status == 404
