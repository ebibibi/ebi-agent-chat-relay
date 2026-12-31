"""Positive consent for automatic titles. Missing provenance always means hands off."""

from __future__ import annotations

import json
import sqlite3
import time

from claude_code_core import sqlite_pool

from .discord_ui.thread_retitle import RetitlePolicy
from .thread_marker import (
    retag_thread_name,
    set_outcome_thread_name,
    split_marker_tags,
    thread_outcome,
)

POLICY = RetitlePolicy()

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversation_titles (
    item TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    original TEXT NOT NULL,
    expected TEXT NOT NULL,
    since REAL,
    recent TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS discord_name_edits (
    thread INTEGER PRIMARY KEY, older REAL, latest REAL
);
"""


def replacement(name: str, title: str) -> str:
    """A delayed suggestion must preserve even an outcome added during generation."""
    if not split_marker_tags(title)[1].strip():
        return name
    return set_outcome_thread_name(retag_thread_name(name, title), thread_outcome(name))


def body(name: str) -> str:
    return split_marker_tags(name)[1].strip()


async def register(path: str, key: int, name: str) -> None:
    async with sqlite_pool.write(path) as db:
        await db.executescript(SCHEMA)
        await db.execute(
            "INSERT OR IGNORE INTO conversation_titles(item,source,original,expected)"
            " VALUES (?, 'discord', ?, ?)",
            (f"t{key}", name, name),
        )


async def allowed(path: str, key: int, source: str, name: str) -> bool:
    rows = await sqlite_pool.fetch_rows(
        path,
        "SELECT expected FROM conversation_titles WHERE item=? AND source=?",
        (f"t{key}", source),
    )
    return bool(rows and rows[0][0] == (name if source == "discord" else body(name)))


async def pin(path: str, key: int) -> None:
    await sqlite_pool.execute_write(
        path,
        "UPDATE conversation_titles SET source='manual', recent='[]' WHERE item=?",
        (f"t{key}",),
    )


async def claim(
    path: str, key: int, source: str, text: str, policy: RetitlePolicy = POLICY
) -> tuple[str, ...] | None:
    """Atomically charge a window before launching a model. Use wall time across restarts."""
    if not text.strip():
        return None

    def work(db: sqlite3.Connection) -> tuple[str, ...] | None:
        db.execute("BEGIN IMMEDIATE")
        item = f"t{key}"
        row = db.execute(
            "SELECT since,recent FROM conversation_titles WHERE item=? AND source=?", (item, source)
        ).fetchone()
        if not row:
            return None
        now = time.time()
        since = now if row[0] is None else row[0]
        recent = [*json.loads(row[1]), text.strip()[: policy.message_chars_kept]][
            -policy.recent_messages_kept :
        ]
        due = (
            len(recent) >= policy.messages_before_retitle
            and now - since >= policy.min_interval_seconds
        )
        db.execute(
            "UPDATE conversation_titles SET since=?, recent=? WHERE item=?",
            (now if due else since, "[]" if due else json.dumps(recent), item),
        )
        return tuple(recent) if due else None

    return await sqlite_pool.run_transaction(path, work)


async def reset(path: str, key: int) -> None:
    await sqlite_pool.execute_write(
        path, "UPDATE conversation_titles SET since=NULL,recent='[]' WHERE item=?", (f"t{key}",)
    )
