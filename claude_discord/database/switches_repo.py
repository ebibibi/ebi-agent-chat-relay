"""Console switches: on/off settings a script registers and a person flips (ADR-0038).

A group is a named set of boolean switches. Its owner (a script, a scheduled job) registers the
definition over ``PUT /api/switches/{slug}``, a person turns switches on and off in the Console,
and the owner reads the effective value when it runs. Nothing here knows what a switch means:
labels and descriptions are text, and a value is a boolean.

Registering again keeps every value a person set, because owners re-register on every run and a
choice that came back to its default would silently undo the person. A switch that leaves the
definition is dropped together with its value.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from claude_code_core.sqlite_pool import connect as pooled_connect

MAX_GROUPS = 20
MAX_SWITCHES = 50
MAX_TITLE_CHARS = 80
MAX_LABEL_CHARS = 80
MAX_DESCRIPTION_CHARS = 500
MAX_CHANGED_BY_CHARS = 60

_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_GROUP_FIELDS = frozenset({"title", "description", "switches"})
_SWITCH_FIELDS = frozenset({"id", "label", "description", "default"})
_CHANGE_FIELDS = frozenset({"value", "changed_by"})
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS console_switch_groups (
    slug TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS console_switches (
    group_slug TEXT NOT NULL REFERENCES console_switch_groups(slug) ON DELETE CASCADE,
    id TEXT NOT NULL,
    label TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    default_value INTEGER NOT NULL DEFAULT 0,
    position INTEGER NOT NULL DEFAULT 0,
    value INTEGER,
    changed_at TEXT NOT NULL DEFAULT '',
    changed_by TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (group_slug, id)
);
"""


class SwitchError(ValueError):
    """A definition or change that cannot be stored. The message is written for the caller."""


class SwitchNotFoundError(LookupError):
    """The group or switch a request names does not exist."""


@dataclass(frozen=True)
class Switch:
    id: str
    label: str
    description: str
    default: bool
    #: What the owner should act on: the person's choice, else the default.
    value: bool
    #: Whether anyone has set this switch (``value`` may then equal ``default``).
    set: bool
    changed_at: str
    changed_by: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "default": self.default,
            "value": self.value,
            "set": self.set,
            "changed_at": self.changed_at,
            "changed_by": self.changed_by,
        }


@dataclass(frozen=True)
class SwitchGroup:
    slug: str
    title: str
    description: str
    switches: tuple[Switch, ...]
    updated_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "title": self.title,
            "description": self.description,
            "updated_at": self.updated_at,
            "switches": [s.as_dict() for s in self.switches],
        }


def _now() -> str:
    return datetime.now(UTC).strftime(_TIME_FORMAT)


def _object(body: Any, allowed: frozenset[str], what: str = "the body") -> dict[str, Any]:
    if not isinstance(body, dict):
        raise SwitchError(f"{what} must be a JSON object")
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise SwitchError(f"unknown fields: {', '.join(unknown)}")
    return body


def _text(body: dict[str, Any], field: str, limit: int, *, required: bool = False) -> str:
    value = body.get(field, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise SwitchError(f"{field} must be a string")
    text = value.strip()
    if required and not text:
        raise SwitchError(f"{field} is required")
    if len(text) > limit:
        raise SwitchError(f"{field} must be at most {limit} characters")
    return text


def check_slug(slug: str) -> str:
    if not _SLUG.fullmatch(slug):
        raise SwitchError("slug must be lowercase letters, digits and hyphens (at most 40)")
    return slug


def check_id(switch_id: object) -> str:
    if not isinstance(switch_id, str) or not _ID.fullmatch(switch_id):
        raise SwitchError("id must be 1-64 letters, digits, '_', '.', ':' or '-'")
    return switch_id


def _definitions(raw: Any) -> list[tuple[str, str, str, bool]]:
    """``(id, label, description, default)`` for each switch, in the order given."""
    if not isinstance(raw, list) or not raw:
        raise SwitchError("switches must be a non-empty list")
    if len(raw) > MAX_SWITCHES:
        raise SwitchError(f"at most {MAX_SWITCHES} switches per group")
    seen: set[str] = set()
    result = []
    for entry in raw:
        fields = _object(entry, _SWITCH_FIELDS, "each switch")
        switch_id = check_id(fields.get("id"))
        if switch_id in seen:
            raise SwitchError(f"duplicate switch id: {switch_id}")
        seen.add(switch_id)
        default = fields.get("default", False)
        if not isinstance(default, bool):
            raise SwitchError("default must be true or false")
        label = _text(fields, "label", MAX_LABEL_CHARS, required=True)
        description = _text(fields, "description", MAX_DESCRIPTION_CHARS)
        result.append((switch_id, label, description, default))
    return result


def _make_switch(row: tuple[Any, ...]) -> Switch:
    switch_id, label, description, default, value, changed_at, changed_by = row
    return Switch(
        id=switch_id,
        label=label,
        description=description,
        default=bool(default),
        value=bool(default) if value is None else bool(value),
        set=value is not None,
        changed_at=changed_at,
        changed_by=changed_by,
    )


class SwitchRepository:
    """CRUD for switch groups and their switches. One short-lived connection per call."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    async def init_db(self) -> None:
        async with pooled_connect(self._db_path) as db:
            await db.executescript(_SCHEMA)
            await db.commit()

    async def list_groups(self) -> list[SwitchGroup]:
        async with pooled_connect(self._db_path) as db:
            groups = await db.execute_fetchall(
                "SELECT slug, title, description, updated_at FROM console_switch_groups"
                " ORDER BY created_at, slug"
            )
            rows = await db.execute_fetchall(
                "SELECT group_slug, id, label, description, default_value, value, changed_at,"
                " changed_by FROM console_switches ORDER BY group_slug, position"
            )
        by_group: dict[str, list[Switch]] = {}
        for row in rows:
            by_group.setdefault(row[0], []).append(_make_switch(tuple(row[1:])))
        return [
            SwitchGroup(
                slug=slug,
                title=title,
                description=description,
                switches=tuple(by_group.get(slug, [])),
                updated_at=updated_at,
            )
            for slug, title, description, updated_at in groups
        ]

    async def get_group(self, slug: str) -> SwitchGroup:
        check_slug(slug)
        found = next((g for g in await self.list_groups() if g.slug == slug), None)
        if found is None:
            raise SwitchNotFoundError(f"unknown switch group: {slug}")
        return found

    async def put_group(self, slug: str, body: Any) -> SwitchGroup:
        """Create the group or replace its definition, keeping every value a person set."""
        check_slug(slug)
        fields = _object(body, _GROUP_FIELDS)
        title = _text(fields, "title", MAX_TITLE_CHARS, required=True)
        description = _text(fields, "description", MAX_DESCRIPTION_CHARS)
        switches = _definitions(fields.get("switches"))
        now = _now()
        async with pooled_connect(self._db_path) as db:
            exists = await db.execute_fetchall(
                "SELECT 1 FROM console_switch_groups WHERE slug = ?", (slug,)
            )
            if not exists:
                rows = await db.execute_fetchall("SELECT COUNT(*) FROM console_switch_groups")
                if next(iter(rows))[0] >= MAX_GROUPS:
                    raise SwitchError(f"at most {MAX_GROUPS} switch groups")
            await db.execute(
                """
                INSERT INTO console_switch_groups (slug, title, description, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    title = excluded.title, description = excluded.description,
                    updated_at = excluded.updated_at
                """,
                (slug, title, description, now, now),
            )
            ids = [s[0] for s in switches]
            marks = ", ".join("?" for _ in ids)
            await db.execute(
                f"DELETE FROM console_switches WHERE group_slug = ? AND id NOT IN ({marks})",  # noqa: S608
                (slug, *ids),
            )
            for position, (switch_id, label, text, default) in enumerate(switches):
                await db.execute(
                    """
                    INSERT INTO console_switches
                        (group_slug, id, label, description, default_value, position)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(group_slug, id) DO UPDATE SET
                        label = excluded.label, description = excluded.description,
                        default_value = excluded.default_value, position = excluded.position
                    """,
                    (slug, switch_id, label, text, int(default), position),
                )
            await db.commit()
        return await self.get_group(slug)

    async def set_value(
        self, slug: str, switch_id: str, body: Any, *, changed_by: str = ""
    ) -> Switch:
        """Turn one switch on or off. *changed_by*, when given, overrides the body's."""
        check_slug(slug)
        check_id(switch_id)
        fields = _object(body, _CHANGE_FIELDS)
        value = fields.get("value")
        if not isinstance(value, bool):
            raise SwitchError("value must be true or false")
        who = changed_by or _text(fields, "changed_by", MAX_CHANGED_BY_CHARS) or "api"
        who = who[:MAX_CHANGED_BY_CHARS]
        async with pooled_connect(self._db_path) as db:
            cursor = await db.execute(
                "UPDATE console_switches SET value = ?, changed_at = ?, changed_by = ?"
                " WHERE group_slug = ? AND id = ?",
                (int(value), _now(), who, slug, switch_id),
            )
            await db.commit()
        if cursor.rowcount == 0:
            raise SwitchNotFoundError(f"unknown switch: {slug}/{switch_id}")
        group = await self.get_group(slug)
        return next(s for s in group.switches if s.id == switch_id)

    async def delete_group(self, slug: str) -> None:
        check_slug(slug)
        async with pooled_connect(self._db_path) as db:
            # Explicit: SQLite ignores ON DELETE CASCADE unless each connection turns it on.
            await db.execute("DELETE FROM console_switches WHERE group_slug = ?", (slug,))
            cursor = await db.execute("DELETE FROM console_switch_groups WHERE slug = ?", (slug,))
            await db.commit()
        if cursor.rowcount == 0:
            raise SwitchNotFoundError(f"unknown switch group: {slug}")
