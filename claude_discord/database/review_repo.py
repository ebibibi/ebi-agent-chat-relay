"""Review decks: what a thread asked a person to look at, until it is answered (ADR-0030).

One row per deck. A deck is *open* until the person sends it (``submitted``), the agent takes
it back or the person drops it (``withdrawn``), or a newer deck with the same key replaces it
(``replaced``). Rows are closed, never deleted, so the result stays readable after it was
delivered.

Images uploaded for decks live in ``review_files`` next to the database, kept by the same
byte-checked store the Console pages use (images only).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aiosqlite

from claude_code_core import sqlite_pool

from ..review_deck import ReviewCard, ReviewDeckSpec
from ..timestamps import now_timestamp
from .page_files import PageFiles

STATE_OPEN = "open"
STATE_SUBMITTED = "submitted"
STATE_WITHDRAWN = "withdrawn"
STATE_REPLACED = "replaced"
#: Open decks one thread may hold at once; an agent that needs more is not batching.
MAX_OPEN_PER_THREAD = 10
#: The single directory name under ``review_files`` (PageFiles keeps files per slug).
FILES_SLUG = "decks"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS review_decks (
    id TEXT PRIMARY KEY,
    thread_id INTEGER NOT NULL,
    deck_key TEXT NOT NULL DEFAULT '',
    spec TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    closed_at TEXT,
    result TEXT,
    submitted_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_review_decks_open ON review_decks (state, thread_id);
"""


class ReviewDeckLimitError(ValueError):
    """The thread already holds as many open decks as it may."""


@dataclass(frozen=True)
class ReviewDeck:
    id: str
    thread_id: int
    spec: ReviewDeckSpec
    state: str
    created_at: str
    closed_at: str | None = None
    result: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            # Thread ids exceed 2**53: as a JSON number a browser would round them.
            "thread_id": str(self.thread_id),
            **self.spec.as_dict(),
            "state": self.state,
            "created_at": self.created_at,
            "closed_at": self.closed_at,
            "result": self.result,
            "console_path": f"/#review/{self.id}",
        }

    def summary(self) -> dict[str, Any]:
        """What the Console's menu needs: no card content."""
        return {
            "id": self.id,
            "thread_id": str(self.thread_id),
            "title": self.spec.title,
            "count": len(self.spec.cards),
            "created_at": self.created_at,
        }


def _spec(raw: str) -> ReviewDeckSpec:
    data = json.loads(raw)
    cards = tuple(
        ReviewCard(
            id=c["id"],
            title=c["title"],
            check=c["check"],
            reasons=tuple(c.get("reasons") or ()),
            image=c.get("image", ""),
            markdown=c.get("markdown", ""),
            html=c.get("html", ""),
            url=c.get("url", ""),
        )
        for c in data["cards"]
    )
    return ReviewDeckSpec(
        title=data["title"], cards=cards, intro=data.get("intro", ""), key=data.get("key", "")
    )


def _row(row: aiosqlite.Row) -> ReviewDeck:
    return ReviewDeck(
        id=row["id"],
        thread_id=row["thread_id"],
        spec=_spec(row["spec"]),
        state=row["state"],
        created_at=row["created_at"],
        closed_at=row["closed_at"],
        result=json.loads(row["result"]) if row["result"] else None,
    )


class ReviewDeckRepository:
    """CRUD for the ``review_decks`` table. One connection per call."""

    def __init__(self, db_path: str, files_dir: Path | None = None) -> None:
        self._db_path = db_path
        self.files = PageFiles(files_dir or Path(db_path).parent / "review_files")

    async def init_db(self) -> None:
        await sqlite_pool.apply_schema(self._db_path, _SCHEMA)

    async def put(self, thread_id: int, spec: ReviewDeckSpec) -> ReviewDeck:
        """Store *spec* as a new open deck of *thread_id*, replacing its open deck with the key."""
        deck_id = uuid.uuid4().hex[:16]
        async with sqlite_pool.connect(self._db_path) as db:
            if spec.key:
                await db.execute(
                    "UPDATE review_decks SET state = ?, closed_at = ?"
                    " WHERE thread_id = ? AND deck_key = ? AND state = ?",
                    (STATE_REPLACED, now_timestamp(), int(thread_id), spec.key, STATE_OPEN),
                )
            cursor = await db.execute(
                "SELECT COUNT(*) FROM review_decks WHERE thread_id = ? AND state = ?",
                (int(thread_id), STATE_OPEN),
            )
            row = await cursor.fetchone()
            if row is not None and row[0] >= MAX_OPEN_PER_THREAD:
                await db.rollback()
                raise ReviewDeckLimitError(
                    f"this thread already has {MAX_OPEN_PER_THREAD} open review decks; "
                    "withdraw one or wait for answers"
                )
            await db.execute(
                "INSERT INTO review_decks (id, thread_id, deck_key, spec, state, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    deck_id,
                    int(thread_id),
                    spec.key,
                    json.dumps(spec.as_dict(), ensure_ascii=False),
                    STATE_OPEN,
                    now_timestamp(),
                ),
            )
            await db.commit()
        deck = await self.get(deck_id)
        assert deck is not None
        return deck

    async def get(self, deck_id: str) -> ReviewDeck | None:
        rows = await sqlite_pool.fetch_rows(
            self._db_path, "SELECT * FROM review_decks WHERE id = ?", (deck_id,)
        )
        return _row(rows[0]) if rows else None

    async def list_open(self) -> list[ReviewDeck]:
        rows = await sqlite_pool.fetch_rows(
            self._db_path,
            "SELECT * FROM review_decks WHERE state = ? ORDER BY created_at, rowid",
            (STATE_OPEN,),
        )
        return [_row(r) for r in rows]

    async def list_for_thread(self, thread_id: int, *, limit: int = 20) -> list[ReviewDeck]:
        """The thread's decks, newest first, in every state."""
        async with sqlite_pool.connect_rows(self._db_path) as db:
            rows = await db.execute_fetchall(
                "SELECT * FROM review_decks WHERE thread_id = ?"
                " ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (int(thread_id), max(1, min(int(limit), 100))),
            )
        return [_row(r) for r in rows]

    async def claim_submission(self, deck_id: str, result: dict[str, Any], who: str) -> bool:
        """Close an open deck with *result*. False when it was not open (sent twice, withdrawn)."""
        async with sqlite_pool.connect(self._db_path) as db:
            cursor = await db.execute(
                "UPDATE review_decks SET state = ?, closed_at = ?, result = ?, submitted_by = ?"
                " WHERE id = ? AND state = ?",
                (
                    STATE_SUBMITTED,
                    now_timestamp(),
                    json.dumps(result, ensure_ascii=False),
                    who[:120],
                    deck_id,
                    STATE_OPEN,
                ),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def release_submission(self, deck_id: str) -> None:
        """Open a claimed deck again: its result could not be delivered."""
        await sqlite_pool.execute_write(
            self._db_path,
            "UPDATE review_decks SET state = ?, closed_at = NULL, result = NULL,"
            " submitted_by = NULL WHERE id = ? AND state = ?",
            (STATE_OPEN, deck_id, STATE_SUBMITTED),
        )

    async def withdraw(self, thread_id: int, deck_id: str) -> bool:
        """The agent takes back one of its open decks, or the person drops it."""
        async with sqlite_pool.connect(self._db_path) as db:
            cursor = await db.execute(
                "UPDATE review_decks SET state = ?, closed_at = ?"
                " WHERE id = ? AND thread_id = ? AND state = ?",
                (STATE_WITHDRAWN, now_timestamp(), deck_id, int(thread_id), STATE_OPEN),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def withdraw_all(self, thread_id: int) -> int:
        """Close every open deck of *thread_id*: the thread was finished without answering them."""
        async with sqlite_pool.connect(self._db_path) as db:
            cursor = await db.execute(
                "UPDATE review_decks SET state = ?, closed_at = ?"
                " WHERE thread_id = ? AND state = ?",
                (STATE_WITHDRAWN, now_timestamp(), int(thread_id), STATE_OPEN),
            )
            await db.commit()
            return cursor.rowcount
