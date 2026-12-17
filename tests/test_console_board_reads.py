"""The board is rebuilt only on a change, and reads only what it shows (#2006)."""

from __future__ import annotations

import asyncio
import os
import random
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_code_core import sqlite_pool
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.board import ThreadSnapshot, trim_done
from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.db_version import DbVersion
from claude_discord.console.memo import Memo
from claude_discord.console.server import ConsoleServer
from claude_discord.console.triage import TriageRepository
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.lineage_repo import ThreadLineageRepository
from claude_discord.database.models import init_db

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
    api = MagicMock()
    api.default_channel_id = None
    api.lineage_repo = lineage
    api.session_repo = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    server = ConsoleServer(
        api,
        work,
        ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)),
        port=0,
        conversations=talks,
        triage=triage,
    )
    yield server
    await server._db_version.close()
    await sqlite_pool.close_all()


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


def _connect(console: ConsoleServer) -> sqlite3.Connection:
    return sqlite3.connect(console.work_repo.db_path)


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
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE t (x)")
    first = await version.read()
    assert first is not None
    assert await version.read() == first
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO t VALUES (1)")
    second = await version.read()
    assert second not in (None, first)
    other = str(tmp_path / "b.db")
    sqlite3.connect(other).close()
    with sqlite3.connect(other) as db:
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
