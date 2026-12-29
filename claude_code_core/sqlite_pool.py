"""Reusable aiosqlite connections: ``async with connect(path)`` without a new thread each time.

``aiosqlite.connect()`` starts a worker thread and opens the file on every call. The
repositories open a connection per query, so a Console board refresh (a dozen
repositories) or a goals read (one lookup per thread) used to pay that cost many
times a second. :func:`connect` is a drop-in replacement for the
``async with aiosqlite.connect(path) as db:`` form that lends an idle connection
for the block and takes it back afterwards.

What a borrower sees is what a fresh connection would give it:

- each block gets a connection no other coroutine is using (a lease, not a shared
  handle), so transactions of concurrent callers never interleave;
- an uncommitted transaction is rolled back when the block ends, exactly as closing
  the connection would have done;
- ``row_factory`` and ``text_factory`` are reset on every lease;
- a database file that was replaced or deleted is noticed (inode check) and the old
  handle is dropped, so nobody reads a file that is no longer the database.

Pooled connections run their worker thread as a daemon: an idle connection must never
keep the interpreter from exiting. ``:memory:`` and ``file:`` URIs are never pooled
(each connection is its own database). ``CCDB_SQLITE_POOL=0`` turns pooling off.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import time
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Any, cast

import aiosqlite

logger = logging.getLogger(__name__)

# Idle connections kept across all databases; the oldest goes when a new one would exceed it.
MAX_IDLE_TOTAL = 16
# An idle connection older than this is closed instead of lent.
IDLE_TTL_SECONDS = 300.0
# Closing an idle connection never waits longer than this.
CLOSE_TIMEOUT_SECONDS = 5.0

_Key = tuple[str, tuple[tuple[str, Any], ...]]


@dataclass
class _Idle:
    key: _Key
    conn: aiosqlite.Connection
    file_id: tuple[int, int] | None
    since: float
    loop: asyncio.AbstractEventLoop


_idle: list[_Idle] = []  # oldest first
_stats = {"opened": 0, "reused": 0, "closed": 0}


def _enabled() -> bool:
    return os.environ.get("CCDB_SQLITE_POOL", "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )


def _poolable(path: str) -> bool:
    return bool(path) and path != ":memory:" and not path.startswith("file:")


def _file_id(path: str) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_dev, st.st_ino)


def stats() -> dict[str, int]:
    """Counters for tests and diagnostics: opened, reused (leases from the pool), closed."""
    return {**_stats, "idle": len(_idle)}


def _usable(conn: aiosqlite.Connection, loop: asyncio.AbstractEventLoop) -> bool:
    """Whether *conn* can still answer on *loop*.

    A connection is only lent on the event loop that returned it: if an older loop
    closed while a result was on its way, aiosqlite's worker thread dies on the
    closed loop and anything queued to it afterwards would wait forever.
    """
    thread = getattr(conn, "_thread", None)
    alive = thread is None or thread.is_alive()
    return alive and getattr(conn, "_connection", None) is not None and not loop.is_closed()


def _discard(conn: aiosqlite.Connection) -> None:
    """Stop a connection without awaiting it (safe from any state, even a cancelled one)."""
    _stats["closed"] += 1
    try:
        conn.stop()
    except Exception:  # pragma: no cover - stop() only queues a message
        logger.debug("sqlite pool: stop failed", exc_info=True)


class _Lease:
    """``async with`` handle returned by :func:`connect`."""

    def __init__(self, path: str, kwargs: dict[str, Any]) -> None:
        self._path = path
        self._kwargs = kwargs
        self._key: _Key = (path, tuple(sorted(kwargs.items())))
        self._conn: aiosqlite.Connection | None = None
        self._file_id: tuple[int, int] | None = None

    def _take_idle(self) -> aiosqlite.Connection | None:
        now = time.monotonic()
        loop = asyncio.get_running_loop()
        current = _file_id(self._path)
        for i in range(len(_idle) - 1, -1, -1):  # newest first: the warmest cache
            entry = _idle[i]
            if entry.key != self._key:
                continue
            del _idle[i]
            stale = now - entry.since > IDLE_TTL_SECONDS
            moved = entry.file_id != current or current is None
            if stale or moved or entry.loop is not loop or not _usable(entry.conn, loop):
                _discard(entry.conn)
                continue
            self._file_id = entry.file_id
            return entry.conn
        return None

    async def _open(self) -> aiosqlite.Connection:
        conn = aiosqlite.connect(self._path, **self._kwargs)
        thread = getattr(conn, "_thread", None)
        if thread is not None:
            thread.daemon = True  # an idle pooled connection must not block interpreter exit
        await conn
        self._file_id = _file_id(self._path)
        _stats["opened"] += 1
        return conn

    async def __aenter__(self) -> aiosqlite.Connection:
        conn = self._take_idle()
        if conn is None:
            conn = await self._open()
        else:
            _stats["reused"] += 1
            conn.row_factory = None
            conn.text_factory = str
        self._conn = conn
        return conn

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        conn, self._conn = self._conn, None
        if conn is None or getattr(conn, "_connection", None) is None:
            return  # the block closed it itself
        try:
            if conn.in_transaction:
                await conn.rollback()  # what close() would have done to uncommitted work
        except BaseException:
            _discard(conn)
            raise
        if self._file_id is None or self._file_id != _file_id(self._path):
            await self._close(conn)
            return
        loop = asyncio.get_running_loop()
        _idle.append(_Idle(self._key, conn, self._file_id, time.monotonic(), loop))
        while len(_idle) > MAX_IDLE_TOTAL:
            await _close_idle(_idle.pop(0))

    @staticmethod
    async def _close(conn: aiosqlite.Connection) -> None:
        _stats["closed"] += 1
        try:
            await asyncio.wait_for(conn.close(), CLOSE_TIMEOUT_SECONDS)
        except Exception:
            logger.debug("sqlite pool: close failed", exc_info=True)
            conn.stop()


async def _close_idle(entry: _Idle) -> None:
    """Close an idle connection: awaited on its own loop, otherwise just stopped."""
    loop = asyncio.get_running_loop()
    if entry.loop is loop and _usable(entry.conn, loop):
        await _Lease._close(entry.conn)
    else:
        _discard(entry.conn)


class _Plain:
    """Unpooled fallback with the same shape as :class:`_Lease`."""

    def __init__(self, path: str, kwargs: dict[str, Any]) -> None:
        self._cm = aiosqlite.connect(path, **kwargs)

    async def __aenter__(self) -> aiosqlite.Connection:
        return await self._cm.__aenter__()

    async def __aexit__(self, *exc: Any) -> None:
        await self._cm.__aexit__(*exc)


def connect(database: str | os.PathLike[str], **kwargs: Any) -> _Lease | _Plain:
    """Borrow a connection to *database* for one ``async with`` block.

    Accepts the keyword arguments of :func:`sqlite3.connect` (``timeout``,
    ``isolation_level``...); connections are pooled separately per argument set.
    """
    path = os.fspath(database)
    if not _enabled() or not _poolable(path):
        return _Plain(path, kwargs)
    return _Lease(path, kwargs)


@asynccontextmanager
async def connect_rows(
    database: str | os.PathLike[str], **kwargs: Any
) -> AsyncIterator[aiosqlite.Connection]:
    """Borrow a connection with column-name lookup for this lease only."""
    async with connect(database, **kwargs) as db:
        db.row_factory = aiosqlite.Row
        yield db


# aiosqlite annotates every result as Row and fetchall as Iterable. The SQLite
# cursor returns a list, with tuples on a plain connection and Row on connect_rows.
async def fetch_tuples(
    database: str | os.PathLike[str], sql: str, params: Iterable[Any] = ()
) -> list[tuple[Any, ...]]:
    """Run one standalone query. Keep related reads on an explicit connection."""
    async with connect(database) as db:
        return cast(list[tuple[Any, ...]], await db.execute_fetchall(sql, params))


async def fetch_rows(
    database: str | os.PathLike[str], sql: str, params: Iterable[Any] = ()
) -> list[aiosqlite.Row]:
    """Run one standalone query with column-name lookup."""
    async with connect_rows(database) as db:
        return cast(list[aiosqlite.Row], await db.execute_fetchall(sql, params))


async def fetch_tuple(
    database: str | os.PathLike[str], sql: str, params: Iterable[Any] = ()
) -> tuple[Any, ...] | None:
    """Fetch only the first tuple, or None for an empty result."""
    async with connect(database) as db:
        cursor = await db.execute(sql, params)
        return cast(tuple[Any, ...] | None, await cursor.fetchone())


async def fetch_row(
    database: str | os.PathLike[str], sql: str, params: Iterable[Any] = ()
) -> aiosqlite.Row | None:
    """Fetch only the first named row, or None for an empty result."""
    async with connect_rows(database) as db:
        cursor = await db.execute(sql, params)
        return await cursor.fetchone()


@asynccontextmanager
async def write(
    database: str | os.PathLike[str], **kwargs: Any
) -> AsyncIterator[aiosqlite.Connection]:
    """Commit once on normal exit, including return. A failed lease rolls back pending work.

    The write lock is held across every ``await`` in the block, so a stalled event loop
    keeps other writers out. Prefer run_transaction() for a short write on a busy path.
    Use connect() for conditional commits or when the precise commit point matters.
    """
    async with connect(database, **kwargs) as db:
        yield db
        await db.commit()


async def run_transaction[T](
    database: str | os.PathLike[str], work: Callable[[sqlite3.Connection], T], **kwargs: Any
) -> T:
    """Run *work* and commit it in one step on the connection's own thread.

    With ``await db.execute(...)`` followed by ``await db.commit()`` the write lock is held
    until the event loop gets round to sending the commit. If the loop stalls in between,
    every other writer waits and can time out with "database is locked". Here the lock is
    released by the same thread that took it, whatever the loop is doing.

    *work* runs outside the event loop thread: it must only use the connection it is given
    and values that nobody else changes. If it raises, everything it did is rolled back.
    """
    async with connect(database, **kwargs) as db:

        def transact() -> T:
            conn = db._conn
            try:
                result = work(conn)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            return result

        # aiosqlite has no public way to run a function on its worker thread.
        return await db._execute(transact)


async def execute_write(
    database: str | os.PathLike[str], sql: str, params: Iterable[Any] = (), **kwargs: Any
) -> int:
    """Commit one standalone statement and return its affected row count."""
    bound: Any = params

    def work(conn: sqlite3.Connection) -> int:
        return conn.execute(sql, bound).rowcount

    return await run_transaction(database, work, **kwargs)


async def apply_schema(database: str | os.PathLike[str], schema: str) -> None:
    """Run a repository's standalone schema script with SQLite's executescript semantics."""
    async with write(database) as db:
        await db.executescript(schema)


async def close_all() -> None:
    """Close every idle connection (tests, shutdown)."""
    while _idle:
        await _close_idle(_idle.pop())
