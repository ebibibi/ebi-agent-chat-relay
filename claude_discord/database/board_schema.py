"""What a board page may hold (ADR-0048, steps 1 and 2): checked, and copied field by field.

A board is JSON a session, a script or a job supplies. Nothing in it runs. :func:`check_board`
answers a new object with only the fields the Console knows, so what is stored and sent to a
browser has a known shape; a mistake is refused with the place and what to change. A widget type
this version does not know is the one exception: it is kept as a marker without its content and
drawn as "not supported here", so a newer provider does not lose the whole page.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

SCHEMA_VERSION = 1
STATES = ("ready", "setup", "error")
TONES = ("accent", "good", "attention", "bad", "pending", "dim")
LAYOUTS = ("rows", "cards")

#: A Goals board of a workspace with 850 folders and 136 projects is well inside these.
MAX_BOARD_BYTES = 1024 * 1024
MAX_NODES = 2000
MAX_DEPTH = 8
MAX_SECTIONS = 30
MAX_WIDGETS = 50
MAX_CELLS = 12
MAX_DETAILS = 10
MAX_LINKS = 100
MAX_FACETS = 5
MAX_FACET_VALUES = 20
MAX_TALLY_ITEMS = 20
MAX_ID_CHARS = 200
MAX_LABEL_CHARS = 60
MAX_TITLE_CHARS = 200
MAX_LINE_CHARS = 500
MAX_TEXT_CHARS = 10_000
MAX_URL_CHARS = 2000
MAX_ICON_CHARS = 16
MAX_COUNT = 1_000_000_000

_CONSOLE_LINK = re.compile(r"/?(#[a-z0-9]+/\S+)")
_BAD_URL = re.compile(r"[\s\x00-\x1f\x7f\\]")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_WIDGET_TYPE = re.compile(r"[a-z][a-z0-9_-]{0,39}")


class BoardError(ValueError):
    """A board that cannot be stored. The message is written for the caller to act on."""


@dataclass(frozen=True)
class CheckedBoard:
    body: dict[str, Any]
    #: The number shown beside the page in the menu.
    count: int
    warnings: tuple[str, ...]


def check_board(raw: Any) -> CheckedBoard:
    """*raw* as a board with only known fields; raises :class:`BoardError`."""
    return _Checker().board(raw)


class _Checker:
    """One pass over one board: it remembers the ids and facets already seen."""

    def __init__(self) -> None:
        self.nodes: set[str] = set()
        self.facets: dict[str, set[str]] = {}
        self.warnings: list[str] = []

    def board(self, raw: Any) -> CheckedBoard:
        where = "the board"
        fields = _fields(
            raw, where, {"schema", "state", "message", "count", "facets", "sections", "actions"}
        )
        version = fields.get("schema")
        if isinstance(version, bool) or version != SCHEMA_VERSION:
            raise BoardError(f"{where}: schema must be {SCHEMA_VERSION}")
        body: dict[str, Any] = {
            "schema": SCHEMA_VERSION,
            "state": _choice(fields, "state", STATES, where) or "ready",
            **_texts(fields, where, message=MAX_LINE_CHARS),
        }
        count = _number(fields, "count", where) if "count" in fields else 0
        if "count" in fields:
            body["count"] = count
        facets = _list(fields, "facets", MAX_FACETS, where)
        if facets:
            body["facets"] = [self._facet(f, f"facets[{n}]") for n, f in enumerate(facets)]
        self.actions = {}
        for a in _list(fields, "actions", 2000, where):
            item = declaration(a)
            if item["id"] in self.actions:
                raise BoardError("duplicate action")
            self.actions[item["id"]] = item
        if self.actions:
            body["actions"] = list(self.actions.values())
        sections = _list(fields, "sections", MAX_SECTIONS, where, required=True)
        body["sections"] = self._sections(sections, "sections", 1)
        size = len(
            json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode(errors="replace")
        )
        if size > MAX_BOARD_BYTES:
            raise BoardError(f"the board is {size} bytes; at most {MAX_BOARD_BYTES}")
        return CheckedBoard(body, count, tuple(self.warnings))

    def _facet(self, raw: Any, where: str) -> dict[str, Any]:
        fields = _fields(raw, where, {"id", "label", "values", "default"})
        facet_id = _id(fields, where)
        if facet_id in self.facets:
            raise BoardError(f"{where}: the id '{facet_id}' is used twice")
        values = []
        known: set[str] = set()
        for n, value in enumerate(_list(fields, "values", MAX_FACET_VALUES, where, required=True)):
            at = f"{where}.values[{n}]"
            entry = _fields(value, at, {"id", "label", "icon", "tone", "hint"})
            value_id = _id(entry, at)
            if value_id in known:
                raise BoardError(f"{at}: the id '{value_id}' is used twice")
            known.add(value_id)
            values.append(
                {
                    "id": value_id,
                    "label": _text(entry, "label", MAX_LABEL_CHARS, at, required=True),
                    **_texts(entry, at, icon=MAX_ICON_CHARS, hint=MAX_LINE_CHARS),
                    **_tone(entry, at),
                }
            )
        self.facets[facet_id] = known
        facet = {
            "id": facet_id,
            "label": _text(fields, "label", MAX_LABEL_CHARS, where, required=True),
            "values": values,
        }
        if "default" not in fields:
            return facet
        default = _list(fields, "default", MAX_FACET_VALUES, where)
        if not all(isinstance(v, str) and v in known for v in default):
            raise BoardError(f"{where}: default must list ids of its values")
        return {**facet, "default": default}

    def _sections(self, raw: list[Any], where: str, depth: int) -> list[dict[str, Any]]:
        seen: set[str] = set()
        sections = []
        for n, section in enumerate(raw):
            at = f"{where}[{n}]"
            fields = _fields(section, at, {"id", "title", "hint", "fold", "widgets"})
            section_id = _id(fields, at)
            if section_id in seen:
                raise BoardError(f"{at}: the id '{section_id}' is used twice")
            seen.add(section_id)
            widgets = _list(fields, "widgets", MAX_WIDGETS, at, required=True)
            sections.append(
                {
                    "id": section_id,
                    **_texts(fields, at, title=MAX_TITLE_CHARS, hint=MAX_LINE_CHARS),
                    **_flags(fields, at, "fold"),
                    "widgets": self._widgets(widgets, f"{at}.widgets", depth),
                }
            )
        return sections

    def _widgets(self, raw: list[Any], where: str, depth: int) -> list[dict[str, Any]]:
        seen: set[str] = set()
        widgets = []
        for n, widget in enumerate(raw):
            at = f"{where}[{n}]"
            if not isinstance(widget, dict):
                raise BoardError(f"{at} must be a JSON object")
            kind = widget.get("type")
            if not isinstance(kind, str) or not _WIDGET_TYPE.fullmatch(kind):
                raise BoardError(f"{at}: type must name a widget, e.g. 'tree'")
            widget_id = _id(widget, at) if "id" in widget else f"w{n}"
            if widget_id in seen:
                raise BoardError(f"{at}: the id '{widget_id}' is used twice")
            seen.add(widget_id)
            head = {"type": kind, "id": widget_id}
            if kind in ("threads", "decisions", "ask", "form", "buttons"):
                names = {
                    "threads": {"ids", "style"},
                    "decisions": {"ids"},
                    "ask": set(),
                    "form": {"action"},
                    "buttons": {"actions"},
                }[kind]
                _fields(widget, at, {"id", "type", "title"} | names)
                live: dict[str, Any] = {**head, **_texts(widget, at, title=200)}
                if "ids" in names:
                    live["ids"] = thread_ids(widget)
                if kind == "threads":
                    live["style"] = _choice(widget, "style", ("line", "full"), at) or "line"
                if kind == "form":
                    aid = _id({"id": widget.get("action")}, at)
                    if not self.actions.get(aid, {}).get("form"):
                        raise BoardError(f"{at}: expected a declared form action")
                    live["action"] = aid
                if kind == "buttons":
                    live["actions"] = self.refs(widget, at)
                widgets.append(live)
                continue
            draw = {
                "stat": self._stat,
                "tree": self._tree,
                "text": self._markdown,
                "links": self._links,
            }.get(kind)
            if draw is None:
                self.warnings.append(f"{at}: widget type '{kind}' is not supported here")
                widgets.append({**head, "unsupported": True})
            else:
                widgets.append({**head, **draw(widget, at, depth)})
        return widgets

    def refs(self, raw: dict[str, Any], where: str) -> list[str]:
        ids = _list(raw, "actions", 20, where, required=True)
        if not ids or any(not isinstance(i, str) or i not in self.actions for i in ids):
            raise BoardError(f"{where}: expected declared action ids")
        return ids

    def _stat(self, raw: dict[str, Any], where: str, _depth: int) -> dict[str, Any]:
        names = {
            "label",
            "value",
            "target",
            "previous",
            "change",
            "hint",
            "tone",
            "bar",
            "history",
            "threshold",
        }
        fields = _fields(raw, where, {"type", "id"} | names)
        stat: dict[str, Any] = {
            **_value_fields(fields, where, "previous", "change"),
            **_tone(fields, where),
        }
        if "bar" in fields:
            bar = _fields(fields["bar"], f"{where}.bar", {"done", "total"})
            stat["bar"] = _bar(bar, f"{where}.bar")
        if "threshold" in fields:
            stat["threshold"] = _number(fields, "threshold", where)
        if "history" in fields:
            history = []
            for item in _list(fields, "history", 12, where):
                row = _fields(item, where, {"month", "value", "details", "parts"})
                parts = [_number({"v": v}, "v", where) for v in _list(row, "parts", 6, where)]
                history.append(
                    dict(
                        month=_text(row, "month", 7, where, required=True),
                        value=_text(row, "value", 60, where, required=True),
                        details=_text(row, "details", 1000, where),
                        parts=parts,
                    )
                )
            stat["history"] = history
        return stat

    def _markdown(self, raw: dict[str, Any], where: str, _depth: int) -> dict[str, Any]:
        fields = _fields(raw, where, {"type", "id", "title", "text"})
        return {
            **_texts(fields, where, title=MAX_TITLE_CHARS),
            "text": _text(fields, "text", MAX_TEXT_CHARS, where),
        }

    def _links(self, raw: dict[str, Any], where: str, _depth: int) -> dict[str, Any]:
        fields = _fields(raw, where, {"type", "id", "title", "items"})
        items = []
        for n, item in enumerate(_list(fields, "items", MAX_LINKS, where, required=True)):
            at = f"{where}.items[{n}]"
            entry = _fields(item, at, {"label", "url", "hint"})
            items.append(
                {
                    "label": _text(entry, "label", MAX_TITLE_CHARS, at, required=True),
                    "url": _url(entry, at),
                    **_texts(entry, at, hint=MAX_LINE_CHARS),
                }
            )
        return {**_texts(fields, where, title=MAX_TITLE_CHARS), "items": items}

    def _tree(self, raw: dict[str, Any], where: str, depth: int) -> dict[str, Any]:
        fields = _fields(raw, where, {"type", "id", "title", "layout", "empty", "nodes"})
        nodes = _list(fields, "nodes", MAX_NODES, where, required=True)
        return {
            **_texts(fields, where, title=MAX_TITLE_CHARS, empty=MAX_LINE_CHARS),
            "layout": _choice(fields, "layout", LAYOUTS, where) or "rows",
            "nodes": [self._node(n, f"{where}.nodes[{i}]", depth) for i, n in enumerate(nodes)],
        }

    def _node(self, raw: Any, where: str, depth: int) -> dict[str, Any]:
        if depth > MAX_DEPTH:
            raise BoardError(f"{where}: nodes are more than {MAX_DEPTH} levels deep")
        names = {"id", "title", "icon", "tone", "sub", "cells", "detail", "facets"}
        fields = _fields(raw, where, names | {"keep", "open", "children", "actions", "compose"})
        node_id = _id(fields, where)
        if node_id in self.nodes:
            raise BoardError(f"{where}: the node id '{node_id}' is used twice on this board")
        self.nodes.add(node_id)
        if len(self.nodes) > MAX_NODES:
            raise BoardError(f"a board holds at most {MAX_NODES} nodes")
        node: dict[str, Any] = {
            "id": node_id,
            "title": _text(fields, "title", MAX_TITLE_CHARS, where, required=True),
            **_texts(fields, where, icon=MAX_ICON_CHARS, sub=MAX_LINE_CHARS),
            **_tone(fields, where),
            **_flags(fields, where, "keep", "open"),
        }
        if "actions" in fields:
            node["actions"] = self.refs(fields, where)
        if "compose" in fields:
            aid = _id({"id": fields["compose"]}, where)
            if not self.actions.get(aid, {}).get("form"):
                raise BoardError("compose requires a form action")
            node["compose"] = aid
        facets = self._node_facets(fields, where)
        if facets:
            node["facets"] = facets
        # A detail may hold widgets with nodes of their own: they count toward the depth too.
        detail = _list(fields, "detail", MAX_DETAILS, where)
        if detail:
            node["detail"] = self._sections(detail, f"{where}.detail", depth + 1)
        parts = {section["id"] for section in node.get("detail", ())}
        cells = _list(fields, "cells", MAX_CELLS, where)
        if cells:
            node["cells"] = [_cell(c, f"{where}.cells[{n}]", parts) for n, c in enumerate(cells)]
            for cell in node["cells"]:
                if "action" in cell:
                    self.refs({"actions": [cell["action"]]}, where)
        children = _list(fields, "children", MAX_NODES, where)
        if children:
            node["children"] = [
                self._node(c, f"{where}.children[{n}]", depth + 1) for n, c in enumerate(children)
            ]
        return node

    def _node_facets(self, fields: dict[str, Any], where: str) -> dict[str, str]:
        raw = fields.get("facets", {})
        if not isinstance(raw, dict):
            raise BoardError(f"{where}: facets must be an object of facet id to value id")
        for facet_id, value in raw.items():
            if facet_id not in self.facets:
                raise BoardError(f"{where}: the board declares no facet '{facet_id}'")
            if not isinstance(value, str) or value not in self.facets[facet_id]:
                raise BoardError(f"{where}: unknown value for the facet '{facet_id}'")
        return dict(raw)


def _cell(raw: Any, where: str, details: set[str]) -> dict[str, Any]:
    kind = raw.get("type") if isinstance(raw, dict) else None
    if kind == "chip":
        fields = _fields(raw, where, {"type", "text", "tone", "hint", "url", "detail", "action"})
        chip: dict[str, Any] = {
            "type": "chip",
            "text": _text(fields, "text", MAX_LABEL_CHARS, where, required=True),
            **_texts(fields, where, hint=MAX_LINE_CHARS),
            **_tone(fields, where),
        }
        if "action" in fields:
            if "url" in fields or "detail" in fields:
                raise BoardError("a chip takes one target")
            return {**chip, "action": _id({"id": fields["action"]}, where)}
        if "url" in fields and "detail" in fields:
            raise BoardError(f"{where}: a chip has a url or a detail, not both")
        if "url" in fields:
            return {**chip, "url": _url(fields, where)}
        if "detail" in fields:
            if fields["detail"] not in list(details):
                raise BoardError(f"{where}: detail must be the id of a detail section of its node")
            return {**chip, "detail": fields["detail"]}
        return chip
    if kind == "stat":
        fields = _fields(raw, where, {"type", "label", "value", "target", "hint", "tone"})
        return {"type": "stat", **_value_fields(fields, where), **_tone(fields, where)}
    if kind == "bar":
        fields = _fields(raw, where, {"type", "done", "total", "hint"})
        hint = _texts(fields, where, hint=MAX_LINE_CHARS)
        return {"type": "bar", **_bar(fields, where), **hint}
    if kind == "tally":
        fields = _fields(raw, where, {"type", "items"})
        items = []
        for n, item in enumerate(_list(fields, "items", MAX_TALLY_ITEMS, where, required=True)):
            at = f"{where}.items[{n}]"
            entry = _fields(item, at, {"icon", "count", "label"})
            items.append(
                {
                    "icon": _text(entry, "icon", MAX_ICON_CHARS, at, required=True),
                    "count": _number(entry, "count", at),
                    "label": _text(entry, "label", MAX_LABEL_CHARS, at, required=True),
                }
            )
        return {"type": "tally", "items": items}
    raise BoardError(f"{where}: type must be chip, stat, bar or tally")


def _fields(raw: Any, where: str, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise BoardError(f"{where} must be a JSON object")
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise BoardError(f"{where}: unknown fields: {', '.join(unknown)}")
    return raw


def _list(
    fields: dict[str, Any], name: str, limit: int, where: str, *, required: bool = False
) -> list[Any]:
    value = fields.get(name, None if required else [])
    if not isinstance(value, list):
        raise BoardError(f"{where}: {name} must be a list")
    if len(value) > limit:
        raise BoardError(f"{where}: {name} holds at most {limit}")
    return value


def _text(
    fields: dict[str, Any], name: str, limit: int, where: str, *, required: bool = False
) -> str:
    value = fields.get(name, "")
    if not isinstance(value, str):
        raise BoardError(f"{where}: {name} must be a string")
    text = value.strip()
    if required and not text:
        raise BoardError(f"{where}: {name} is required")
    if len(text) > limit:
        raise BoardError(f"{where}: {name} must be at most {limit} characters")
    return text


def _texts(fields: dict[str, Any], where: str, **limits: int) -> dict[str, str]:
    """The optional texts that are there; an empty one is left out."""
    found = {name: _text(fields, name, limit, where) for name, limit in limits.items()}
    return {name: text for name, text in found.items() if text}


def _id(fields: dict[str, Any], where: str) -> str:
    value = fields.get("id")
    if (
        not isinstance(value, str)
        or not value
        or len(value) > MAX_ID_CHARS
        or value != value.strip()
        or _CONTROL.search(value)
    ):
        raise BoardError(
            f"{where}: id must be 1-{MAX_ID_CHARS} characters, without line breaks or outer spaces"
        )
    return value


def _choice(fields: dict[str, Any], name: str, allowed: tuple[str, ...], where: str) -> str | None:
    if name not in fields:
        return None
    if fields[name] not in allowed:
        raise BoardError(f"{where}: {name} must be one of: {', '.join(allowed)}")
    return fields[name]


def _tone(fields: dict[str, Any], where: str) -> dict[str, str]:
    tone = _choice(fields, "tone", TONES, where)
    return {"tone": tone} if tone else {}


def _flags(fields: dict[str, Any], where: str, *names: str) -> dict[str, bool]:
    flags = {}
    for name in names:
        value = fields.get(name, False)
        if not isinstance(value, bool):
            raise BoardError(f"{where}: {name} must be true or false")
        # ``open: false`` differs from not saying: cards open their first level by themselves.
        if name in fields:
            flags[name] = value
    return flags


def _number(fields: dict[str, Any], name: str, where: str) -> int:
    value = fields.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_COUNT:
        raise BoardError(f"{where}: {name} must be a whole number from 0 to {MAX_COUNT}")
    return value


def _bar(fields: dict[str, Any], where: str) -> dict[str, int]:
    return {"done": _number(fields, "done", where), "total": _number(fields, "total", where)}


def _value_fields(fields: dict[str, Any], where: str, *more: str) -> dict[str, str]:
    """``label`` and ``value``, and the optional values beside them; a number becomes its text."""
    shown = {"label": _text(fields, "label", MAX_LABEL_CHARS, where, required=True)}
    for name in ("value", "target", *more):
        value = fields.get(name)
        if value is None and name != "value":
            continue
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise BoardError(f"{where}: {name} must be a string or a number")
        if isinstance(value, float) and not math.isfinite(value):
            raise BoardError(f"{where}: {name} must be a finite number")
        shown[name] = _text({name: str(value)}, name, MAX_LABEL_CHARS, where, required=True)
    return {**shown, **_texts(fields, where, hint=MAX_LINE_CHARS)}


def _url(fields: dict[str, Any], where: str) -> str:
    """An ``http(s)`` address, or a Console link (``#focus/…``) as ``/#focus/…``."""
    value = _text(fields, "url", MAX_URL_CHARS, where, required=True)
    console = _CONSOLE_LINK.fullmatch(value)
    if console and not _BAD_URL.search(value):
        return "/" + console[1]
    try:
        parts = urlsplit(value)
        good = parts.scheme in ("http", "https") and bool(parts.netloc)
    except ValueError:
        good = False
    if not good or _BAD_URL.search(value):
        raise BoardError(f"{where}: url must be an http(s) address or a Console link (/#focus/...)")
    return value


_THREAD_ID = re.compile(r"[1-9][0-9]{0,19}").fullmatch


def thread_ids(raw: dict[str, Any]) -> list[str]:
    ids = _list(raw, "ids", 500, "threads", required=True)
    if any(not isinstance(i, str) or not _THREAD_ID(i) for i in ids):
        raise BoardError("expected decimal thread ids as strings")
    return list(dict.fromkeys(ids))


def declaration(raw: Any) -> dict[str, Any]:
    at = "action"
    a = _fields(
        raw,
        at,
        {
            "id",
            "token",
            "label",
            "tone",
            "confirm",
            "form",
            "kind",
            "prompt",
            "ids",
            "target",
            "submit",
            "require_any",
        },
    )
    kind = _choice(a, "kind", ("queue", "start", "finish", "thread", "note", "node"), at) or "queue"
    out: dict[str, Any] = {
        "id": _id(a, at),
        "kind": kind,
        "label": _text(a, "label", 100, at, required=True),
        "token": _text(a, "token", 256, at, required=True),
        **_texts(a, at, confirm=500),
        **_tone(a, at),
    }
    if kind == "finish":
        out["ids"] = thread_ids(a)
        if not 1 <= len(out["ids"]) <= 20:
            raise BoardError("finish takes 1 to 20 threads")
    elif kind == "start":
        out["prompt"] = _text(a, "prompt", 4000, at, required=True)
    elif kind != "queue":
        out["target"] = target(a, kind)
    if "form" in a:
        if kind != "queue":
            raise BoardError("only queued actions take form values")
        form = [form_field(f) for f in _list(a, "form", 20, at)]
        if not form or len({f["id"] for f in form}) != len(form):
            raise BoardError("expected distinct form fields")
        out["form"] = form
        out.update(_texts(a, at, submit=100, require_any=200))
    if set(a) - out.keys():
        raise BoardError("unexpected arguments for action")
    return out


def target(a: dict[str, Any], kind: str) -> str:
    value = _id({"id": a.get("target")}, "target")
    if kind == "thread":
        thread_ids({"ids": [value]})
    if kind == "note" and (
        value.startswith("/")
        or "\\" in value
        or ".." in value.split("/")
        or not value.endswith(".md")
    ):
        raise BoardError("expected a vault-relative markdown note")
    return value


def form_field(raw: Any) -> dict[str, Any]:
    f = _fields(raw, "field", {"id", "label", "type", "options", "required", "initial", "goal_ids"})
    kind = _choice(
        f,
        "type",
        ("text", "multiline", "date", "time", "datetime", "number", "choice", "search", "files"),
        "field",
    )
    if not kind:
        raise BoardError("missing field type")
    out: dict[str, Any] = {
        "id": _id(f, "field"),
        "label": _text(f, "label", 100, "field", required=True),
        "type": kind,
        **_flags(f, "field", "required"),
    }
    if "initial" in f and kind != "files":
        out["initial"] = _text(f, "initial", MAX_TEXT_CHARS, "field")
    if kind in ("choice", "search"):
        opts = _list(f, "options", 1000, "field", required=True)
        if not opts:
            raise BoardError("empty options")
        out["options"] = [_id({"id": i}, "option") for i in opts]
    elif "options" in f:
        raise BoardError("unexpected options")
    if "goal_ids" in f:
        ids = _list(f, "goal_ids", 1000, "field")
        if (
            kind != "choice"
            or len(ids) != len(out["options"])
            or not all(isinstance(i, str) and re.fullmatch(r"g[0-9a-f]{8}", i) for i in ids)
        ):
            raise BoardError("invalid goal choices")
        out["goal_ids"] = ids
    return out
