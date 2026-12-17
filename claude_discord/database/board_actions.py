"""The only authority a push board has is to receive explicit submissions."""

from __future__ import annotations

import json
import math
import secrets
from collections.abc import Callable
from datetime import date, datetime, time
from typing import Any

from claude_code_core.sqlite_pool import connect

from .board_schema import BoardError, _fields, _list, _text, check_board, target
from .pages_repo import PageNotFoundError, PageRepository, now_stamp


class ConflictError(Exception):
    """A stale button or a result already delivered."""


def values_for(
    action: dict[str, Any], raw: Any, files_ok: Callable[[list[Any]], bool]
) -> dict[str, Any]:
    fields = action.get("form", [])
    values = _fields(raw, "values", {f["id"] for f in fields})
    for f in fields:
        kind = f["type"]
        v = values.get(f["id"], [] if kind == "files" else "")
        if kind == "files":
            if not isinstance(v, list) or not files_ok(v):
                raise BoardError("invalid attachments")
        elif not isinstance(v, str) or len(v) > 10000:
            raise BoardError("invalid field value")
        if not v or (isinstance(v, str) and not v.strip()):
            if f.get("required"):
                raise BoardError("missing required field")
            continue
        if isinstance(v, list):
            continue
        if "options" in f and v not in f["options"]:
            raise BoardError("unknown option")
        try:
            if kind == "date":
                date.fromisoformat(v)
            elif kind == "time":
                time.fromisoformat(v)
            elif kind == "datetime":
                if "T" not in v:
                    raise ValueError
                datetime.fromisoformat(v)
            elif kind == "number" and not math.isfinite(float(v)):
                raise ValueError
        except ValueError as exc:
            raise BoardError(f"invalid {kind}") from exc
    if action.get("require_any") and not any(
        v.strip() if isinstance(v, str) else v for v in values.values()
    ):
        raise BoardError(action["require_any"])
    return values


def effects_for(raw: Any, actions: dict[str, Any]) -> list[dict[str, Any]]:
    allowed = {
        "reload": set(),
        "toast": {"text", "undo", "thread"},
        "confirm": {"text", "action"},
        "open": {"kind", "target"},
        "panel": {"widgets"},
    }
    out = []
    for item in _list(_fields(raw, "result", {"effects"}), "effects", 10, "result", required=True):
        kind = item.get("type") if isinstance(item, dict) else None
        if not isinstance(kind, str) or kind not in allowed:
            raise BoardError("unknown effect")
        _fields(item, kind, allowed[kind] | {"type"})
        effect: dict[str, Any] = {"type": kind}
        if kind in ("toast", "confirm"):
            effect["text"] = _text(item, "text", 500, kind, required=True)
            if "thread" in item:
                effect["thread"] = target({"target": item["thread"]}, "thread")
            ref = "action" if kind == "confirm" else "undo"
            if ref in item or kind == "confirm":
                aid = item.get(ref)
                if not isinstance(aid, str) or aid not in actions:
                    raise BoardError("expected a declared follow-up")
                effect[ref] = actions[aid]
        elif kind == "open":
            if item.get("kind") not in ("thread", "node", "note"):
                raise BoardError("invalid destination")
            effect.update(kind=item["kind"], target=target(item, item["kind"]))
        elif kind == "panel":
            panel = check_board(
                {"schema": 1, "sections": [{"id": "panel", "widgets": item.get("widgets")}]}
            )
            effect["widgets"] = panel.body["sections"][0]["widgets"]
        out.append(effect)
    return out


async def submit(
    repo: PageRepository, slug: str, actor: str, raw: Any, files_ok: Callable[[list[Any]], bool]
) -> dict[str, Any]:
    body = _fields(raw, "submission", {"id", "token", "values"})
    key = secrets.token_hex(16)
    async with connect(repo.db_path) as db:
        # Serialize the token check and the insert with board replacement/deletion.
        await db.execute("BEGIN IMMEDIATE")
        rows = list(
            await db.execute_fetchall(
                "SELECT body FROM console_page_boards WHERE page_slug=?", (slug,)
            )
        )
        if not rows:
            raise PageNotFoundError("unknown board")
        actions = json.loads(rows[0][0]).get("actions", [])
        a = next((a for a in actions if a["id"] == body.get("id")), None)
        if not a or a["token"] != body.get("token"):
            raise ConflictError
        values = values_for(a, body.get("values", {}), files_ok)
        queued = a["kind"] == "queue"
        payload = json.dumps({"id": a["id"], "token": a["token"], "values": values})
        await db.execute(
            "INSERT INTO console_board_actions(key,page_slug,actor,payload,"
            "created_at,effects) VALUES(?,?,?,?,?,?)",
            (key, slug, actor, payload, now_stamp(), None if queued else "[]"),
        )
        await db.commit()
    # Built-ins use existing Console endpoints and their own human confirmation.
    return {"key": key} if queued else {"operation": a}


async def pending(repo: PageRepository, slug: str) -> list[dict[str, Any]]:
    async with connect(repo.db_path) as db:
        rows = list(
            await db.execute_fetchall(
                "SELECT key,payload,created_at FROM console_board_actions "
                "WHERE page_slug=? AND effects IS NULL ORDER BY created_at,rowid LIMIT 100",
                (slug,),
            )
        )
    return [
        {"key": key, "created_at": stamp, **json.loads(payload)} for key, payload, stamp in rows
    ]


async def resolve(repo: PageRepository, slug: str, key: str, raw: Any) -> None:
    async with connect(repo.db_path) as db:
        rows = list(
            await db.execute_fetchall(
                "SELECT body FROM console_page_boards WHERE page_slug=?", (slug,)
            )
        )
        if not rows:
            raise PageNotFoundError("unknown board")
        actions = json.loads(rows[0][0]).get("actions", [])
        effects = effects_for(raw, {a["id"]: a for a in actions})
        cur = await db.execute(
            "UPDATE console_board_actions SET effects=? "
            "WHERE page_slug=? AND key=? AND effects IS NULL",
            (json.dumps(effects), slug, key),
        )
        await db.commit()
        if not cur.rowcount:
            raise ConflictError


async def result(repo: PageRepository, slug: str, key: str, actor: str) -> dict[str, Any]:
    async with connect(repo.db_path) as db:
        rows = list(
            await db.execute_fetchall(
                "SELECT effects FROM console_board_actions WHERE page_slug=? AND key=? AND actor=?",
                (slug, key, actor),
            )
        )
    if not rows:
        raise PageNotFoundError("unknown submission")
    return {"effects": json.loads(rows[0][0]) if rows[0][0] else None}
