"""Conversations the console owns: the transcript and title of each one.

A console conversation is the console's equivalent of a chat thread. It is
keyed by the same ``ThreadKey`` the session table, the slot queue and the
registry use (issued by the ``frontend_threads`` ledger under the frontend
name ``console``), so everything downstream of the frontend seam treats it
like any other thread. What Discord would keep for a thread — its name, with
the outcome marker in it, and its messages — is kept here instead.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import aiosqlite

from claude_code_core import sqlite_pool
from claude_code_core.row_cache import RowCache

from ..timestamps import now_timestamp

#: The ``frontend`` name in the ledger and in ``sessions.origin``.
CONSOLE_FRONTEND = "console"

MAX_NAME_CHARS = 200
#: One stored message. The model's answer is never split for the console, so
#: the cap is a guard against a runaway, not a rendering limit.
MAX_MESSAGE_CHARS = 100_000
#: Conversations per query in :meth:`ConversationRepository.openings` (SQLite's variable limit).
_OPENINGS_BATCH = 500

_SCHEMA = """
CREATE TABLE IF NOT EXISTS console_conversations (
    thread_key INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_activity_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS console_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_key INTEGER NOT NULL,
    author TEXT NOT NULL,
    is_bot INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    model TEXT
);
CREATE INDEX IF NOT EXISTS idx_console_messages_thread ON console_messages(thread_key, id);
"""


@dataclass(frozen=True)
class Conversation:
    """One row of ``console_conversations``."""

    thread_key: int
    name: str
    created_at: str
    last_activity_at: str


@dataclass(frozen=True)
class ConsoleMessage:
    """One row of ``console_messages``."""

    id: int
    thread_key: int
    author: str
    is_bot: bool
    content: str
    created_at: str
    #: The model that wrote an agent message; None for people and older rows.
    model: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """The same shape the console returns for a chat thread's message."""
        return {
            "id": self.id,
            "author": self.author,
            "is_bot": self.is_bot,
            "content": self.content,
            "truncated": False,
            "created_at": self.created_at,
            "jump_url": None,
            "model": self.model,
        }


class ConversationRepository:
    """CRUD for the console's conversations. One short-lived connection per call."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._rows = RowCache[Conversation]("thread_key", row_to_conversation)

    @property
    def db_path(self) -> str:
        return self._db_path

    async def init_db(self) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await db.executescript(_SCHEMA)
            # Added after the table shipped; CREATE IF NOT EXISTS keeps old columns.
            columns = {
                row[1] for row in await db.execute_fetchall("PRAGMA table_info(console_messages)")
            }
            if "model" not in columns:
                await db.execute("ALTER TABLE console_messages ADD COLUMN model TEXT")

    async def create(self, thread_key: int, name: str) -> Conversation:
        """Record a conversation. Idempotent: an existing one is returned as is."""
        existing = await self.get(thread_key)
        if existing is not None:
            return existing
        now = now_timestamp()
        conversation = Conversation(
            thread_key=thread_key,
            name=name.strip()[:MAX_NAME_CHARS] or str(thread_key),
            created_at=now,
            last_activity_at=now,
        )
        async with sqlite_pool.write(self._db_path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO console_conversations"
                " (thread_key, name, created_at, last_activity_at) VALUES (?, ?, ?, ?)",
                (
                    conversation.thread_key,
                    conversation.name,
                    conversation.created_at,
                    conversation.last_activity_at,
                ),
            )
        return conversation

    async def get(self, thread_key: int) -> Conversation | None:
        rows = await sqlite_pool.fetch_rows(
            self._db_path, "SELECT * FROM console_conversations WHERE thread_key = ?", (thread_key,)
        )
        return row_to_conversation(rows[0]) if rows else None

    async def list_all(self) -> list[Conversation]:
        rows = await sqlite_pool.fetch_rows(self._db_path, "SELECT * FROM console_conversations")
        return list(self._rows.objects(rows).values())

    async def mark(self, key: int, outcome: str | None) -> str:
        from ..thread_marker import set_outcome_thread_name

        def work(db: sqlite3.Connection) -> str:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT name FROM console_conversations WHERE thread_key=?", (key,)
            ).fetchone()
            if not row:
                raise LookupError(f"unknown console conversation {key}")
            name = set_outcome_thread_name(row[0], outcome, limit=None)
            if name != row[0]:
                db.execute(
                    "UPDATE console_conversations SET name=? WHERE thread_key=?", (name, key)
                )
            return name

        return await sqlite_pool.run_transaction(self._db_path, work)

    async def set_name(self, thread_key: int, name: str) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await db.execute(
                "UPDATE console_conversations SET name = ? WHERE thread_key = ?",
                (name.strip()[:MAX_NAME_CHARS], thread_key),
            )

    async def append(
        self,
        thread_key: int,
        *,
        author: str,
        is_bot: bool,
        content: str,
        model: str | None = None,
    ) -> int:
        """Store a message and move the conversation's last activity to now."""
        now = now_timestamp()

        def work(db: sqlite3.Connection) -> int:
            cursor = db.execute(
                "INSERT INTO console_messages"
                " (thread_key, author, is_bot, content, created_at, model)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (thread_key, author, int(is_bot), content[:MAX_MESSAGE_CHARS], now, model),
            )
            db.execute(
                "UPDATE console_conversations SET last_activity_at = ? WHERE thread_key = ?",
                (now, thread_key),
            )
            return int(cursor.lastrowid or 0)

        return await sqlite_pool.run_transaction(self._db_path, work)

    async def search(self, query: str, limit: int = 50) -> list[dict[str, Any]]:
        """Latest matching message per conversation; literal substring, including % and _."""
        rows = await sqlite_pool.fetch_rows(
            self._db_path,
            "SELECT m.thread_key, m.content FROM console_messages m "
            "JOIN (SELECT thread_key, MAX(id) AS id FROM console_messages "
            "WHERE instr(lower(content), lower(?)) > 0 GROUP BY thread_key) hit "
            "ON m.id = hit.id ORDER BY m.id DESC LIMIT ?",
            (query, limit),
        )
        return [dict(row) for row in rows]

    async def openings(
        self, thread_keys: Iterable[int], per_thread: int
    ) -> dict[int, list[tuple[str, bool, str]]]:
        """The first *per_thread* messages of each conversation: ``(author, is_bot, text)``.

        Ordered like :meth:`history` (by time, then id). Only the first 200 characters of
        each message are read: callers look at how a thread opened, not at what it says.
        """
        keys = sorted({int(k) for k in thread_keys})
        out: dict[int, list[tuple[str, bool, str]]] = {}
        async with sqlite_pool.connect(self._db_path) as db:
            for start in range(0, len(keys), _OPENINGS_BATCH):
                batch = keys[start : start + _OPENINGS_BATCH]
                marks = ",".join("?" * len(batch))
                rows = await db.execute_fetchall(
                    "SELECT thread_key, author, is_bot, substr(content, 1, 200) FROM ("
                    " SELECT thread_key, author, is_bot, content, ROW_NUMBER() OVER ("
                    "  PARTITION BY thread_key ORDER BY created_at, id) AS n"
                    f" FROM console_messages WHERE thread_key IN ({marks})"
                    ") WHERE n <= ? ORDER BY thread_key, n",
                    (*batch, per_thread),
                )
                for key, author, is_bot, text in rows:
                    out.setdefault(int(key), []).append((str(author), bool(is_bot), str(text)))
        return out

    async def beginning(self, thread_key: int, limit: int) -> list[ConsoleMessage]:
        """The first *limit* messages, oldest first (ordered like :meth:`history`)."""
        rows = await sqlite_pool.fetch_rows(
            self._db_path,
            "SELECT * FROM console_messages WHERE thread_key = ? ORDER BY created_at, id LIMIT ?",
            (thread_key, limit),
        )
        return [_to_message(r) for r in rows]

    async def history(self, thread_key: int, limit: int) -> list[ConsoleMessage]:
        """The latest *limit* messages, oldest first."""
        rows = await sqlite_pool.fetch_rows(
            self._db_path,
            # By time, then id: history copied from Discord (#adoption) is
            # inserted after newer rows but belongs before them.
            "SELECT * FROM console_messages WHERE thread_key = ?"
            " ORDER BY created_at DESC, id DESC LIMIT ?",
            (thread_key, limit),
        )
        return [_to_message(r) for r in reversed(rows)]


def row_to_conversation(row: aiosqlite.Row) -> Conversation:
    return Conversation(
        thread_key=int(row["thread_key"]),
        name=row["name"],
        created_at=row["created_at"],
        last_activity_at=row["last_activity_at"],
    )


def _to_message(row: aiosqlite.Row) -> ConsoleMessage:
    return ConsoleMessage(
        id=int(row["id"]),
        thread_key=int(row["thread_key"]),
        author=row["author"],
        is_bot=bool(row["is_bot"]),
        content=row["content"],
        created_at=row["created_at"],
        model=row["model"],
    )
