"""Serialize all Discord name writers and share the rolling two-edit budget."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from collections.abc import Callable
from typing import Any
from weakref import WeakValueDictionary

from claude_code_core import sqlite_pool

from . import title_state

#: How often a status change is sent again when Discord does not answer in time.
_MAX_ATTEMPTS = 3

_locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()


def lock(key: int) -> asyncio.Lock:
    return _locks.setdefault(key, asyncio.Lock())


async def reserve(path: str, key: int) -> float:
    """Reserve before sending, including uncertain HTTP failures. Return retry delay."""

    def work(db: sqlite3.Connection) -> float:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        row = db.execute(
            "SELECT older,latest FROM discord_name_edits WHERE thread=?", (key,)
        ).fetchone()
        if row and row[0] is not None and row[0] + 601 > now:
            return row[0] + 601 - now
        db.execute(
            "INSERT INTO discord_name_edits VALUES(?, ?, ?) ON CONFLICT(thread)"
            " DO UPDATE SET older=latest, latest=excluded.latest",
            (key, None, now),
        )
        return 0

    return await sqlite_pool.run_transaction(path, work)


async def observe(path: str, key: int, name: str) -> None:
    """A change outside our serialized edits permanently revokes permission."""
    async with lock(key):
        await sqlite_pool.execute_write(
            path,
            "UPDATE conversation_titles SET source='manual', recent='[]'"
            " WHERE item=? AND source='discord' AND expected<>?",
            (f"t{key}", name),
        )


async def edit(thread: Any, transform: Callable[[str], str], *, automatic: bool = False) -> None:
    client = thread._state._get_client()
    path = getattr(client, "title_database", None)
    if not isinstance(path, str):
        # Embedded surfaces without the bridge stores use discord.py's rate limiter.
        name = transform(thread.name if isinstance(thread.name, str) else "")
        if name != thread.name:
            await thread.edit(name=name)
        return
    key = thread.id
    attempts = 0
    while True:
        async with lock(key):
            fresh = await client.fetch_channel(key)
            current = fresh.name
            if automatic and (
                fresh.owner_id != client.user.id
                or not await title_state.allowed(path, key, "discord", current)
            ):
                await title_state.pin(path, key)
                return
            name = transform(current)
            if name == current:
                return
            delay = await reserve(path, key)
            if not delay:
                # Avoid a stale retry if discord.py encounters a remote rate limit.
                attempts += 1
                try:
                    async with asyncio.timeout(15):
                        result = await fresh.edit(name=name)
                except TimeoutError:
                    # Discord may count edits we do not know of. A status must still land:
                    # read the name again and retry within the budget.
                    if automatic or attempts >= _MAX_ATTEMPTS:
                        raise
                    continue
                await sqlite_pool.execute_write(
                    path,
                    "UPDATE conversation_titles SET expected=? WHERE item=?"
                    " AND source='discord' AND expected=?",
                    (result.name, f"t{key}", current),
                )
                return
        if automatic:
            return  # status changes have priority
        await asyncio.sleep(delay)
