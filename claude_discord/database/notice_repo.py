"""What ``/api/notify`` remembers about notices that carry a ``kind`` (#notify-kinds).

Two kinds need state between notices:

- ``fyi`` notices wait here until the daily digest posts them as one message;
- ``incident`` notices remember which investigation thread a ``key`` opened, so a repeat
  is added to that thread instead of opening another, and how many repeats were held back
  by the cooldown.

``action`` notices need nothing here: they are decision requests, and the request table
already replaces an open card that has the same key.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from claude_code_core.sqlite_pool import connect as pooled_connect

_SCHEMA = """
CREATE TABLE IF NOT EXISTS notice_fyi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_key TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    digested_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_notice_fyi_pending ON notice_fyi(digested_at);
CREATE TABLE IF NOT EXISTS notice_incidents (
    notice_key TEXT PRIMARY KEY,
    thread_id INTEGER NOT NULL,
    opened_at REAL NOT NULL,
    last_sent_at REAL NOT NULL,
    held INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS notice_state (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_LAST_DIGEST = "last_digest_day"


@dataclass(frozen=True)
class FyiNotice:
    id: int
    key: str
    title: str
    message: str
    created_at: str


@dataclass(frozen=True)
class IncidentRecord:
    """The investigation thread a key opened. Times are Unix seconds."""

    key: str
    thread_id: int
    opened_at: float
    last_sent_at: float
    #: Repeats the cooldown held back since the thread last heard about this key.
    held: int


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class NoticeRepository:
    """CRUD for the notice tables. One connection per call."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    async def init_db(self) -> None:
        async with pooled_connect(self._db_path) as db:
            await db.executescript(_SCHEMA)
            await db.commit()

    # -- fyi -------------------------------------------------------------------------

    async def add_fyi(self, *, key: str, title: str, message: str) -> int:
        """Keep a notice for the next digest. A pending one with the same key is replaced."""
        async with pooled_connect(self._db_path) as db:
            if key:
                await db.execute(
                    "DELETE FROM notice_fyi WHERE notice_key = ? AND digested_at IS NULL",
                    (key,),
                )
            cursor = await db.execute(
                "INSERT INTO notice_fyi (notice_key, title, message, created_at)"
                " VALUES (?, ?, ?, ?)",
                (key, title, message, _now_iso()),
            )
            await db.commit()
            return int(cursor.lastrowid or 0)

    async def pending_fyi(self) -> list[FyiNotice]:
        async with pooled_connect(self._db_path) as db:
            rows = await db.execute_fetchall(
                "SELECT id, notice_key, title, message, created_at FROM notice_fyi"
                " WHERE digested_at IS NULL ORDER BY id"
            )
        return [FyiNotice(int(r[0]), r[1], r[2], r[3], r[4]) for r in rows]

    async def mark_digested(self, ids: list[int]) -> None:
        if not ids:
            return
        marks = ",".join("?" for _ in ids)
        async with pooled_connect(self._db_path) as db:
            await db.execute(
                f"UPDATE notice_fyi SET digested_at = ? WHERE id IN ({marks})",
                [_now_iso(), *ids],
            )
            await db.commit()

    async def last_digest_day(self) -> str | None:
        async with pooled_connect(self._db_path) as db:
            rows = list(
                await db.execute_fetchall(
                    "SELECT value FROM notice_state WHERE name = ?", (_LAST_DIGEST,)
                )
            )
        return rows[0][0] if rows else None

    async def set_last_digest_day(self, day: str) -> None:
        async with pooled_connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO notice_state (name, value) VALUES (?, ?)"
                " ON CONFLICT(name) DO UPDATE SET value = excluded.value",
                (_LAST_DIGEST, day),
            )
            await db.commit()

    # -- incident --------------------------------------------------------------------

    async def incident(self, key: str) -> IncidentRecord | None:
        async with pooled_connect(self._db_path) as db:
            rows = list(
                await db.execute_fetchall(
                    "SELECT notice_key, thread_id, opened_at, last_sent_at, held"
                    " FROM notice_incidents WHERE notice_key = ?",
                    (key,),
                )
            )
        if not rows:
            return None
        r = rows[0]
        return IncidentRecord(r[0], int(r[1]), float(r[2]), float(r[3]), int(r[4]))

    async def open_incident(self, key: str, thread_id: int, at: float) -> None:
        """Record that *thread_id* now investigates *key* (replacing a finished thread)."""
        async with pooled_connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO notice_incidents"
                " (notice_key, thread_id, opened_at, last_sent_at, held)"
                " VALUES (?, ?, ?, ?, 0) ON CONFLICT(notice_key) DO UPDATE SET"
                " thread_id = excluded.thread_id, opened_at = excluded.opened_at,"
                " last_sent_at = excluded.last_sent_at, held = 0",
                (key, int(thread_id), at, at),
            )
            await db.commit()

    async def incident_sent(self, key: str, at: float) -> None:
        """The thread heard about *key* again: the held repeats were told with it."""
        async with pooled_connect(self._db_path) as db:
            await db.execute(
                "UPDATE notice_incidents SET last_sent_at = ?, held = 0 WHERE notice_key = ?",
                (at, key),
            )
            await db.commit()

    async def incident_held(self, key: str) -> None:
        async with pooled_connect(self._db_path) as db:
            await db.execute(
                "UPDATE notice_incidents SET held = held + 1 WHERE notice_key = ?", (key,)
            )
            await db.commit()

    async def incident_threads(self) -> list[int]:
        async with pooled_connect(self._db_path) as db:
            rows = await db.execute_fetchall("SELECT thread_id FROM notice_incidents")
        return [int(r[0]) for r in rows]
