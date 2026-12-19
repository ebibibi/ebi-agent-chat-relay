"""The goal tree (ADR-0042, preview): the Workspace folder tree, with optional pillars on top.

Every node has one parent. A folder's parent is its folder parent unless the folder's own file
(``AGENTS.md`` for a context, ``status.md`` for a project) says otherwise in one frontmatter key:

* ``goal: top`` — at the top of the tree;
* ``goal: <pillar id>`` — under that pillar (a heading of the goals note);
* ``goal: none`` — out of the tree, together with every folder that follows it.

Pillars nest by heading depth (``###`` first, ``####`` under the heading above it …). The old
projects line of a pillar (ADR-0034) still makes the folders it names its children, unless the
folder's own key says otherwise.

This module is pure: the caller reads the files and the board; nothing here touches the disk.
The whole view is off unless ``CCDB_CONSOLE_GOAL_TREE`` is set (:func:`enabled`).
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any

from . import goals as gl
from . import project_status as ps

SWITCH_ENV = "CCDB_CONSOLE_GOAL_TREE"

KEY = "goal"
TOP = "top"
NONE = "none"
#: What a pillar id may look like (the title hashes of ADR-0029 fit too).
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
_ID_LINE = re.compile(r"^[-*+]\s+(?:\*\*)?ID(?:\*\*)?\s*[:：]\s*`?(?P<id>[^`\s]+)`?\s*$")
_HEADING = re.compile(r"^(?P<marks>#{3,6})\s+(?P<text>.+?)\s*#*\s*$")
_KEY_LINE = re.compile(r"^goal\s*:\s*(?P<value>.*?)\s*$")

ROOT = "root"
#: Where a node's parent chain ends.
IN_TREE = "tree"
OUT = "out"
LOOSE = "loose"

#: Why a node has the parent it has.
BY_KEY = "frontmatter"
BY_NOTE = "note"
BY_FOLDER = "folder"
BY_HEADING = "heading"


class TreeError(ValueError):
    """A goal value or a file the tree cannot use."""


def enabled() -> bool:
    """Whether this deployment previews the goal tree (off unless the operator turns it on)."""
    return os.environ.get(SWITCH_ENV, "").strip().lower() in ("1", "true", "yes", "on")


# -- frontmatter ------------------------------------------------------------------------------
def _front(lines: list[str]) -> tuple[int, int] | None:
    """``(first, closing)`` line numbers of a leading frontmatter block, or None."""
    if not lines or lines[0].rstrip("\r") != "---":
        return None
    for number in range(1, len(lines)):
        if lines[number].rstrip("\r") in ("---", "..."):
            return 0, number
    return None


def clean_value(value: Any) -> str:
    """A value a person may write: ``top``, ``none`` or a pillar id."""
    if not isinstance(value, str):
        raise TreeError("goal must be text")
    text = value.strip()
    if text.lower() in (TOP, NONE):
        return text.lower()
    if not _ID.match(text):
        raise TreeError("goal must be top, none or a goal id (letters, digits, - and _)")
    return text


def goal_value(text: str) -> str | None:
    """The folder's ``goal:`` value, or None when it has none (follow the folder parent)."""
    lines = text.split("\n")
    span = _front(lines)
    if span is None:
        return None
    for line in lines[span[0] + 1 : span[1]]:
        match = _KEY_LINE.match(line.rstrip("\r"))
        if match:
            value = match["value"].strip().strip("'\"").strip()
            if not value:
                return None
            return value.lower() if value.lower() in (TOP, NONE) else value
    return None


def with_goal_value(text: str, value: str | None) -> str:
    """*text* with its ``goal:`` line set to *value* (None removes it); nothing else changes.

    A frontmatter block is added when the file has none; a block left empty by removing the
    key is removed with it.
    """
    lines = text.split("\n")
    eol = "\r" if lines and lines[0].endswith("\r") else ""
    span = _front(lines)
    if span is None:
        if value is None:
            return text
        return f"---{eol}\n{KEY}: {value}{eol}\n---{eol}\n" + text
    first, closing = span
    found = next(
        (n for n in range(first + 1, closing) if _KEY_LINE.match(lines[n].rstrip("\r"))), None
    )
    out = list(lines)
    if value is None:
        if found is None:
            return text
        del out[found]
        if closing - 1 == first + 1:  # the key was the block's only line
            del out[first : first + 2]
        return "\n".join(out)
    line = f"{KEY}: {value}{eol}"
    if found is None:
        out.insert(closing, line)
    else:
        out[found] = line
    return "\n".join(out)


# -- pillars ----------------------------------------------------------------------------------
def parse_pillars(text: str, sections: tuple[str, ...] = gl.SECTIONS) -> list[dict[str, Any]]:
    """The pillars of the goals note, in note order, each with its parent pillar's id.

    Headings ``###`` to ``######`` inside the goals section are pillars; a deeper one sits
    under the nearest heading above it that is shallower. The fields are read as goals.py
    reads a goal (done-when, due, metrics, focus, projects line); the id is the pillar's
    ``ID`` line, else the title hash of ADR-0029.
    """
    parsed = gl.structure(text, sections)
    lines = parsed.lines
    start, end = parsed.section
    heads: list[tuple[int, int, str]] = []  # (line, level, heading text)
    fence = False
    for number in range(start, end):
        line = lines[number]
        if line.startswith("```"):
            fence = not fence
        if fence:
            continue
        match = _HEADING.match(line)
        if match:
            heads.append((number, len(match["marks"]), match["text"]))
    out: list[dict[str, Any]] = []
    stack: list[tuple[int, str]] = []  # (level, id)
    for index, (number, level, heading) in enumerate(heads):
        stop = heads[index + 1][0] if index + 1 < len(heads) else end
        view = list(lines)
        view[number] = "### " + heading
        goal = gl._goal(gl.Parsed(lines=view, section=parsed.section), gl.Block(number, stop))
        legacy = goal["id"]
        own = next(
            (
                m["id"]
                for line in lines[number + 1 : stop]
                if (m := _ID_LINE.match(line.strip())) and _ID.match(m["id"])
            ),
            None,
        )
        goal["id"] = own or legacy
        goal["aliases"] = [legacy] if own and own != legacy else []
        goal["depth"] = level - 3
        while stack and stack[-1][0] >= level:
            stack.pop()
        goal["parent"] = stack[-1][1] if stack else None
        stack.append((level, goal["id"]))
        out.append(goal)
    return out


# -- the tree ---------------------------------------------------------------------------------
def folder_parent(path: str, known: set[str]) -> str | None:
    """The nearest Workspace entry above *path*, or None at the top of 02_Contexts."""
    parts = PurePosixPath(path).parts
    for n in range(len(parts) - 1, 0, -1):
        candidate = "/".join(parts[:n])
        if candidate in known:
            return candidate
    return None


def entry_of(path: str | None, known: set[str]) -> str | None:
    """The Workspace entry *path* is, or sits in; None when no entry holds it."""
    if not path:
        return None
    if path in known:
        return path
    return folder_parent(path, known)


def _pid(pillar_id: str) -> str:
    return f"p:{pillar_id}"


def _fid(path: str) -> str:
    return f"f:{path}"


def _parents(
    pillars: list[dict[str, Any]], folders: list[dict[str, Any]]
) -> tuple[dict[str, str | None], dict[str, str], dict[str, str | None], dict[str, str]]:
    """Per node: its parent (node id, ROOT, OUT or None for "no parent yet"), why, and the
    parent it would have without its own key; plus pillar id/alias → node id."""
    ids: dict[str, str] = {}
    for pillar in pillars:
        ids.setdefault(pillar["id"], _pid(pillar["id"]))
        for alias in pillar.get("aliases") or ():
            ids.setdefault(alias, _pid(pillar["id"]))
    known = {f["path"] for f in folders}
    by_note: dict[str, str] = {}
    for pillar in pillars:
        for path in pillar.get("linked") or ():
            if path in known:
                by_note.setdefault(path, _pid(pillar["id"]))
    # A note link only matters where it disagrees with the folders: a folder whose ancestor is
    # already under the same pillar (by its key or the note) stays under that ancestor.
    settings = {f["path"]: f.get("setting") for f in folders}
    for path in list(by_note):
        up = folder_parent(path, known)
        while up is not None:
            pillar = ids.get(settings.get(up) or "") or by_note.get(up)
            if settings.get(up) or up in by_note:
                if pillar == by_note[path]:
                    del by_note[path]
                break
            up = folder_parent(up, known)
    any_top = bool(pillars) or any(f.get("setting") == TOP for f in folders)
    parent: dict[str, str | None] = {}
    why: dict[str, str] = {}
    fallback: dict[str, str | None] = {}
    for pillar in pillars:
        node = _pid(pillar["id"])
        parent[node] = _pid(pillar["parent"]) if pillar.get("parent") else ROOT
        why[node] = BY_HEADING
    for folder in folders:
        node = _fid(folder["path"])
        up = folder_parent(folder["path"], known)
        if folder["path"] in by_note:
            default: str | None = by_note[folder["path"]]
        elif up is not None:
            default = _fid(up)
        else:
            default = None if any_top else ROOT
        fallback[node] = default
        setting = folder.get("setting")
        if setting == TOP:
            parent[node], why[node] = ROOT, BY_KEY
        elif setting == NONE:
            parent[node], why[node] = OUT, BY_KEY
        elif setting:
            parent[node], why[node] = ids.get(setting), BY_KEY
        else:
            parent[node] = default
            why[node] = BY_NOTE if folder["path"] in by_note else BY_FOLDER
    return parent, why, fallback, ids


def _ends(parent: dict[str, str | None]) -> dict[str, tuple[str, str]]:
    """Per node: where its parent chain ends (IN_TREE, OUT or LOOSE) and the node it ends at."""
    out: dict[str, tuple[str, str]] = {}
    for start in parent:
        seen: list[str] = []
        node = start
        result: tuple[str, str] | None = None
        while result is None:
            if node in out:
                result = out[node]
                break
            seen.append(node)
            up = parent.get(node)
            if up == ROOT:
                result = (IN_TREE, node)
            elif up == OUT:
                result = (OUT, node)
            elif up is None or up not in parent or up in seen:
                result = (LOOSE, node)
            else:
                node = up
        for visited in seen:
            out[visited] = result
    return out


def place_items(
    items: list[dict[str, Any]], ids: dict[str, str], known: set[str]
) -> dict[str, str | None]:
    """item id → node id (None: no place; ``"out"``: a person kept it out of every goal).

    A person's ``goal:<id>`` tag wins, then the item's Workspace binding (the nearest entry),
    then its parent thread's place.
    """
    by_id = {i["id"]: i for i in items}
    out: dict[str, str | None] = {}

    def own(item: dict[str, Any]) -> str | None:
        choice = gl.chosen_goal(item)
        if choice == NONE:
            return OUT
        if choice and choice in ids:
            return ids[choice]
        path = entry_of(item.get("workspace_path"), known)
        return _fid(path) if path else None

    def place(item: dict[str, Any], seen: set[str]) -> str | None:
        if item["id"] in out:
            return out[item["id"]]
        found = own(item)
        if found is None:
            up = by_id.get(item.get("parent_id") or "")
            if up is not None and up["id"] not in seen:
                found = place(up, seen | {item["id"]})
        out[item["id"]] = found
        return found

    for item in items:
        place(item, set())
    return out


def _sort_key(node: dict[str, Any]) -> tuple[int, int, int, str]:
    live = node["counts"]
    return (
        0 if node["kind"] == "pillar" else 1,
        -(live["running"] + live["yours"]),
        -live["open"],
        node["title"],
    )


def build(
    pillars: list[dict[str, Any]],
    folders: list[dict[str, Any]],
    items: list[dict[str, Any]],
    *,
    now: datetime,
    human_at: dict[str, str] | None = None,
) -> dict[str, Any]:
    """The screen's data: every node, the top nodes, the folders waiting for a parent.

    *folders*: ``path``, ``kind`` (context / project), ``name``, ``setting`` (the ``goal:``
    value or None), ``file`` (vault path of the file holding the key), ``revision`` and, for
    projects, ``done_when``, ``milestones``, ``next``. *pillars*: :func:`parse_pillars` with
    ``linked`` (the folder paths their projects line names). *items*: board items, bound.
    *human_at*: thread id → the person's last message there (ADR-0039), for the numbers
    :func:`measure` adds; without it every thread's activity counts.
    """
    parent, why, fallback, ids = _parents(pillars, folders)
    ends = _ends(parent)
    known = {f["path"] for f in folders}
    nodes: dict[str, dict[str, Any]] = {}
    for pillar in pillars:
        node = _pid(pillar["id"])
        nodes[node] = {
            "id": node,
            "kind": "pillar",
            "pillar": pillar["id"],
            "title": pillar["title"],
            "number": pillar.get("number") or "",
            "state": pillar.get("state", gl.STATE_ACTIVE),
            "done_when": pillar.get("done_when"),
            "due": pillar.get("due"),
            "due_note": pillar.get("due_note"),
            "focus": pillar.get("focus"),
            "metrics": pillar.get("metrics") or [],
            "line": pillar.get("line"),
        }
    for folder in folders:
        node = _fid(folder["path"])
        nodes[node] = {
            "id": node,
            "kind": folder["kind"],
            "path": folder["path"],
            "title": folder.get("name") or folder["path"].rsplit("/", 1)[-1],
            "setting": folder.get("setting"),
            "unknown": bool(folder.get("setting"))
            and folder["setting"] not in (TOP, NONE)
            and folder["setting"] not in ids,
            "default": fallback.get(node),
            "file": folder.get("file"),
            "revision": folder.get("revision"),
            "done_when": folder.get("done_when"),
            "milestones": folder.get("milestones"),
            "next": folder.get("next"),
        }
        if folder["kind"] == "project":
            record = folder.get("record") or {}
            read = ps.read(record.get("status"))
            nodes[node]["status"] = read["state"]
            nodes[node]["status_raw"] = read["raw"]
            nodes[node]["status_note"] = read["note"]
    for node_id, node in nodes.items():
        up = parent.get(node_id)
        node["parent"] = up if up in nodes else None
        node["why"] = why.get(node_id)
        node["where"] = ends[node_id][0]
        node["children"] = []
        node["items"] = []
        node["counts"] = {"running": 0, "yours": 0, "open": 0, "done": 0}

    placed = place_items(items, ids, known)
    stale = 0
    unbound: list[str] = []
    for item in items:
        if not gl.live(item, now):
            continue
        where = placed.get(item["id"])
        if where in nodes:
            nodes[where]["items"].append(item["id"])
            counts = gl._counts([item])
            up: str | None = where
            seen: set[str] = set()
            while up in nodes and up not in seen:
                seen.add(up)
                for key, value in counts.items():
                    nodes[up]["counts"][key] += value
                up = nodes[up]["parent"]
        elif where is None:
            path = item.get("workspace_path")
            if path and entry_of(path, known) is None:
                stale += 1
            unbound.append(item["id"])
    for node_id, node in nodes.items():
        if node["parent"] in nodes:
            nodes[node["parent"]]["children"].append(node_id)
    order = {_pid(p["id"]): n for n, p in enumerate(pillars)}
    for node in nodes.values():
        node["children"].sort(key=lambda c: (order.get(c, 1 << 30), *_sort_key(nodes[c])))
    for node_id, node in nodes.items():
        node["follow"] = _followers(node_id, nodes, parent)
        node["statuses"] = statuses(node_id, nodes)
    roots = [n for n, up in parent.items() if up == ROOT and n in nodes]
    roots.sort(key=lambda c: (order.get(c, 1 << 30), *_sort_key(nodes[c])))
    loose = [n for n, node in nodes.items() if node["where"] == LOOSE and node["parent"] is None]
    loose.sort(key=lambda c: _sort_key(nodes[c]))
    focus = measure(nodes, items, placed, now, human_at)
    return {
        "roots": roots,
        "loose": loose,
        "nodes": nodes,
        "pillars": [
            {
                "id": p["id"],
                "title": p["title"],
                "number": p.get("number") or "",
                "depth": p.get("depth", 0),
                "state": p.get("state", gl.STATE_ACTIVE),
            }
            for p in pillars
        ],
        "unbound": unbound,
        "stale": stale,
        "out": sum(1 for n in nodes.values() if n["where"] == OUT),
        "focus_rate": focus,
        "basis": "all" if human_at is None else "human",
    }


# -- how far each goal has come ---------------------------------------------------------------
def _chain(start: str | None, nodes: dict[str, dict[str, Any]]) -> list[str]:
    """*start* and every node above it, nearest first."""
    out: list[str] = []
    node = start
    while node in nodes and node not in out:
        out.append(node)
        node = nodes[node]["parent"]
    return out


def _subtree(node_id: str, nodes: dict[str, dict[str, Any]]) -> list[str]:
    """Every node below *node_id* (not itself), each once."""
    out: list[str] = []
    seen = {node_id}
    stack = list(nodes[node_id]["children"])
    while stack:
        child = stack.pop()
        if child in seen or child not in nodes:
            continue
        seen.add(child)
        out.append(child)
        stack.extend(nodes[child]["children"])
    return out


def statuses(node_id: str, nodes: dict[str, dict[str, Any]]) -> dict[str, int]:
    """How many projects below *node_id* (not itself) are in each state, e.g. a pillar's
    ``{"active": 3, "maintenance": 2, "waiting": 1}``."""
    return ps.tally(
        [
            nodes[n]["status"]
            for n in _subtree(node_id, nodes)
            if nodes[n]["kind"] == "project" and nodes[n].get("status")
        ]
    )


def rollup(node_id: str, nodes: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The milestones of every project under a pillar, added up: done / total, how many
    projects have a table, and the next one by date (undated ones last), with its project."""
    done = total = projects = 0
    upcoming: list[tuple[str, str, str]] = []
    for child in _subtree(node_id, nodes):
        node = nodes[child]
        table = node.get("milestones") if node["kind"] == "project" else None
        if not table or not table.get("total"):
            continue
        projects += 1
        done += int(table.get("done") or 0)
        total += int(table["total"])
        nxt = table.get("next")
        if nxt:
            upcoming.append((nxt.get("date") or "9999-12-31", nxt["name"], node["title"]))
    if not total:
        return None
    upcoming.sort()
    first = upcoming[0] if upcoming else None
    return {
        "done": done,
        "total": total,
        "projects": projects,
        "next": (
            {
                "name": first[1],
                "date": None if first[0] == "9999-12-31" else first[0],
                "project": first[2],
            }
            if first
            else None
        ),
    }


def measure(
    nodes: dict[str, dict[str, Any]],
    items: list[dict[str, Any]],
    placed: dict[str, str | None],
    now: datetime,
    human_at: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Give every pillar node the numbers of the old goals dashboard (ADR-0039) and answer
    the tree's focus rate.

    Each pillar gets ``progress`` (goals.py ``_progress`` over every thread in its subtree,
    finished ones too, the same look-back as the dashboard) and ``rollup`` (its projects'
    milestones added up). The focus rate counts a thread as serving a goal when a pillar is
    above where it is placed.
    """
    members: dict[str, list[dict[str, Any]]] = {
        n: [] for n, v in nodes.items() if v["kind"] == "pillar"
    }
    under_goal: dict[str, tuple[str, str]] = {}
    counted = [i for i in items if not i.get("archived")]
    for item in counted:
        pillars = [n for n in _chain(placed.get(item["id"]), nodes) if n in members]
        for pillar in pillars:
            members[pillar].append(item)
        under_goal[item["id"]] = (f"goal:{pillars[0]}", "tree") if pillars else ("none", "tree")
    for node_id, group in members.items():
        nodes[node_id]["progress"] = gl._progress(group, now, human_at)
        nodes[node_id]["rollup"] = rollup(node_id, nodes)
    return gl.focus_rate(counted, under_goal, now, human_at)


def _followers(node_id: str, nodes: dict[str, dict[str, Any]], parent: dict) -> int:
    """How many folders leave with *node_id* when it is taken out (its subtree's folders)."""
    count = 0
    stack = list(nodes[node_id]["children"])
    seen: set[str] = set()
    while stack:
        child = stack.pop()
        if child in seen:
            continue
        seen.add(child)
        if nodes[child]["kind"] != "pillar":
            count += 1
        stack.extend(nodes[child]["children"])
    return count


# -- bindings to folders that no longer exist --------------------------------------------------
def under(path: str, base: str) -> bool:
    """Whether *path* is *base* or sits inside it."""
    return path == base or path.startswith(base + "/")


def safe_path(value: Any) -> str:
    """A Workspace-relative folder path a thread may be bound to (never absolute, no ``..``)."""
    if not isinstance(value, str) or not value or len(value) > 1000:
        raise TreeError("path must be a Workspace folder")
    if "\\" in value or "\0" in value or value.startswith("/"):
        raise TreeError("path must be a Workspace folder")
    parts = PurePosixPath(value).parts
    if any(p in ("", ".", "..") for p in parts) or PurePosixPath(value).as_posix() != value:
        raise TreeError("path must be a Workspace folder")
    return value


#: The folder the Workspace's archive step moves a finished project into.
ARCHIVE_DIR = "_archive"
#: Most threads listed on one gone folder (the count still covers all of them).
MAX_STALE_THREADS = 50


def archive_candidates(path: str) -> list[str]:
    """Where *path* would sit had it been archived: ``<parent>/_archive/<name>`` first, then
    an ``_archive`` higher up holding the rest of the path or only the folder's name."""
    parts = path.split("/")
    name = parts[-1]
    out: list[str] = []
    for cut in range(len(parts) - 1, -1, -1):
        head = parts[:cut]
        for tail in (parts[cut:], [name]):
            candidate = "/".join([*head, ARCHIVE_DIR, *tail])
            if candidate not in out:
                out.append(candidate)
    return out


def archive_of(path: Any, exists: Callable[[str], bool]) -> str | None:
    """The archived copy of the folder *path*, or None. *exists* is only ever asked about a
    Workspace-relative path that passed :func:`safe_path` (no ``..``, never absolute)."""
    try:
        safe_path(path)
    except TreeError:
        return None
    for candidate in archive_candidates(path):
        if exists(candidate):
            return candidate
    return None


def _finished(item: dict[str, Any]) -> bool:
    return item.get("bucket") == "done" or bool(item.get("archived"))


def stale_paths(
    items: list[dict[str, Any]],
    known: set[str],
    archived: Callable[[str], str | None] | None = None,
) -> list[dict[str, Any]]:
    """Bound paths no Workspace entry holds any more, most threads first.

    A binding names an entry; when that folder is gone the thread falls back to the nearest
    entry above it (often the old parent context), which is not where it belonged. Finished
    threads are left out: an old path on them is history, not something to fix.

    Each answer says why the folder is gone. ``archive``: the archived copy *archived* found
    (the project was finished and put away; its threads are to be finished, not moved).
    Otherwise ``guess``: the one entry with the same folder name (a folder moved elsewhere),
    else None. ``threads`` lists the open threads still pointing there.
    """
    members: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        path = item.get("workspace_path")
        if path and path not in known and not _finished(item):
            members.setdefault(path, []).append(item)
    by_name: dict[str, list[str]] = {}
    for path in known:
        by_name.setdefault(path.rsplit("/", 1)[-1], []).append(path)
    out = []
    for path, listed in members.items():
        archive = archived(path) if archived is not None else None
        same = by_name.get(path.rsplit("/", 1)[-1], [])
        guess = same[0] if len(same) == 1 and archive is None else None
        threads = [
            {
                "id": i["id"],
                "title": i.get("title") or i.get("thread_name") or i["id"],
                "status": i.get("status"),
            }
            for i in listed[:MAX_STALE_THREADS]
        ]
        out.append(
            {
                "path": path,
                "count": len(listed),
                "guess": guess,
                "archive": archive,
                "threads": threads,
            }
        )
    out.sort(key=lambda s: (-s["count"], s["path"]))
    return out


def moved(path: str, old: str, new: str, known: set[str]) -> str:
    """Where a binding under *old* goes when *old* is rebound to *new*: the same sub-path under
    *new* when that folder exists, else *new* itself."""
    rest = path[len(old) :]
    candidate = new + rest
    return candidate if rest and candidate in known else new
