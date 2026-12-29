"""Board pages (ADR-0048): written over /api/pages, shown in the Console behind a preview."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import aiosqlite
import pytest

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.pages_boards import get_board, put_board
from claude_discord.database.pages_repo import PageError, PageNotFoundError, PageRepository
from claude_discord.database.settings_repo import SettingsRepository
from tests.console_http import console_api, console_http
from tests.panel_clients import AUTH, TOKEN, WRITE, page_repo
from tests.panel_clients import rest_client as rest_client

repo = page_repo

API = "/console/api"
BOARD: dict[str, Any] = {
    "schema": 1,
    "count": 3,
    "sections": [{"id": "a", "widgets": [{"type": "stat", "label": "Sales", "value": 1}]}],
}


@pytest.fixture
async def console(tmp_path, repo, monkeypatch):
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path / "empty-vault"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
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
    api = console_api()
    api.decision_repo = api.wait_repo = api.situation_repo = None
    api.page_repo = repo
    api.components = SimpleNamespace(backend_settings=SimpleNamespace(repo=settings))
    server = ConsoleServer(api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    async with console_http(server) as client:
        client.console_server = server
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
    answer = await (await rest.put("/api/pages/sales/board", json=odd)).json()
    assert answer["status"] == "stored" and "'map'" in answer["warnings"][0]
    stored = await (await rest.get("/api/pages/sales/board")).json()
    assert stored["board"]["sections"][0]["widgets"][0]["unsupported"] is True

    for body in (b"{", b"\xff", b"[" * 100_000, b'{"schema": ' + b"9" * 5000 + b"}"):
        res = await rest.put("/api/pages/sales/board", data=body)
        assert res.status == 400, body[:20]
        assert "error" in await res.json()
    res = await rest.put("/api/pages/sales/board", data=b" " * (5 * 1024 * 1024))
    assert res.status == 400
    assert (await rest.put("/api/pages/none/board", json=BOARD)).status == 404


async def test_without_the_preview_the_console_hides_optional_boards(repo, console) -> None:
    await repo.put_page("posts", {"title": "Posts"})
    await repo.put_page("sales", {"title": "Sales", "kind": "board"})
    await put_board(repo, "sales", BOARD)

    assert await listed(console) == ["posts", "goals-preview"]
    assert (await console.get(f"{API}/pages/sales/board", headers=AUTH)).status == 404

    await preview(console, True)
    assert await listed(console) == ["posts", "sales", "goals-preview"]
    data = await (await console.get(f"{API}/pages/sales/board", headers=AUTH)).json()
    assert data["page"] == {"slug": "sales", "title": "Sales"}
    assert data["board"]["sections"][0]["widgets"][0]["value"] == "1"

    await preview(console, False)
    assert await listed(console) == ["posts", "goals-preview"]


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


async def test_live_actions(console, repo, rest):
    await repo.put_page("plan", {"title": "Plan", "kind": "board"})
    url = f"{API}/pages/plan/actions"
    data = {"id": "send", "token": "v1", "values": {"x": "A"}}

    async def post(**extras):
        return await console.post(url, headers=WRITE, json={**data, **extras})

    assert (await post()).status == 404
    await preview(console, True)
    board = {
        "schema": 1,
        "actions": [
            {
                "id": "send",
                "token": "v1",
                "label": "Save",
                "form": [
                    {
                        "id": "x",
                        "label": "Team",
                        "type": "search",
                        "options": ["A", "B"],
                        "required": True,
                    }
                ],
            }
        ],
        "sections": [
            {
                "id": "live",
                "widgets": [
                    {"type": "threads", "ids": ["12"]},
                    {"type": "decisions", "ids": ["12"]},
                    {"type": "ask"},
                    {"type": "form", "action": "send"},
                ],
            }
        ],
    }
    await put_board(repo, "plan", board)
    assert (await console.post(url, headers=AUTH, json=data)).status == 403
    assert (await post(actor="fake")).status == 400
    assert (await post(values={"x": "C"})).status == 400
    assert (await post(token="v0")).status == 409
    await put_board(repo, "plan", {**board, "count": 4})
    key = (await (await post()).json())["key"]
    path = "/api/pages/plan/actions"
    queued = (await (await rest.get(path + "?state=open")).json())["actions"]
    assert len(queued) == 1 and queued[0]["values"] == data["values"]
    result = path + "/" + key
    assert (
        await rest.patch(result, json={"effects": [{"type": "start", "prompt": "x"}]})
    ).status == 400
    effects = [{"type": "toast", "text": "Saved"}, {"type": "reload"}]
    assert (await rest.patch(result, json={"effects": effects})).status == 200
    assert (await rest.patch(result, json={"effects": effects})).status == 409
    assert (await (await console.get(url + "/" + key, headers=AUTH)).json())["effects"] == effects
    await preview(console, False)
    assert (await console.get(url + "/" + key, headers=AUTH)).status == 404
    for bad in ({"slots": {}}, {"brief": "x"}, {"actions": [{"id": "x", "type": "shell"}]}):
        with pytest.raises(PageError):
            await put_board(repo, "plan", {**board, **bad})


async def test_only_trusted_slots_can_place_and_add_a_brief(console, repo) -> None:
    from claude_discord.console.board_slots import BoardSlots, Placement

    server = console.console_server
    await repo.put_page("plan", {"kind": "board", "title": "Plan"})
    seen = []

    async def place(item: str, node: str, token: str, actor: str) -> bool:
        seen.append((item, node, token, actor))
        return True

    server.board_slots["plan"] = BoardSlots(
        {"a": "Design", "b": "Build"},
        {"t12": Placement("a", "assigned", "r1", "private context")},
        place,
    )
    url = f"{API}/pages/plan/place"
    body = {"item": "t12", "node": "b", "token": "r1"}
    assert not await server._workspace_brief("t12")
    assert (await console.post(url, headers=WRITE, json=body)).status == 404
    await preview(console, True)
    assert await server._workspace_brief("t12") == "private context"
    pages = await server._page_list()
    assert "private context" not in str(pages)
    assert pages[0]["placements"]["t12"]["node"] == "a"
    assert (await console.post(url, headers=WRITE, json={**body, "token": "old"})).status == 409
    assert not seen
    assert (await console.post(url, headers=WRITE, json=body)).status == 200
    assert seen[0][:3] == ("t12", "b", "r1")
    await repo.delete_page("plan")
    assert not await server._workspace_brief("t12")


async def test_builtins_are_validated_intents_and_effects_cannot_execute_them(
    console, repo, rest
) -> None:
    from claude_discord.database import board_actions

    await preview(console, True)
    await repo.put_page("plan", {"kind": "board", "title": "Plan"})
    action = {
        "id": "run",
        "label": "Run",
        "kind": "start",
        "token": "r1",
        "prompt": "Inspect draft",
    }
    board = {**BOARD, "actions": [action]}
    await put_board(repo, "plan", board)
    url = f"{API}/pages/plan/actions"
    post = {"id": "run", "token": "r1"}
    assert (await console.post(url, headers=WRITE, json={**post, "prompt": "other"})).status == 400
    assert (await (await console.post(url, headers=WRITE, json=post)).json()) == {
        "operation": action
    }
    assert await board_actions.pending(repo, "plan") == []
    await put_board(repo, "plan", {**board, "actions": [{**action, "token": "r2"}]})
    assert (await console.post(url, headers=WRITE, json=post)).status == 409
    for effect in [
        {"type": "open", "kind": "note", "target": "../file.md"},
        {"type": "open", "kind": "url", "target": "javascript:x"},
        {"type": "confirm", "text": "?", "action": "missing"},
        {"type": "panel", "widgets": [{"type": "ask", "prompt": "inject"}]},
    ]:
        with pytest.raises(board_actions.BoardError):
            board_actions.effects_for({"effects": [effect]}, {"run": action})
    effects = board_actions.effects_for(
        {
            "effects": [
                {"type": "confirm", "text": "?", "action": "run"},
                {"type": "toast", "text": "ok", "undo": "run"},
                {"type": "open", "kind": "thread", "target": "12"},
            ]
        },
        {"run": action},
    )
    assert effects[0]["action"] == effects[1]["undo"] == action


@pytest.mark.parametrize(
    ("kind", "good", "bad"),
    [
        ("number", "-3.2", "nan"),
        ("time", "13:00", "24:59"),
        ("datetime", "2027-02-01T12:20", "2027-02-01"),
        ("date", "2027-02-28", "2027-02-29"),
        ("choice", "A", "Z"),
        ("files", ["stored"], ["outside"]),
        ("multiline", "a\nb", {}),
        ("text", "A", 42),
    ],
)
def test_fields(kind, good, bad) -> None:
    from claude_discord.database.board_actions import BoardError, values_for
    from claude_discord.database.board_schema import declaration

    field = {"id": "x", "type": kind, "label": "Value", "required": True}
    if kind == "choice":
        field["options"] = ["A", "B"]
    a = declaration({"id": "edit", "label": "Edit", "token": "v1", "form": [field]})
    assert values_for(a, {"x": good}, lambda urls: urls == ["stored"]) == {"x": good}
    for raw in ({}, {"x": bad}, {"extra": good}):
        with pytest.raises(BoardError):
            values_for(a, raw, lambda urls: urls == ["stored"])


async def test_kanban_preview_is_independent_and_off_by_default(console) -> None:
    url = f"{API}/preview/kanban"
    assert (await console.get(url)).status == 401
    assert not (await (await console.get(url, headers=AUTH)).json())["enabled"]
    for enabled in (True, False):
        result = await console.post(url, headers=WRITE, json={"enabled": enabled})
        assert result.status == 200
        assert (await (await console.get(url, headers=AUTH)).json())["enabled"] is enabled
        boards = await console.get(f"{API}/preview/boards", headers=AUTH)
        assert not (await boards.json())["enabled"]


@pytest.mark.parametrize("feature", ["compact-phone", "fluent"])
async def test_appearance_preview_is_independent_and_off_by_default(console, feature) -> None:
    url = f"{API}/preview/{feature}"
    assert (await console.get(url)).status == 401
    assert not (await (await console.get(url, headers=AUTH)).json())["enabled"]
    for enabled in (True, False):
        result = await console.post(url, headers=WRITE, json={"enabled": enabled})
        assert result.status == 200
        assert (await (await console.get(url, headers=AUTH)).json())["enabled"] is enabled
        kanban = await console.get(f"{API}/preview/kanban", headers=AUTH)
        assert not (await kanban.json())["enabled"]
