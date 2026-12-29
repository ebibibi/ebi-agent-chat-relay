"""Persistent discussions attached to selections in delivered HTML files."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Literal

from claude_code_core import sqlite_pool

from ..timestamps import precise_timestamp

_SCHEMA = """
CREATE TABLE IF NOT EXISTS html_comments (
    id TEXT PRIMARY KEY,
    thread_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    anchor TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_html_comments_path ON html_comments(path);
CREATE TABLE IF NOT EXISTS html_comment_replies (
    id TEXT PRIMARY KEY,
    comment_id TEXT NOT NULL REFERENCES html_comments(id),
    role TEXT NOT NULL CHECK(role IN ('person', 'agent')),
    body TEXT NOT NULL,
    who TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_html_comment_replies_comment ON html_comment_replies(comment_id);
"""

_SELECT = """
SELECT c.id, c.thread_id, c.path, c.anchor, c.status, c.created_at, c.updated_at,
       r.id, r.role, r.body, r.who, r.created_at
FROM html_comments c JOIN html_comment_replies r ON r.comment_id = c.id
"""
_ORDER = " ORDER BY c.rowid, r.rowid"


@dataclass(frozen=True)
class HtmlReply:
    id: str
    role: Literal["person", "agent"]
    body: str
    who: str
    created_at: str


@dataclass(frozen=True)
class HtmlComment:
    id: str
    thread_id: int
    path: str
    anchor: dict[str, Any]
    status: str
    created_at: str
    updated_at: str
    replies: list[HtmlReply]

    def to_json(self) -> dict[str, Any]:
        # Preserve thread keys larger than JavaScript's safe integer range.
        return {**asdict(self), "thread_id": str(self.thread_id)}


def _comments(rows: list[tuple[Any, ...]]) -> list[HtmlComment]:
    comments: list[HtmlComment] = []
    for row in rows:
        if not comments or comments[-1].id != row[0]:
            comments.append(
                HtmlComment(row[0], row[1], row[2], json.loads(row[3]), row[4], row[5], row[6], [])
            )
        comments[-1].replies.append(HtmlReply(*row[7:]))
    return comments


def _snapshot(db: sqlite3.Connection, comment_id: str) -> HtmlComment:
    # A concurrent reply must not replace the message the caller is about to deliver.
    rows = db.execute(_SELECT + " WHERE c.id = ?" + _ORDER, (comment_id,)).fetchall()
    return _comments(rows)[0]


def _append(
    db: sqlite3.Connection, comment_id: str, role: str, body: str, who: str, now: str
) -> None:
    db.execute(
        "INSERT INTO html_comment_replies (id, comment_id, role, body, who, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (uuid.uuid4().hex, comment_id, role, body, who, now),
    )


class HtmlCommentRepository:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init_db(self) -> None:
        await sqlite_pool.apply_schema(self.db_path, _SCHEMA)

    async def create(
        self, thread_id: int, path: str, anchor: dict[str, Any], body: str, who: str
    ) -> HtmlComment:
        comment_id = uuid.uuid4().hex
        now = precise_timestamp()
        encoded = json.dumps(anchor)

        def insert(db: sqlite3.Connection) -> HtmlComment:
            db.execute(
                """INSERT INTO html_comments
                   (id, thread_id, path, anchor, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 'needs_agent', ?, ?)""",
                (comment_id, thread_id, path, encoded, now, now),
            )
            _append(db, comment_id, "person", body, who, now)

            return _snapshot(db, comment_id)

        return await sqlite_pool.run_transaction(self.db_path, insert)

    async def get(self, comment_id: str) -> HtmlComment | None:
        rows = await sqlite_pool.fetch_tuples(
            self.db_path, _SELECT + " WHERE c.id = ?" + _ORDER, (comment_id,)
        )
        return _comments(rows)[0] if rows else None

    async def list_for_path(self, path: str) -> list[HtmlComment]:
        rows = await sqlite_pool.fetch_tuples(
            self.db_path, _SELECT + " WHERE c.path = ?" + _ORDER, (path,)
        )
        return _comments(rows)

    async def reply(self, comment_id: str, role: str, body: str, who: str) -> HtmlComment | None:
        if role not in ("person", "agent"):
            raise ValueError("Unknown reply role")
        status = "needs_agent" if role == "person" else "needs_person"
        now = precise_timestamp()

        def append(db: sqlite3.Connection) -> HtmlComment | None:
            updated = db.execute(
                "UPDATE html_comments SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, comment_id),
            )
            if not updated.rowcount:
                return None
            _append(db, comment_id, role, body, who, now)
            return _snapshot(db, comment_id)

        return await sqlite_pool.run_transaction(self.db_path, append)

    async def resolve(self, comment_id: str, who: str) -> HtmlComment | None:
        def close(db: sqlite3.Connection) -> HtmlComment | None:
            updated = db.execute(
                "UPDATE html_comments SET status = 'resolved', updated_at = ? WHERE id = ?",
                (precise_timestamp(), comment_id),
            )
            return _snapshot(db, comment_id) if updated.rowcount else None

        return await sqlite_pool.run_transaction(self.db_path, close)
