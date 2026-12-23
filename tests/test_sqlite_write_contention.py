"""A stalled event loop must not make one short write lock out the others (#2307)."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path

import aiosqlite
import pytest

from claude_code_core import sqlite_pool, transcript_search
from claude_code_core.frontend import ActivitySpec
from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.surface import ConsoleSurface
from claude_discord.database.inflight_repo import InflightTurnRepository
from claude_discord.database.models import init_db

LOCK_TIMEOUT = 0.3
STALL = 1.0


@pytest.fixture
async def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A WAL database whose writers give up after LOCK_TIMEOUT instead of 5 seconds."""
    path = str(tmp_path / "sessions.db")
    await init_db(path)
    conversations = ConversationRepository(path)
    await conversations.init_db()
    await conversations.create(1, "one")
    await sqlite_pool.close_all()
    impatient = partial(aiosqlite.connect, timeout=LOCK_TIMEOUT)
    monkeypatch.setattr(sqlite_pool.aiosqlite, "connect", impatient)
    return path


async def _while_the_loop_stalls(path: str, *writes: Callable[[], Awaitable[object]]) -> None:
    """Send every write to its connection's thread, then block the loop longer than the timeout."""
    async with sqlite_pool.connect(path) as a, sqlite_pool.connect(path) as b:
        for warm in (a, b):  # idle connections, so each write starts at once
            await warm.execute_fetchall("SELECT 1")

    async def stall() -> None:
        time.sleep(STALL)

    await asyncio.gather(*(write() for write in writes), stall())


async def test_two_transcript_writes_survive_a_stalled_loop(db_path: str) -> None:
    repo = ConversationRepository(db_path)

    def add(text: str) -> Callable[[], Awaitable[object]]:
        return lambda: repo.append(1, author="agent", is_bot=True, content=text)

    await _while_the_loop_stalls(db_path, add("first"), add("second"))

    stored = sorted(m.content for m in await repo.history(1, 10))
    assert stored == ["first", "second"]


async def test_single_statement_writes_survive_a_stalled_loop(db_path: str) -> None:
    def rename(name: str) -> Callable[[], Awaitable[object]]:
        sql = "UPDATE console_conversations SET name = ? WHERE thread_key = 1"
        return lambda: sqlite_pool.execute_write(db_path, sql, (name,))

    await _while_the_loop_stalls(db_path, rename("two"), rename("three"))


async def test_turn_registration_survives_a_stalled_loop(db_path: str) -> None:
    repo = InflightTurnRepository(db_path, timeout=LOCK_TIMEOUT)
    async with (
        sqlite_pool.connect(db_path, timeout=LOCK_TIMEOUT) as a,
        sqlite_pool.connect(db_path, timeout=LOCK_TIMEOUT) as b,
    ):
        await a.execute_fetchall("SELECT 1")
        await b.execute_fetchall("SELECT 1")

    def begin(thread_id: int) -> Callable[[], Awaitable[object]]:
        return lambda: repo.begin(thread_id, boot_id="old", session_id=None, prompt="p")

    await _while_the_loop_stalls(db_path, begin(1), begin(2))
    assert {t.thread_id for t in await repo.take_orphans("new")} == {1, 2}


async def test_a_long_foreign_lock_is_bounded_and_leaves_no_duplicate(
    db_path: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Another process may still hold the lock: the turn goes on, and nothing is half-written."""
    repo = ConversationRepository(db_path)
    surface = ConsoleSurface(repo, 1, "x")
    before = await repo.get(1)
    other = sqlite3.connect(db_path, isolation_level=None)
    try:
        other.execute("BEGIN IMMEDIATE")
        blocked = await surface.open_activity(ActivitySpec(title="Running: ls", kind="tool"))
        started = time.monotonic()
        await blocked.complete("ok")
        assert time.monotonic() - started < 5
        assert "could not record a tool call" in caplog.text
        other.execute("ROLLBACK")
    finally:
        other.close()
    assert await repo.history(1, 10) == []
    assert await repo.get(1) == before

    await blocked.complete("ok")  # already complete: never recorded twice
    after = await surface.open_activity(ActivitySpec(title="Running: pwd", kind="tool"))
    await after.complete("ok")
    assert [m.content for m in await repo.history(1, 10)] == ["-# 🔧 Running: pwd"]


async def test_run_transaction_rolls_back_when_the_work_fails(db_path: str) -> None:
    def work(conn: sqlite3.Connection) -> None:
        conn.execute("UPDATE console_conversations SET name = 'lost'")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        await sqlite_pool.run_transaction(db_path, work)

    rows = await sqlite_pool.fetch_tuples(db_path, "SELECT name FROM console_conversations")
    assert rows == [("one",)]
    await sqlite_pool.execute_write(db_path, "UPDATE console_conversations SET name = 'kept'")


async def test_transcripts_are_read_off_the_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / f"{'a' * 8}-0000-0000-0000-{'b' * 12}.jsonl").write_text("{}\n")
    threads: list[int] = []

    def scan(path: str, query: str) -> str:
        threads.append(threading.get_ident())
        return "snippet"

    monkeypatch.setattr(transcript_search, "scan_file_for_query", scan)
    hits = await transcript_search.search_transcripts(str(tmp_path), "x", use_grep=False)

    assert [h.snippet for h in hits] == ["snippet"]
    assert threads and threading.get_ident() not in threads
