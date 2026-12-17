"""Notice that a SQLite database changed without reading any of it (#2006).

``PRAGMA data_version`` answers a number that moves when *another* connection, in this
process or any other, commits a change. A connection kept for nothing but that question
therefore sees every write, and an unchanged number means a cached read is still right.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3

import aiosqlite

logger = logging.getLogger(__name__)


def _file_id(path: str) -> tuple[int, int] | None:
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return (stat.st_dev, stat.st_ino)


class DbVersion:
    """The version of the database at *path*; compare two answers with ``==``."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._conn: aiosqlite.Connection | None = None
        self._file: tuple[int, int] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        #: Numbers from different connections do not compare, so each one gets its own epoch.
        self._epoch = 0
        self._lock = asyncio.Lock()

    async def read(self) -> tuple[int, int] | None:
        """The current version, or None when it cannot be told: then nothing may be reused."""
        async with self._lock:
            try:
                current = _file_id(self._path)
                if current is None:
                    return None
                if current != self._file or self._loop is not asyncio.get_running_loop():
                    self._drop()
                conn = self._conn or await self._open(current)
                rows = list(await conn.execute_fetchall("PRAGMA data_version"))
                return (self._epoch, int(rows[0][0]))
            except (sqlite3.Error, OSError, ValueError):
                logger.warning("console: could not read the database version", exc_info=True)
                self._drop()
                return None

    async def _open(self, file: tuple[int, int]) -> aiosqlite.Connection:
        conn = aiosqlite.connect(self._path)
        thread = getattr(conn, "_thread", None)
        if thread is not None:
            thread.daemon = True  # an idle connection must not block interpreter exit
        await conn
        self._conn, self._file = conn, file
        self._loop = asyncio.get_running_loop()
        self._epoch += 1
        return conn

    def _drop(self) -> None:
        conn, self._conn, self._file = self._conn, None, None
        if conn is not None:
            conn.stop()

    async def close(self) -> None:
        async with self._lock:
            conn, self._conn, self._file = self._conn, None, None
            if conn is not None and self._loop is asyncio.get_running_loop():
                await conn.close()
            elif conn is not None:
                conn.stop()
