"""The ``work_items`` table — what a human adds on top of a thread.

A row either overlays a thread (``thread_id`` set) or stands on its own as a
*capture*: work the human has written down but not yet handed to an agent.
Nothing here duplicates state ccdb already tracks elsewhere. Whose move it is
comes from the thread's outcome marker, whether a turn is running from the
session registry, and who spawned whom from ``thread_lineage``; this table
holds only what no other part of ccdb knows.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

import aiosqlite

from claude_code_core import sqlite_pool
from claude_code_core.row_cache import RowCache

from .. import title_state
from ..timestamps import now_timestamp, precise_timestamp

#: Priorities run from 0 (drop everything) to 3 (whenever). New work is 2.
MIN_PRIORITY = 0
MAX_PRIORITY = 3
DEFAULT_PRIORITY = 2

#: A human's own verdict on an item, overriding what the thread says.
#: ``done`` closes it, ``someday`` parks it, ``open`` clears the verdict.
STATE_OPEN = "open"
STATE_DONE = "done"
STATE_SOMEDAY = "someday"
STATES = (STATE_OPEN, STATE_DONE, STATE_SOMEDAY)

MAX_TITLE_CHARS = 200
MAX_NOTE_CHARS = 4000
MAX_PROJECT_CHARS = 300
#: A place or device the work is bound to: "home", "office", "work laptop".
MAX_PLACE_CHARS = 40
#: A person's own call on whether they can act on an item now, overriding the triage guess.
READINESS_NOW = "now"
READINESS_WAITING = "waiting"
READINESS = (READINESS_NOW, READINESS_WAITING)
#: Labels an item carries ("teams-exporter", "billing"): what a saved view's rule can select.
MAX_TAGS = 20
MAX_TAG_CHARS = 40
_TAG_RE = re.compile(r"^[\w][\w.:/-]*$")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS work_items (
    id TEXT PRIMARY KEY,
    thread_id INTEGER UNIQUE,
    title TEXT,
    note TEXT,
    parent_id TEXT,
    priority INTEGER NOT NULL DEFAULT 2,
    due_at TEXT,
    snoozed_until TEXT,
    project TEXT,
    state TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_work_items_parent ON work_items(parent_id);
"""

#: Fields a client may change. Everything else is owned by the repository.
EDITABLE_FIELDS = (
    "title",
    "note",
    "parent_id",
    "priority",
    "due_at",
    "snoozed_until",
    "project",
    "state",
    "place",
    "readiness",
    "pinned",
    "paused",
    "later",
    "tags",
    "workspace_path",
    "workspace_source",
    "workspace_reason",
)

#: How a Workspace binding was decided, weakest first. A binding is only ever replaced by
#: one at least as strong: a person's choice ("pinned") beats the project the session
#: actually wrote ("recorded"), which beats a guess from the conversation ("inferred"),
#: which beats hints such as the working directory ("heuristic").
WORKSPACE_SOURCES = ("heuristic", "inferred", "recorded", "pinned")
_BAD_SOURCE = f"workspace_source must be one of {', '.join(WORKSPACE_SOURCES)}"


def thread_item_id(thread_id: int) -> str:
    """The stable id of the item that overlays *thread_id*."""
    return f"t{int(thread_id)}"


@dataclass(frozen=True)
class WorkItem:
    """One row of ``work_items``."""

    id: str
    thread_id: int | None
    title: str | None
    note: str | None
    parent_id: str | None
    priority: int
    due_at: str | None
    snoozed_until: str | None
    project: str | None
    state: str
    created_at: str
    updated_at: str
    #: Where the work can only be done, set by a person; None means anywhere.
    place: str | None = None
    #: When a person pinned it as "working on now"; None when it is not pinned.
    pinned_at: str | None = None
    #: When a person paused its run from the console; None when it is not paused.
    paused_at: str | None = None
    #: Relative context/project path in the explicitly configured Ebi Workspace.
    workspace_path: str | None = None
    #: How workspace_path was decided (WORKSPACE_SOURCES); "pinned" with no path means a
    #: person said "no Workspace". None: nothing decided yet, the board guesses on read.
    workspace_source: str | None = None
    #: Short machine-readable why, e.g. "cwd", "parent", "record:log.md", "task".
    workspace_reason: str | None = None
    #: A person's "can do now" / "waiting" (READINESS); None leaves it to the triage guess.
    readiness: str | None = None
    #: When readiness was set; a thread's later activity makes it stale (see triage).
    readiness_at: str | None = None
    #: Labels set by a person or by the integration that created the thread, sorted.
    tags: tuple[str, ...] = ()
    #: Explicit pin order; unranked (new) pins lead the saved order.
    pin_position: int | None = None
    #: When a person pressed Later: last among the secretary's cards until new activity.
    later_at: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "thread_id": str(self.thread_id) if self.thread_id is not None else None,
            "title": self.title,
            "note": self.note,
            "parent_id": self.parent_id,
            "priority": self.priority,
            "due_at": self.due_at,
            "snoozed_until": self.snoozed_until,
            "project": self.project,
            "state": self.state,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "place": self.place,
            "pinned_at": self.pinned_at,
            "pin_position": self.pin_position,
            "paused_at": self.paused_at,
            "later_at": self.later_at,
            "workspace_path": self.workspace_path,
            "workspace_source": self.workspace_source,
            "workspace_reason": self.workspace_reason,
            "readiness": self.readiness,
            "readiness_at": self.readiness_at,
            "tags": list(self.tags),
        }


class WorkItemError(ValueError):
    """A client sent a change the repository refuses."""


def row_to_item(row: aiosqlite.Row) -> WorkItem:
    return WorkItem(
        id=row["id"],
        thread_id=row["thread_id"],
        title=row["title"],
        note=row["note"],
        parent_id=row["parent_id"],
        priority=row["priority"],
        due_at=row["due_at"],
        snoozed_until=row["snoozed_until"],
        project=row["project"],
        state=row["state"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        place=row["place"],
        pinned_at=row["pinned_at"],
        pin_position=row["pin_position"],
        paused_at=row["paused_at"],
        later_at=row["later_at"],
        workspace_path=row["workspace_path"],
        workspace_source=row["workspace_source"],
        workspace_reason=row["workspace_reason"],
        readiness=row["readiness"],
        readiness_at=row["readiness_at"],
        tags=_load_tags(row["tags"]),
    )


def _load_tags(raw: str | None) -> tuple[str, ...]:
    """The stored JSON list; a damaged value reads as no tags rather than breaking the board."""
    if not raw:
        return ()
    try:
        value = json.loads(raw)
    except ValueError:
        return ()
    if not isinstance(value, list):
        return ()
    return tuple(sorted({t for t in value if isinstance(t, str) and t}))


def clean_tags(value: Any) -> tuple[str, ...]:
    """Validate a list of tags and return it trimmed, lower-cased, de-duplicated and sorted.

    A tag is one word a rule can match exactly (``tag:teams-exporter``), so spaces are
    refused rather than silently turned into something the person did not type.
    """
    if value is None:
        return ()
    if not isinstance(value, list):
        raise WorkItemError("tags must be a list of strings")
    tags: set[str] = set()
    for raw in value:
        if not isinstance(raw, str):
            raise WorkItemError("tags must be a list of strings")
        tag = raw.strip().casefold()
        if not tag:
            continue
        if len(tag) > MAX_TAG_CHARS:
            raise WorkItemError(f"a tag must be at most {MAX_TAG_CHARS} characters")
        if not _TAG_RE.match(tag):
            raise WorkItemError(f"invalid tag {tag!r}: use letters, digits and . _ : / -")
        tags.add(tag)
    if len(tags) > MAX_TAGS:
        raise WorkItemError(f"at most {MAX_TAGS} tags")
    return tuple(sorted(tags))


def _optional_text(value: Any, field: str, limit: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise WorkItemError(f"{field} must be a string or null")
    text = value.strip()
    if len(text) > limit:
        raise WorkItemError(f"{field} must be at most {limit} characters")
    return text or None


def _optional_timestamp(value: Any, field: str) -> str | None:
    """Accept an ISO 8601 date or datetime; store it normalised to UTC."""
    text = _optional_text(value, field, 64)
    if text is None:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise WorkItemError(f"{field} must be an ISO 8601 date or datetime") from exc
    if parsed.tzinfo is None:
        # A bare date or naive time is the human's local wall clock; the
        # client sends offsets, so a naive value is treated as UTC.
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_changes(changes: dict[str, Any]) -> dict[str, Any]:
    """Check a client's changes and return them normalised.

    Unknown fields are an error rather than ignored: a typo'd field name that
    silently does nothing is exactly the bug a triage tool must not have.
    """
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise WorkItemError(f"unknown fields: {', '.join(sorted(unknown))}")
    clean: dict[str, Any] = {}
    for field, value in changes.items():
        if field == "priority":
            if isinstance(value, bool) or not isinstance(value, int):
                raise WorkItemError("priority must be an integer")
            if not MIN_PRIORITY <= value <= MAX_PRIORITY:
                raise WorkItemError(f"priority must be {MIN_PRIORITY}..{MAX_PRIORITY}")
            clean[field] = value
        elif field == "state":
            if value not in STATES:
                raise WorkItemError(f"state must be one of {', '.join(STATES)}")
            clean[field] = value
        elif field in ("due_at", "snoozed_until"):
            clean[field] = _optional_timestamp(value, field)
        elif field == "title":
            clean[field] = _optional_text(value, field, MAX_TITLE_CHARS)
        elif field == "note":
            clean[field] = _optional_text(value, field, MAX_NOTE_CHARS)
        elif field == "project":
            clean[field] = _optional_text(value, field, MAX_PROJECT_CHARS)
        elif field == "workspace_path":
            clean[field] = _optional_text(value, field, 1000)
        elif field == "workspace_source":
            if value is not None and value not in WORKSPACE_SOURCES:
                raise WorkItemError(_BAD_SOURCE)
            clean[field] = value
        elif field == "workspace_reason":
            clean[field] = _optional_text(value, field, 200)
        elif field == "place":
            clean[field] = _optional_text(value, field, MAX_PLACE_CHARS)
        elif field == "readiness":
            if value is not None and value not in READINESS:
                raise WorkItemError(f"readiness must be one of {', '.join(READINESS)} or null")
            clean[field] = value
            clean["readiness_at"] = now_timestamp() if value else None
        elif field == "pinned":
            if not isinstance(value, bool):
                raise WorkItemError("pinned must be true or false")
            clean["pinned_at"] = precise_timestamp() if value else None
            clean["pin_position"] = None
        elif field == "paused":
            if not isinstance(value, bool):
                raise WorkItemError("paused must be true or false")
            clean["paused_at"] = now_timestamp() if value else None
        elif field == "later":
            if not isinstance(value, bool):
                raise WorkItemError("later must be true or false")
            clean["later_at"] = precise_timestamp() if value else None
        elif field == "parent_id":
            clean[field] = _optional_text(value, field, 64)
        elif field == "tags":
            clean[field] = clean_tags(value)
    return clean


class WorkItemRepository:
    """CRUD for ``work_items``. One short-lived connection per call."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._rows = RowCache[WorkItem]("id", row_to_item)

    @property
    def db_path(self) -> str:
        return self._db_path

    async def init_db(self) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await db.executescript(_SCHEMA + title_state.SCHEMA)
            have = {row[1] for row in await db.execute_fetchall("PRAGMA table_info(work_items)")}
            if "place" not in have:
                # Added after the first release; existing rows mean "anywhere".
                await db.execute("ALTER TABLE work_items ADD COLUMN place TEXT")
            if "pinned_at" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN pinned_at TEXT")
            if "pin_position" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN pin_position INTEGER")
            if "paused_at" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN paused_at TEXT")
            if "later_at" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN later_at TEXT")
            if "workspace_path" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN workspace_path TEXT")
            if "workspace_source" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN workspace_source TEXT")
                await db.execute("ALTER TABLE work_items ADD COLUMN workspace_reason TEXT")
                # Bindings stored before sources existed came from a picker or a prompt;
                # keep them as decided rather than let a weaker guess replace them.
                await db.execute(
                    "UPDATE work_items SET workspace_source = 'pinned'"
                    " WHERE workspace_path IS NOT NULL"
                )
            if "readiness" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN readiness TEXT")
                await db.execute("ALTER TABLE work_items ADD COLUMN readiness_at TEXT")
            if "tags" not in have:
                await db.execute("ALTER TABLE work_items ADD COLUMN tags TEXT")

    async def list_all(self) -> list[WorkItem]:
        rows = await sqlite_pool.fetch_rows(self._db_path, "SELECT * FROM work_items")
        return list(self._rows.objects(rows).values())

    async def get(self, item_id: str) -> WorkItem | None:
        rows = await sqlite_pool.fetch_rows(
            self._db_path, "SELECT * FROM work_items WHERE id = ?", (item_id,)
        )
        return row_to_item(rows[0]) if rows else None

    async def create_capture(self, changes: dict[str, Any]) -> WorkItem:
        """Write down work that has no thread yet."""
        changes = dict(changes)
        automatic = changes.pop("auto_title", False)
        if not isinstance(automatic, bool):
            raise WorkItemError("auto_title must be a boolean")
        clean = validate_changes(changes)
        if not clean.get("title"):
            raise WorkItemError("title is required")
        now = now_timestamp()
        item = WorkItem(
            id=f"c{uuid.uuid4().hex[:12]}",
            thread_id=None,
            title=clean["title"],
            note=clean.get("note"),
            parent_id=clean.get("parent_id"),
            priority=clean.get("priority", DEFAULT_PRIORITY),
            due_at=clean.get("due_at"),
            snoozed_until=clean.get("snoozed_until"),
            project=clean.get("project"),
            state=clean.get("state", STATE_OPEN),
            created_at=now,
            updated_at=now,
            place=clean.get("place"),
            pinned_at=clean.get("pinned_at"),
            workspace_path=clean.get("workspace_path"),
            workspace_source=clean.get("workspace_source"),
            workspace_reason=clean.get("workspace_reason"),
            tags=clean.get("tags", ()),
        )
        await self._check_parent(item.id, item.parent_id)
        async with sqlite_pool.write(self._db_path) as db:
            await self._upsert(db, item)
            if automatic:
                await db.execute(
                    "INSERT INTO conversation_titles(item,source,original,expected)"
                    " VALUES (?, 'capture', ?, ?)",
                    (item.id, item.title, title_state.body(item.title or "")),
                )
        return item

    async def update(
        self,
        item_id: str,
        changes: dict[str, Any],
        *,
        implicit_parents: dict[str, str] | None = None,
    ) -> WorkItem:
        """Apply *changes* to an item, creating a thread's overlay on first touch.

        *implicit_parents* are parents the item has without an overlay saying
        so (spawn lineage). They take part in the cycle check: a loop through a
        lineage link is still a loop.
        """
        clean = validate_changes(changes)
        current = await self.get(item_id)
        if current is None:
            current = self._blank_thread_item(item_id)
        if "parent_id" in clean:
            await self._check_parent(item_id, clean["parent_id"], implicit_parents)
        updated = replace(current, **clean, updated_at=now_timestamp())
        async with sqlite_pool.write(self._db_path) as db:
            await self._upsert(db, updated, edit_title="title" in clean)
            if "title" in clean:
                await db.execute(
                    "INSERT INTO conversation_titles(item,source,original,expected)"
                    " VALUES (?,'manual','','') ON CONFLICT(item) DO UPDATE"
                    " SET source='manual',recent='[]'",
                    (item_id,),
                )
        return updated

    async def done_at(self, thread_id: int) -> str | None:
        """When a person last finished *thread_id*, or None while it is open."""
        item = await self.get(thread_item_id(thread_id))
        return item.updated_at if item is not None and item.state == STATE_DONE else None

    async def extend_done(self, thread_id: int, done_at: str) -> bool:
        """Let the Done given at *done_at* also cover everything written until now.

        False when the item was reopened or changed since: a newer decision wins.
        """
        async with sqlite_pool.connect(self._db_path) as db:
            cursor = await db.execute(
                "UPDATE work_items SET updated_at = ?"
                " WHERE id = ? AND state = ? AND updated_at = ?",
                (now_timestamp(), thread_item_id(thread_id), STATE_DONE, done_at),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def move_pin(self, item_id: str, target_id: str, placement: str) -> None:
        """Move one pin relative to another under a write lock.

        Relative moves preserve hidden/new pins. Reordering is not activity.
        """
        if placement not in ("before", "after") or item_id == target_id:
            raise WorkItemError("Choose a different pin and placement before or after")
        async with sqlite_pool.connect(self._db_path) as db:
            await db.execute("BEGIN IMMEDIATE")
            rows = await db.execute_fetchall(
                "SELECT id FROM work_items WHERE pinned_at IS NOT NULL"
                " ORDER BY pin_position IS NOT NULL, pin_position, pinned_at DESC, id"
            )
            ids = [row[0] for row in rows]
            if item_id not in ids or target_id not in ids:
                raise WorkItemError("Pin no longer available; refresh and try again")
            ids.remove(item_id)
            index = ids.index(target_id) + (placement == "after")
            ids.insert(index, item_id)
            await db.executemany(
                "UPDATE work_items SET pin_position = ? WHERE id = ?", enumerate(ids)
            )
            await db.commit()

    async def bind_workspace(
        self, item_id: str, path: str | None, source: str, reason: str | None = None
    ) -> WorkItem | None:
        """Record a Workspace binding unless a stronger one is already stored.

        Returns the updated item, or None when the stored binding outranks *source*.
        """
        if source not in WORKSPACE_SOURCES:
            raise WorkItemError(_BAD_SOURCE)
        current = await self.get(item_id)
        if current is not None and current.workspace_source in WORKSPACE_SOURCES:
            rank = WORKSPACE_SOURCES.index
            if rank(current.workspace_source) > rank(source):
                return None
            if (current.workspace_path, current.workspace_source, current.workspace_reason) == (
                path,
                source,
                reason,
            ):
                return current
        return await self.update(
            item_id,
            {"workspace_path": path, "workspace_source": source, "workspace_reason": reason},
        )

    async def unbind_workspace(
        self, item_id: str, *, inherited_by: dict[int, int], pinned: bool = False
    ) -> None:
        """Drop a wrong binding, and the copies its child threads took from it.

        *inherited_by* maps a child thread to its parent. *pinned* records "no Workspace",
        so no later guess files the item again. A child bound on its own evidence stays.
        """
        current = await self.get(item_id)
        if current is None:
            return
        wrong = current.workspace_path
        cleared = {"workspace_path": None, "workspace_source": None, "workspace_reason": None}
        await self.update(item_id, {**cleared, "workspace_source": "pinned" if pinned else None})
        if wrong is None:
            return
        rows = {item.id: item for item in await self.list_all()}
        parents: dict[str, str | None] = {k: v.parent_id for k, v in rows.items()}
        for child, parent in inherited_by.items():
            key = thread_item_id(child)
            parents[key] = parents.get(key) or thread_item_id(parent)
        waiting, seen = [item_id], {item_id}
        while waiting:
            above = waiting.pop()
            for key, parent in parents.items():
                row = rows.get(key)
                if parent != above or key in seen or row is None:
                    continue
                if (row.workspace_path, row.workspace_source, row.workspace_reason) != (
                    wrong,
                    "heuristic",
                    "parent",
                ):
                    continue
                seen.add(key)
                waiting.append(key)
                await self.update(key, cleared)

    async def add_tags(self, item_id: str, tags: list[str]) -> WorkItem:
        """Add *tags* to an item, keeping the ones it has (an integration labelling a thread)."""
        current = await self.get(item_id)
        have = list(current.tags) if current is not None else []
        return await self.update(item_id, {"tags": have + list(tags)})

    async def attach_thread(self, item_id: str, thread_id: int) -> WorkItem:
        """A capture was started as a thread: carry its fields over to the thread.

        The capture row is replaced by the thread's overlay so the item keeps
        its priority, due date and parent under the id every later read uses.
        """
        capture = await self.get(item_id)
        if capture is None:
            raise WorkItemError("unknown item")
        overlay = replace(
            capture,
            id=thread_item_id(thread_id),
            thread_id=thread_id,
            state=STATE_OPEN,
            updated_at=now_timestamp(),
        )
        # One transaction: a crash halfway must not lose the capture.
        async with sqlite_pool.write(self._db_path) as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT w.title, t.source FROM work_items w"
                " LEFT JOIN conversation_titles t ON t.item=w.id WHERE w.id=?",
                (item_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                raise WorkItemError("unknown item")
            if row[1] is not None:
                await db.execute(
                    "UPDATE conversation_titles SET item=?,"
                    " source=CASE WHEN source='capture' THEN 'console' ELSE source END"
                    " WHERE item=?",
                    (overlay.id, item_id),
                )
            # Only a provisional capture delegates display to the live conversation.
            overlay = replace(overlay, title=None if row[1] == "capture" else row[0])
            await db.execute("DELETE FROM work_items WHERE id = ?", (item_id,))
            await db.execute(
                "UPDATE work_items SET parent_id = ? WHERE parent_id = ?", (overlay.id, item_id)
            )
            await self._upsert(db, overlay)
        return overlay

    def _blank_thread_item(self, item_id: str) -> WorkItem:
        if not item_id.startswith("t") or not item_id[1:].isdigit():
            raise WorkItemError("unknown item")
        now = now_timestamp()
        return WorkItem(
            id=item_id,
            thread_id=int(item_id[1:]),
            title=None,
            note=None,
            parent_id=None,
            priority=DEFAULT_PRIORITY,
            due_at=None,
            snoozed_until=None,
            project=None,
            state=STATE_OPEN,
            created_at=now,
            updated_at=now,
        )

    async def _check_parent(
        self,
        item_id: str,
        parent_id: str | None,
        implicit_parents: dict[str, str] | None = None,
    ) -> None:
        """Refuse a parent that would make the tree a loop."""
        if parent_id is None:
            return
        if parent_id == item_id:
            raise WorkItemError("an item cannot be its own parent")
        items = {i.id: i for i in await self.list_all()}
        seen = {item_id}
        cursor: str | None = parent_id
        while cursor is not None:
            if cursor in seen:
                raise WorkItemError("that parent would create a cycle")
            seen.add(cursor)
            parent = items.get(cursor)
            explicit = parent.parent_id if parent else None
            cursor = explicit or (implicit_parents or {}).get(cursor)

    async def _write(self, item: WorkItem) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await self._upsert(db, item, edit_title=False)

    @staticmethod
    async def _upsert(db: aiosqlite.Connection, item: WorkItem, *, edit_title: bool = True) -> None:
        await db.execute(
            "INSERT INTO work_items (id, thread_id, title, note, parent_id, priority, due_at,"
            " snoozed_until, project, state, created_at, updated_at, place, pinned_at,"
            " paused_at, workspace_path, workspace_source, workspace_reason, readiness,"
            " readiness_at, tags, pin_position, later_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET title = CASE WHEN ? THEN excluded.title"
            " ELSE work_items.title END, note = excluded.note,"
            " parent_id = excluded.parent_id, priority = excluded.priority,"
            " due_at = excluded.due_at, snoozed_until = excluded.snoozed_until,"
            " project = excluded.project, state = excluded.state,"
            " updated_at = excluded.updated_at, place = excluded.place,"
            " pin_position = CASE WHEN work_items.pinned_at IS NOT excluded.pinned_at"
            " THEN NULL ELSE work_items.pin_position END,"
            " pinned_at = excluded.pinned_at, paused_at = excluded.paused_at,"
            " workspace_path = excluded.workspace_path,"
            " workspace_source = excluded.workspace_source,"
            " workspace_reason = excluded.workspace_reason,"
            " readiness = excluded.readiness, readiness_at = excluded.readiness_at,"
            " tags = excluded.tags, later_at = excluded.later_at",
            (
                item.id,
                item.thread_id,
                item.title,
                item.note,
                item.parent_id,
                item.priority,
                item.due_at,
                item.snoozed_until,
                item.project,
                item.state,
                item.created_at,
                item.updated_at,
                item.place,
                item.pinned_at,
                item.paused_at,
                item.workspace_path,
                item.workspace_source,
                item.workspace_reason,
                item.readiness,
                item.readiness_at,
                json.dumps(list(item.tags)) if item.tags else None,
                item.pin_position,
                item.later_at,
                edit_title,
            ),
        )
