"""The pooled ``connect()``: reuse without changing what a borrower observes."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import aiosqlite
import pytest

from claude_code_core import sqlite_pool
from claude_code_core.sqlite_pool import connect
from claude_discord.database.situation_repo import ThreadSituationRepository


async def _make(path: Path) -> str:
    async with aiosqlite.connect(path) as db:
        await db.execute("CREATE TABLE t (v TEXT)")
        await db.commit()
    return str(path)


async def test_sequential_blocks_reuse_one_connection(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    before = sqlite_pool.stats()
    first = second = None
    for _ in range(20):
        async with connect(db_path) as db:
            await db.execute_fetchall("SELECT 1")
            first = first or db
            second = db
    after = sqlite_pool.stats()
    assert first is second
    assert after["opened"] - before["opened"] == 1
    assert after["reused"] - before["reused"] == 19


async def test_concurrent_blocks_get_their_own_connection(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    seen: list[aiosqlite.Connection] = []
    gate = asyncio.Event()

    async def hold() -> None:
        async with connect(db_path) as db:
            seen.append(db)
            await gate.wait()

    tasks = [asyncio.create_task(hold()) for _ in range(3)]
    while len(seen) < 3:
        await asyncio.sleep(0.01)
    gate.set()
    await asyncio.gather(*tasks)
    assert len({id(c) for c in seen}) == 3


async def test_uncommitted_work_is_rolled_back_like_close(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    async with connect(db_path) as db:
        await db.execute("INSERT INTO t VALUES ('lost')")  # no commit
    async with connect(db_path) as db:
        assert not db.in_transaction
        assert list(await db.execute_fetchall("SELECT v FROM t")) == []
    async with connect(db_path) as db:
        await db.execute("INSERT INTO t VALUES ('kept')")
        await db.commit()
    async with aiosqlite.connect(db_path) as other:
        assert [r[0] for r in await other.execute_fetchall("SELECT v FROM t")] == ["kept"]


async def test_exception_in_block_rolls_back_and_propagates(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    with pytest.raises(RuntimeError):
        async with connect(db_path) as db:
            await db.execute("INSERT INTO t VALUES ('x')")
            raise RuntimeError("boom")
    async with connect(db_path) as db:
        assert list(await db.execute_fetchall("SELECT v FROM t")) == []


async def test_row_factory_is_reset_for_the_next_borrower(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    async with connect(db_path) as db:
        db.row_factory = aiosqlite.Row
    async with connect(db_path) as db:
        assert db.row_factory is None
        rows = list(await db.execute_fetchall("SELECT 1"))
        assert rows == [(1,)]


async def test_replaced_file_is_not_served_from_a_stale_handle(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    async with connect(db_path) as db:
        await db.execute("INSERT INTO t VALUES ('old')")
        await db.commit()
    os.remove(db_path)
    async with aiosqlite.connect(db_path) as db:
        await db.execute("CREATE TABLE t (v TEXT)")
        await db.execute("INSERT INTO t VALUES ('new')")
        await db.commit()
    async with connect(db_path) as db:
        assert [r[0] for r in await db.execute_fetchall("SELECT v FROM t")] == ["new"]


async def test_connection_closed_by_the_block_is_dropped(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    async with connect(db_path) as db:
        await db.close()
    assert sqlite_pool.stats()["idle"] == 0
    async with connect(db_path) as db:
        assert list(await db.execute_fetchall("SELECT 1")) == [(1,)]


async def test_memory_database_is_never_pooled() -> None:
    async with connect(":memory:") as db:
        await db.execute("CREATE TABLE m (v)")
    async with connect(":memory:") as db:
        rows = await db.execute_fetchall("SELECT name FROM sqlite_master WHERE name = 'm'")
        assert list(rows) == []
    assert sqlite_pool.stats()["idle"] == 0


async def test_pooling_can_be_turned_off(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CCDB_SQLITE_POOL", "0")
    db_path = await _make(tmp_path / "a.db")
    async with connect(db_path) as db:
        await db.execute_fetchall("SELECT 1")
    assert sqlite_pool.stats()["idle"] == 0


async def test_idle_connections_are_capped(tmp_path: Path) -> None:
    for i in range(sqlite_pool.MAX_IDLE_TOTAL + 5):
        db_path = await _make(tmp_path / f"{i}.db")
        async with connect(db_path) as db:
            await db.execute_fetchall("SELECT 1")
    assert sqlite_pool.stats()["idle"] == sqlite_pool.MAX_IDLE_TOTAL


async def test_kwargs_get_their_own_pool(tmp_path: Path) -> None:
    db_path = await _make(tmp_path / "a.db")
    async with connect(db_path, isolation_level=None) as db:
        auto = db
    async with connect(db_path) as db:
        assert db is not auto
        assert db.isolation_level == ""


async def test_situation_get_many_uses_one_connection(tmp_path: Path) -> None:
    """The goals page reads every listed thread's situation: one lease, not one per thread."""
    from claude_discord.database.models import init_db

    db_path = str(tmp_path / "s.db")
    await init_db(db_path)
    repo = ThreadSituationRepository(db_path)
    for thread_id in range(1, 41):
        await repo.update(thread_id, {"doing": [f"step {thread_id}"]})
    await sqlite_pool.close_all()
    before = sqlite_pool.stats()
    found = await repo.get_many(list(range(1, 61)))
    after = sqlite_pool.stats()
    assert sorted(r.thread_id for r in found) == list(range(1, 41))
    assert (after["opened"] + after["reused"]) - (before["opened"] + before["reused"]) == 1
    assert (await repo.get(7)).doing == ["step 7"]
    assert await repo.get(99) is None


async def test_connection_from_a_closed_loop_is_never_lent_or_awaited(tmp_path: Path) -> None:
    """A test (or a restarted loop) leaves idle connections behind: they must not hang the next."""
    db_path = await _make(tmp_path / "a.db")

    async def borrow_elsewhere() -> None:
        async with connect(db_path) as db:
            await db.execute_fetchall("SELECT 1")

    await asyncio.to_thread(asyncio.run, borrow_elsewhere())  # that loop is closed now
    assert sqlite_pool.stats()["idle"] == 1
    for i in range(sqlite_pool.MAX_IDLE_TOTAL + 2):  # evicts the foreign one too
        other = await _make(tmp_path / f"o{i}.db")
        async with asyncio.timeout(5), connect(other) as db:
            await db.execute_fetchall("SELECT 1")
    async with asyncio.timeout(5), connect(db_path) as db:
        assert list(await db.execute_fetchall("SELECT 1")) == [(1,)]


@pytest.mark.parametrize("pool", ["0", "1"])
async def test_write_and_named_rows_are_scoped_to_one_lease(tmp_path, monkeypatch, pool):
    monkeypatch.setenv("CCDB_SQLITE_POOL", pool)
    path = tmp_path / "scoped.db"
    await sqlite_pool.apply_schema(path, "CREATE TABLE t (v TEXT UNIQUE);")
    async with sqlite_pool.write(path, timeout=0.25) as db:
        assert list(await db.execute_fetchall("PRAGMA busy_timeout")) == [(250,)]
        await db.execute("INSERT INTO t VALUES (?)", ("kept",))
    async with sqlite_pool.connect_rows(path) as db:
        rows = await db.execute_fetchall("SELECT v FROM t")
        assert [row["v"] for row in rows] == ["kept"]
    async with connect(path) as db:
        assert db.row_factory is None
        assert list(await db.execute_fetchall("SELECT v FROM t")) == [("kept",)]


@pytest.mark.parametrize("pool", ["0", "1"])
@pytest.mark.parametrize("failure", [RuntimeError, asyncio.CancelledError])
async def test_write_does_not_commit_a_failed_block(tmp_path, monkeypatch, pool, failure):
    monkeypatch.setenv("CCDB_SQLITE_POOL", pool)
    path = await _make(tmp_path / "rollback.db")
    with pytest.raises(failure):
        async with sqlite_pool.write(path) as db:
            await db.execute("INSERT INTO t VALUES ('lost')")
            raise failure()
    async with connect(path) as db:
        assert not db.in_transaction
        assert list(await db.execute_fetchall("SELECT v FROM t")) == []


@pytest.mark.parametrize("pool", ["0", "1"])
async def test_commit_error_propagates_without_leaking_a_transaction(tmp_path, monkeypatch, pool):
    monkeypatch.setenv("CCDB_SQLITE_POOL", pool)
    path = tmp_path / "commit.db"
    await sqlite_pool.apply_schema(
        path,
        "CREATE TABLE parent (id INTEGER PRIMARY KEY);"
        "CREATE TABLE child (id INTEGER REFERENCES parent DEFERRABLE INITIALLY DEFERRED);",
    )
    with pytest.raises(aiosqlite.IntegrityError):
        async with sqlite_pool.write(path) as db:
            await db.execute("PRAGMA foreign_keys = ON")
            await db.execute("INSERT INTO child VALUES (42)")
            assert db.in_transaction
    async with connect(path) as db:
        assert not db.in_transaction
        assert list(await db.execute_fetchall("SELECT id FROM child")) == []


@pytest.mark.parametrize("pool", ["0", "1"])
async def test_standalone_reads_preserve_row_shape_and_bindings(tmp_path, monkeypatch, pool):
    monkeypatch.setenv("CCDB_SQLITE_POOL", pool)
    path = tmp_path / "reads.db"
    sql = "SELECT ? AS v UNION ALL SELECT NULL UNION ALL SELECT ?"
    values = ["'?", b"data"]
    row = await sqlite_pool.fetch_row(path, sql, values)
    assert isinstance(row, aiosqlite.Row) and row["v"] == values[0]
    assert await sqlite_pool.fetch_tuple(path, sql, values) == (values[0],)
    rows = await sqlite_pool.fetch_rows(path, sql, values)
    assert [r["v"] for r in rows] == [values[0], None, values[1]]
    assert await sqlite_pool.fetch_tuples(path, sql, values) == [
        (values[0],),
        (None,),
        (values[1],),
    ]
    empty = "SELECT 1 WHERE 0"
    assert await sqlite_pool.fetch_row(path, empty) is None
    assert await sqlite_pool.fetch_tuple(path, empty) is None
    assert await sqlite_pool.fetch_rows(path, empty) == []
    assert await sqlite_pool.fetch_tuples(path, empty) == []
    with pytest.raises(aiosqlite.OperationalError):
        await sqlite_pool.fetch_rows(path, "SELECT * FROM missing_table")
    async with connect(path) as db:
        assert db.row_factory is None


@pytest.mark.parametrize("pool", ["0", "1"])
async def test_execute_write_commits_and_reports_affected_rows(tmp_path, monkeypatch, pool):
    monkeypatch.setenv("CCDB_SQLITE_POOL", pool)
    path = tmp_path / "count.db"
    await sqlite_pool.apply_schema(path, "CREATE TABLE t (v TEXT UNIQUE);")
    assert await sqlite_pool.execute_write(path, "INSERT INTO t VALUES (?), (?)", ["a", "b"]) == 2
    with pytest.raises(aiosqlite.IntegrityError):
        await sqlite_pool.execute_write(path, "UPDATE t SET v = ?", ("conflict",))
    assert await sqlite_pool.execute_write(path, "DELETE FROM t WHERE v = ?", ("missing",)) == 0
    async with aiosqlite.connect(path) as reader:
        assert list(await reader.execute_fetchall("SELECT v FROM t ORDER BY v")) == [("a",), ("b",)]
