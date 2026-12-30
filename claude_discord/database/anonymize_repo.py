"""Stored anonymization choices (ADR-0056): scopes, conversations and protected sessions.

Three small tables in the session database:

- ``anonymize_scopes`` — what a person chose for a context or project (no row: inherit);
- ``anonymize_items`` — the value of one conversation, once it is settled. The key is the
  Console item id: ``t<thread>`` for a conversation, the capture's own id before it starts;
- ``anonymize_sessions`` — CLI sessions that ran anonymized, so a fork or resume of one
  elsewhere is recognised.
"""

from __future__ import annotations

from dataclasses import dataclass

from claude_code_core import sqlite_pool

from ..timestamps import now_timestamp

_SCHEMA = """
CREATE TABLE IF NOT EXISTS anonymize_scopes (
    path TEXT PRIMARY KEY,
    value INTEGER NOT NULL,
    changed_by TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS anonymize_items (
    item_id TEXT PRIMARY KEY,
    value INTEGER NOT NULL,
    source TEXT NOT NULL,
    path TEXT,
    late INTEGER NOT NULL DEFAULT 0,
    namespace TEXT,
    changed_by TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS anonymize_sessions (
    session_id TEXT PRIMARY KEY,
    namespace TEXT,
    updated_at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class ItemValue:
    """The settled value of one conversation (or of a capture not started yet)."""

    on: bool
    #: Why: one of the ``SOURCE_*`` names in ``anonymize_policy``.
    source: str
    #: The context or project that decided it, when one did.
    path: str | None = None
    #: Text had already been sent without anonymization when it was turned on.
    late: bool = False
    #: Which alias table it uses. Set once, at the first anonymized turn, and never changed.
    namespace: str | None = None


class AnonymizeRepository:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init_db(self) -> None:
        await sqlite_pool.apply_schema(self.db_path, _SCHEMA)

    async def scopes(self) -> dict[str, bool]:
        rows = await sqlite_pool.fetch_tuples(
            self.db_path, "SELECT path, value FROM anonymize_scopes"
        )
        return {path: bool(value) for path, value in rows}

    async def set_scope(self, path: str, value: bool | None, changed_by: str) -> None:
        """Choose On or Off for *path*; None removes the choice (inherit)."""
        if value is None:
            await sqlite_pool.execute_write(
                self.db_path, "DELETE FROM anonymize_scopes WHERE path = ?", (path,)
            )
            return
        await sqlite_pool.execute_write(
            self.db_path,
            "INSERT INTO anonymize_scopes (path, value, changed_by, updated_at)"
            " VALUES (?, ?, ?, ?) ON CONFLICT(path) DO UPDATE SET value = excluded.value,"
            " changed_by = excluded.changed_by, updated_at = excluded.updated_at",
            (path, int(value), changed_by, now_timestamp()),
        )

    async def items(self) -> dict[str, ItemValue]:
        rows = await sqlite_pool.fetch_tuples(
            self.db_path,
            "SELECT item_id, value, source, path, late, namespace FROM anonymize_items",
        )
        return {r[0]: ItemValue(bool(r[1]), r[2], r[3], bool(r[4]), r[5]) for r in rows}

    async def set_item(self, item_id: str, value: ItemValue, changed_by: str = "") -> None:
        await sqlite_pool.execute_write(
            self.db_path,
            "INSERT INTO anonymize_items"
            " (item_id, value, source, path, late, changed_by, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(item_id) DO UPDATE SET"
            " value = excluded.value, source = excluded.source, path = excluded.path,"
            " late = excluded.late, changed_by = excluded.changed_by,"
            " updated_at = excluded.updated_at",
            (
                item_id,
                int(value.on),
                value.source,
                value.path,
                int(value.late),
                changed_by,
                now_timestamp(),
            ),
        )

    async def set_namespace(self, item_id: str, namespace: str) -> None:
        """Fix the alias table of a conversation; one that is already fixed is kept."""
        await sqlite_pool.execute_write(
            self.db_path,
            "UPDATE anonymize_items SET namespace = ? WHERE item_id = ? AND namespace IS NULL",
            (namespace, item_id),
        )

    async def note_session(self, session_id: str, namespace: str | None) -> None:
        await sqlite_pool.execute_write(
            self.db_path,
            "INSERT OR IGNORE INTO anonymize_sessions (session_id, namespace, updated_at)"
            " VALUES (?, ?, ?)",
            (session_id, namespace, now_timestamp()),
        )

    async def session(self, session_id: str) -> tuple[str | None] | None:
        """``(namespace,)`` of a session that ran anonymized, else None."""
        rows = await sqlite_pool.fetch_tuples(
            self.db_path,
            "SELECT namespace FROM anonymize_sessions WHERE session_id = ?",
            (session_id,),
        )
        return (rows[0][0],) if rows else None
