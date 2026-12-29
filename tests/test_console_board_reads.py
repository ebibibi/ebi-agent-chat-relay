"""The board is rebuilt only on a change, and reads only what it shows (#2006)."""

from __future__ import annotations

import asyncio
import os
import random
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.board import BuiltItems, ThreadSnapshot, build_board, trim_done
from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.db_version import DbVersion
from claude_discord.console.memo import Memo
from claude_discord.console.recent_rows import RecentRowCaches
from claude_discord.console.server import ConsoleServer, KeptBoard
from claude_discord.console.triage import TriageRepository
from claude_discord.console.work_repo import WorkItem, WorkItemRepository
from claude_discord.database.lineage_repo import ThreadLineageRepository
from claude_discord.database.models import init_db
from tests.console_http import console_api
from tests.sqlite_helpers import transaction

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
NOW = datetime.now(UTC)


def _ago(days: float) -> str:
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
async def console(tmp_path, monkeypatch):
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path / "empty-vault"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    path = str(tmp_path / "sessions.db")
    work, talks, triage = (
        WorkItemRepository(path),
        ConversationRepository(path),
        TriageRepository(path),
    )
    lineage = ThreadLineageRepository(path)
    await init_db(path)
    for repo in (work, talks, triage):
        await repo.init_db()
    api = console_api()
    api.lineage_repo = lineage
    server = ConsoleServer(
        api,
        work,
        ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)),
        port=0,
        conversations=talks,
        triage=triage,
    )
    yield server
    await server.stop()


def _talk(db: sqlite3.Connection, key: int, *, active: float, created: float = 100) -> None:
    db.execute(
        "INSERT INTO console_conversations (thread_key, name, created_at, last_activity_at)"
        " VALUES (?, ?, ?, ?)",
        (key, f"thread {key}", _ago(max(created, active)), _ago(active)),
    )


def _item(
    db: sqlite3.Connection,
    item_id: str,
    *,
    state: str = "done",
    updated: float = 30,
    parent: str | None = None,
    place: str | None = None,
) -> None:
    thread = int(item_id[1:]) if item_id.startswith("t") else None
    db.execute(
        "INSERT INTO work_items (id, thread_id, title, parent_id, state, created_at, updated_at,"
        " place) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (item_id, thread, item_id, parent, state, _ago(max(100, updated)), _ago(updated), place),
    )


def _connect(console: ConsoleServer):
    return transaction(console.work_repo.db_path)


async def _recent_ids(console: ConsoleServer) -> set[str]:
    return {i["id"] for i in await console._recent_items()}


async def test_an_old_finished_item_is_not_read(console) -> None:
    with _connect(console) as db:
        _talk(db, 1, active=40)
        _item(db, "t1", updated=30)
        _item(db, "c1", updated=30)
        _talk(db, 2, active=40)  # never marked: idle, so still shown
    assert await _recent_ids(console) == {"t2"}
    assert {i["id"] for i in await console._board_items()} == {"t1", "t2", "c1"}


async def test_a_finished_thread_that_moved_on_is_read(console) -> None:
    with _connect(console) as db:
        _talk(db, 1, active=20)  # a message after the verdict: open again
        _item(db, "t1", updated=30)
        _talk(db, 2, active=40)  # running now
        _item(db, "t2", updated=30)
    console.api._running_thread_ids.return_value = {2}
    assert await _recent_ids(console) == {"t1", "t2"}


async def test_finished_parents_of_a_shown_item_are_read(console) -> None:
    with _connect(console) as db:
        for key in (1, 2, 3):
            _talk(db, key, active=40)
        _item(db, "t1", updated=30)
        _item(db, "c9", updated=30, parent="t1")
        _item(db, "t2", updated=30, parent="c9")
    await console.api.lineage_repo.record(3, 2, "f")
    assert await _recent_ids(console) == {"t1", "c9", "t2", "t3"}


@pytest.mark.parametrize("parent", ["t²", "t" + "9" * 60, "t", "t-1", "t１", "nonsense", "c²"])
async def test_a_malformed_parent_does_not_break_the_board(console, parent: str) -> None:
    with _connect(console) as db:
        _talk(db, 1, active=1)
        _item(db, "t1", state="open", updated=1, parent=parent)
    assert [(i["id"], i["parent_id"]) for i in await console._recent_items()] == [("t1", None)]


async def test_a_thread_listed_by_the_chat_platform_keeps_its_verdict(console) -> None:
    with _connect(console) as db:
        _talk(db, 1, active=40)
        _item(db, "t1", updated=30)
    console._thread_snapshots = AsyncMock(
        return_value=[ThreadSnapshot(1, "thread 1", last_activity_at=_ago(40))]
    )
    assert [i["bucket"] for i in await console._recent_items()] == ["done"]


@pytest.mark.parametrize("seed", range(12))
async def test_the_recent_board_is_the_trimmed_whole_board(console, seed: int) -> None:
    rnd = random.Random(seed)
    days = (0.5, 3, 6.9, 7.1, 20, 60)
    with _connect(console) as db:
        for key in range(1, 81):
            _talk(db, key, active=rnd.choice(days), created=rnd.choice((8, 100)))
            if rnd.random() < 0.8:
                parent = rnd.choice([None, f"t{rnd.randrange(key, 90)}", "c1"])
                state = rnd.choice(["done", "done", "done", "open", "someday"])
                place = rnd.choice([None, "home"])
                _item(
                    db,
                    f"t{key}",
                    state=state,
                    updated=rnd.choice(days),
                    parent=None if parent == f"t{key}" else parent,
                    place=place,
                )
        for n in range(1, 20):
            _item(db, f"c{n}", state=rnd.choice(["done", "open"]), updated=rnd.choice(days))
    for _ in range(20):
        child = rnd.randrange(1, 40)
        await console.api.lineage_repo.record(child, rnd.randrange(child + 1, 81), "f")
    console.api._running_thread_ids.return_value = {rnd.randrange(1, 81) for _ in range(3)}

    now = datetime.now(UTC)
    whole = await console._board_items()
    recent = await console._recent_items()
    assert len(recent) < len(whole)
    assert trim_done(recent, now=now) == trim_done(whole, now=now)
    assert await console._place_list(recent) == await console._place_list(whole)


async def _board(console: ConsoleServer) -> dict:
    payload, _ = await console._board_payload(all_done=False, lang="en")
    return payload


def _forget(console: ConsoleServer) -> None:
    """Drop everything kept from earlier boards, as in a Console that just started."""
    console._memo = Memo()
    console._kept = {"items": KeptBoard(), "recent": KeptBoard()}
    console._recent_rows = RecentRowCaches()
    for repo in (console.work_repo, console.conversations, console.triage):
        repo._rows._held = {}


def _random_write(db: sqlite3.Connection, rnd: random.Random) -> None:
    key, days = rnd.randrange(1, 41), rnd.choice((0.1, 3, 6.9, 7.1, 20, 60))
    due = rnd.choice([None, _ago(1), _ago(-1), _ago(-5)])
    write = rnd.randrange(8)
    if write == 0:
        mark = rnd.choice(["", "\u2753 ", "\U0001f3c1 "])
        db.execute(
            "UPDATE console_conversations SET name = ? WHERE thread_key = ?",
            (f"{mark}name {rnd.random()}", key),
        )
    elif write == 1:
        db.execute(
            "UPDATE console_conversations SET last_activity_at = ? WHERE thread_key = ?",
            (_ago(days), key),
        )
    elif write == 2:
        db.execute("DELETE FROM work_items WHERE id = ?", (f"t{key}",))
        _item(
            db,
            f"t{key}",
            state=rnd.choice(["done", "open", "someday"]),
            updated=days,
            parent=rnd.choice([None, f"t{rnd.randrange(1, 41)}", "c1"]),
            place=rnd.choice([None, "home"]),
        )
    elif write == 3:
        db.execute(
            "UPDATE work_items SET due_at = ?, snoozed_until = ?, tags = ? WHERE id = ?",
            (due, rnd.choice([None, _ago(-2)]), rnd.choice([None, '["a","b"]']), f"t{key}"),
        )
    elif write == 4:
        db.execute(
            "INSERT OR REPLACE INTO ai_triage (item_id, priority, due_at, next_step, needs_human,"
            " ready, ready_at, updated_at) VALUES (?, ?, ?, 'x', 1, ?, ?, ?)",
            (f"t{key}", rnd.randrange(4), due, rnd.randrange(2), due, _ago(0)),
        )
    elif write == 5:
        db.execute("DELETE FROM ai_triage WHERE item_id = ?", (f"t{key}",))
    elif write == 6:
        db.execute("DELETE FROM work_items WHERE id = ?", (f"t{key}",))
    else:
        db.execute("DELETE FROM console_conversations WHERE thread_key = ?", (key,))
        _talk(db, key, active=days)


@pytest.mark.parametrize("seed", range(6))
async def test_a_board_that_reuses_the_last_one_equals_a_new_one(console, seed: int) -> None:
    rnd = random.Random(seed)
    with _connect(console) as db:
        for key in range(1, 41):
            _talk(db, key, active=rnd.choice((1, 20)))
        _item(db, "c1", updated=30)
    console._page_list = AsyncMock(return_value=[])  # its version is a clock
    kept = (console._memo, console._kept, console._recent_rows)
    for _ in range(25):
        with _connect(console) as db:
            for _ in range(rnd.randrange(1, 4)):
                _random_write(db, rnd)
        console.api._running_thread_ids.return_value = {rnd.randrange(1, 41)}
        console._memo, console._kept, console._recent_rows = kept
        reused = [await console._board_payload(all_done=a, lang="en") for a in (False, True)]
        _forget(console)
        fresh = [await console._board_payload(all_done=a, lang="en") for a in (False, True)]
        for (one, one_sig), (two, two_sig) in zip(reused, fresh, strict=True):
            assert one["items"] == two["items"]
            assert {k: v for k, v in one.items() if k != "items"} == {
                k: v for k, v in two.items() if k != "items"
            }
            assert one_sig == two_sig


def test_time_alone_changes_a_reused_item() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    item = WorkItem(
        **{f: None for f in ("thread_id", "title", "note", "parent_id", "project")},
        id="c1",
        priority=2,
        due_at="2026-01-01T01:00:00Z",
        snoozed_until="2026-01-01T02:00:00Z",
        state="open",
        created_at="2025-12-01T00:00:00Z",
        updated_at="2025-12-01T00:00:00Z",
    )
    built = BuiltItems()

    def at(hours: float) -> tuple[bool, str]:
        [row] = build_board(
            threads=[],
            overlays=[item],
            lineage={},
            running=set(),
            now=now + timedelta(hours=hours),
            built=built,
        )
        return row["overdue"], row["bucket"]

    assert [at(0), at(0.5), at(1.5), at(2.5)] == [
        (False, "snoozed"),
        (False, "snoozed"),
        (True, "snoozed"),
        (True, "todo"),
    ]


async def test_a_client_that_holds_the_placements_is_not_sent_them_again(console) -> None:
    page = {
        "slug": "goals",
        "kind": "board",
        "pull": True,
        "board_version": "1",
        "targets": {"n": "Node"},
        "placements": {"t1": {"node": "n"}},
    }

    async def pages(language: str = "en") -> list[dict]:
        return [dict(page), {"slug": "own", "kind": "doc"}]

    console._page_list = pages
    async with TestClient(TestServer(console.app)) as client:

        async def poll(**query: str) -> dict:
            async with client.get("/console/api/board", params=query, headers=AUTH) as res:
                assert res.status == 200
                return await res.json()

        first = await poll()
        assert first["pages"][0] == page
        # A client that does not know the parameter gets them every time, as before.
        assert (await poll(since=first["sig"]))["pages"][0] == page
        light = await poll(since=first["sig"], pages=first["pages_sig"])
        assert light["unchanged"] is True
        assert light["pages"] == [
            {"slug": "goals", "kind": "board", "pull": True, "board_version": "1", "kept": True},
            {"slug": "own", "kind": "doc"},
        ]
        page["placements"] = {"t2": {"node": "n"}}
        moved = await poll(since=first["sig"], pages=first["pages_sig"])
        assert moved["pages"][0] == page


async def test_a_slow_page_does_not_hold_up_the_board(console, monkeypatch) -> None:
    monkeypatch.setattr("claude_discord.console.server.MENU_PATIENCE_SECONDS", 0.01)
    release, runs = asyncio.Event(), []

    async def slots(slug: str, language: str = "en") -> None:
        runs.append(slug)
        await release.wait()

    monkeypatch.setattr(console.providers, "slots", slots)
    first, second = (await _board(console))["pages"], (await _board(console))["pages"]
    assert [p["slug"] for p in first] == [p["slug"] for p in second] == ["goals-preview"]
    assert len(runs) == 1, "a poll joins the menu that is still being computed"
    # After a change by the person the next board starts a menu that has it.
    console._menu_runs.clear()
    await _board(console)
    assert len(runs) == 2
    release.set()


async def test_a_poll_gets_the_last_placements_without_waiting(console, monkeypatch) -> None:
    monkeypatch.setattr("claude_discord.console.server.MENU_PATIENCE_SECONDS", 5)
    release, count = asyncio.Event(), 0
    release.set()

    async def menu(pages, language="en", *, slots=True) -> list[dict]:
        nonlocal count
        count += 1
        mine = count
        await release.wait()
        return [{"slug": "goals", "pull": True, "run": mine}]

    monkeypatch.setattr(console.providers, "menu", menu)

    async def run() -> int:
        return (await asyncio.wait_for(console._page_list(), 1))[0]["run"]

    assert await run() == 1, "nothing is known yet, so the first board waits"
    release.clear()
    assert await run() == 1
    assert await run() == 1
    await asyncio.sleep(0)
    assert count == 2, "polls share the run they started"
    release.set()
    await asyncio.sleep(0.01)
    assert await run() == 2, "the next poll has what the background run found"
    # Somebody changed something: the board that follows has it.
    console._menu_runs.clear()
    assert await run() == count


async def test_a_run_begun_before_a_change_does_not_replace_the_placements(console) -> None:
    old = asyncio.create_task(asyncio.sleep(0, [{"slug": "old"}]))
    await old
    console._menus["en"] = [{"slug": "new"}]
    console._keep_menu("en", old)
    assert console._menus["en"] == [{"slug": "new"}]


async def test_an_unchanged_board_is_not_rebuilt(console) -> None:
    with _connect(console) as db:
        _talk(db, 1, active=1)
    builds = 0
    real = console._build_items

    async def counted(*args):
        nonlocal builds
        builds += 1
        return await real(*args)

    console._build_items = counted
    async with TestClient(TestServer(console.app)) as client:

        async def poll(since: str = "") -> dict:
            query = f"?since={since}" if since else ""
            async with client.get(f"/console/api/board{query}", headers=AUTH) as res:
                assert res.status == 200
                return await res.json()

        first = await poll()
        again = await poll(first["sig"])
        assert again["unchanged"] is True
        assert "items" not in again
        assert builds == 1

        # Another connection writes, as another process would.
        with _connect(console) as db:
            _talk(db, 2, active=1)
        changed = await poll(first["sig"])
        assert {i["id"] for i in changed["items"]} == {"t1", "t2"}
        assert builds == 2

        console.api._running_thread_ids.return_value = {1}
        running = await poll(changed["sig"])
        assert {i["id"]: i["status"] for i in running["items"]}["t1"] == "running"


async def test_the_clock_of_a_pull_page_does_not_resend_the_board(console) -> None:
    clock = iter(range(100))

    async def pages(language: str = "en") -> list[dict]:
        return [{"slug": "goals", "pull": True, "board_version": str(next(clock))}]

    console._page_list = pages
    async with TestClient(TestServer(console.app)) as client:
        async with client.get("/console/api/board", headers=AUTH) as res:
            first = await res.json()
        async with client.get(f"/console/api/board?since={first['sig']}", headers=AUTH) as res:
            again = await res.json()
    assert again["unchanged"] is True
    # The page still learns that it should read itself again.
    assert again["pages"][0]["board_version"] != first["pages"][0]["board_version"]


async def test_a_workspace_edit_rebuilds_the_board(tmp_path, monkeypatch, console) -> None:
    project = tmp_path / "vault" / "02_Contexts" / "work" / "site"
    project.mkdir(parents=True)
    (project / "status.md").write_text("# Site\n\n## Next actions\n- [ ] first\n", "utf-8")
    console.workspace.root = tmp_path / "vault"
    built = []
    real = console._board_core

    async def counted(**kwargs):
        built.append(kwargs["workspace"])
        return await real(**kwargs)

    console._board_core = counted
    await console._board_payload(all_done=False, lang="en")
    await console._board_payload(all_done=False, lang="en")
    assert len(built) == 1
    (project / "status.md").write_text("# Site\n\n## Next actions\n- [ ] second one\n", "utf-8")
    await console._board_payload(all_done=False, lang="en")
    assert len(built) == 2


async def test_version_moves_on_a_commit_and_on_a_replaced_file(tmp_path: Path) -> None:
    path = str(tmp_path / "a.db")
    version = DbVersion(path)
    assert await version.read() is None  # no database yet, and none is created
    assert not os.path.exists(path)
    with transaction(path) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE t (x)")
    first = await version.read()
    assert first is not None
    assert await version.read() == first
    with transaction(path) as db:
        db.execute("INSERT INTO t VALUES (1)")
    second = await version.read()
    assert second not in (None, first)
    other = str(tmp_path / "b.db")
    with transaction(other) as db:
        db.execute("CREATE TABLE t (x)")
    os.replace(other, path)
    assert await version.read() not in (None, first, second)
    await version.close()


async def test_memo_reuses_only_equal_fresh_known_inputs() -> None:
    compute = AsyncMock(side_effect=range(10))
    memo = Memo(max_age=0.05)
    assert [await memo.get("k", 1, compute), await memo.get("k", 1, compute)] == [0, 0]
    assert await memo.get("k", 2, compute) == 1
    await asyncio.sleep(0.06)
    assert await memo.get("k", 2, compute) == 2
    assert await memo.get("k", None, compute) == 3
    assert await memo.get("k", 2, compute) == 4
