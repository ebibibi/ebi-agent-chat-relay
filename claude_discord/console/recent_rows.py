"""The rows the polled board needs, without the finished ones it would drop (#2006).

``trim_done`` takes old finished items off the polled board after everything has been read
and built. They only ever accumulate, so here SQLite leaves them out instead. The condition
is deliberately narrower than ``trim_done``: a row is skipped only when the board would
certainly file it under Done and drop it. Anything doubtful is read, and ``trim_done`` still
has the last word, so the board is the same as the one built from every row.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from claude_code_core import sqlite_pool
from claude_code_core.row_cache import RowCache

from .conversations import Conversation, row_to_conversation
from .work_repo import STATE_DONE, STATE_SOMEDAY, WorkItem, row_to_item, thread_item_id

# A verdict older than the conversation's last message is stale and the item is open again
# (``derive_status``), hence the comparison between the two tables.
_FINISHED = f"""
    w.state IN ('{STATE_DONE}', '{STATE_SOMEDAY}')
    AND w.updated_at < :cutoff AND w.created_at < :cutoff
    AND (w.thread_id IS NULL OR (
        w.thread_id NOT IN (SELECT value FROM json_each(:keep))
        AND EXISTS (
            SELECT 1 FROM console_conversations k WHERE k.thread_key = w.thread_id
            AND k.last_activity_at <= w.updated_at AND k.created_at < :cutoff)))
"""
_ITEMS = f"SELECT w.rowid AS position, w.* FROM work_items w WHERE NOT ({_FINISHED})"
_CONVERSATIONS = f"""
    SELECT c.* FROM console_conversations c WHERE c.thread_key NOT IN (
        SELECT w.thread_id FROM work_items w WHERE w.thread_id IS NOT NULL AND {_FINISHED})
"""
_ITEMS_BY_ID = """
    SELECT w.rowid AS position, w.* FROM work_items w
    WHERE w.id IN (SELECT value FROM json_each(:ids))
"""
_CONVERSATIONS_BY_KEY = """
    SELECT c.* FROM console_conversations c
    WHERE c.thread_key IN (SELECT value FROM json_each(:keys))
"""

# ASCII only: ``str.isdigit`` also accepts characters such as "²" that ``int`` refuses.
_THREAD_ID = re.compile(r"t[0-9]{1,19}")


@dataclass(frozen=True)
class RecentRows:
    overlays: list[WorkItem]
    conversations: list[Conversation]


class RecentRowCaches:
    """The objects of the last read, reused for the rows that did not change (#2531)."""

    def __init__(self) -> None:
        self.overlays = RowCache[WorkItem]("id", row_to_item)
        self.conversations = RowCache[Conversation]("thread_key", row_to_conversation)


def _missing_parents(
    overlays: Mapping[str, WorkItem],
    threads: Iterable[int],
    lineage: Mapping[int, int],
    known: set[str],
) -> set[str]:
    """Parents of the items read so far that have not been looked up yet."""
    wanted: set[str] = set()
    for key in threads:
        overlay = overlays.get(thread_item_id(key))
        if overlay is not None and overlay.parent_id:
            wanted.add(overlay.parent_id)
        elif key in lineage:
            wanted.add(thread_item_id(lineage[key]))
    wanted |= {o.parent_id for o in overlays.values() if o.thread_id is None and o.parent_id}
    return wanted - known


def _thread_keys(ids: Iterable[str]) -> list[int]:
    """The threads behind ``t<id>``; a stored parent is free text, so anything else is skipped."""
    return [int(i[1:]) for i in ids if _THREAD_ID.fullmatch(i)]


async def read_recent(
    db_path: str,
    *,
    cutoff: datetime,
    keep: set[int],
    lineage: Mapping[int, int],
    caches: RecentRowCaches | None = None,
) -> RecentRows:
    """Every row except items finished before *cutoff*, plus the parents of what is kept.

    *keep* are threads to read whatever their rows say: those running now, and those a chat
    platform lists, whose last activity is not in this database.
    """
    params = {
        "cutoff": cutoff.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "keep": json.dumps(sorted(keep)),
    }
    caches = caches or RecentRowCaches()
    async with sqlite_pool.connect_rows(db_path) as db:
        await db.execute("BEGIN")  # both tables as of the same moment
        rows = {r["id"]: r for r in await db.execute_fetchall(_ITEMS, params)}
        overlays = {o.id: o for o in caches.overlays.objects(rows.values()).values()}
        found = await db.execute_fetchall(_CONVERSATIONS, params)
        conversations = {c.thread_key: c for c in caches.conversations.objects(found).values()}

        known = {thread_item_id(k) for k in conversations} | {
            o.id for o in overlays.values() if o.thread_id is None
        }
        # A finished parent of an item still shown stays on the board, so the tree holds.
        while missing := _missing_parents(overlays, {*conversations, *keep}, lineage, known):
            known |= missing
            ids = {"ids": json.dumps(sorted(missing))}
            for r in await db.execute_fetchall(_ITEMS_BY_ID, ids):
                rows[r["id"]], overlays[r["id"]] = r, row_to_item(r)
            keys = {"keys": json.dumps(_thread_keys(missing))}
            for r in await db.execute_fetchall(_CONVERSATIONS_BY_KEY, keys):
                conversations[int(r["thread_key"])] = row_to_conversation(r)
    # In the order a whole-table read gives, so items that rank equal keep their places.
    return RecentRows(
        overlays=sorted(overlays.values(), key=lambda o: rows[o.id]["position"]),
        conversations=[conversations[k] for k in sorted(conversations)],
    )
