"""Where the notes and the threads disagree, for the goal tree or one subtree (ADR-0043).

A person reads the goal tree (ADR-0042) and finds that the Workspace notes say one thing while
the threads do another: a thread finished long ago but its task is still unchecked, a project
is marked done while a thread is still running in it. This module finds those mismatches that
can be decided from the files and the board alone, without a model, so the same input always
gives the same list. The list is shown as is (``GET /goals/tree/check``) and handed to the
agent a check starts (``POST``), which reads further from there.

Kinds (the client words them in its own language):

* ``task_open_thread_done`` — every thread started from an open task is done.
* ``task_done_thread_open`` — the task is checked but a thread started from it is still open.
* ``status_closed_threads_open`` — the project's ``status:`` says it is over, threads are open.
* ``status_unknown`` — the project's ``status:`` is missing or not a word of the vocabulary
  (:mod:`project_status`); it is read as ``active`` meanwhile.
* ``pillar_closed_threads_open`` — the goals note marks the pillar done or paused, threads under
  it are still running or waiting on the person.
* ``record_stale`` — a thread bound to the folder moved after the date its status.md says it
  was last updated (``updated:`` / ``最終更新:``).
* ``stale_binding`` — open threads bound to a folder that no longer exists (moved or renamed).
* ``archived_binding`` — open threads bound to a project that was archived: may they be finished?
* ``loose_node`` — a folder with no place in the tree.
* ``unknown_goal`` — a folder's ``goal:`` names no pillar.

This module is pure: the caller reads the files and the board.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from ..timestamps import parse_timestamp
from . import goal_tree as gt
from . import project_status as ps

#: How far a thread may move past the status.md date before the record counts as stale.
RECORD_LAG = timedelta(days=2)
#: Most findings returned (and handed to an agent); the counts still cover all of them.
MAX_FINDINGS = 200
#: Most threads listed on one finding.
MAX_THREADS = 5
#: Statuses whose thread no longer moves (someday is parked by the person, not finished).
#: Most questions one decision request asks the person; a longer list goes unanswered.
MAX_QUESTIONS = 5
#: Most of the remaining questions that come due on the same day.
QUESTIONS_PER_DAY = 2

#: How a goal check or refresh asks the person: a few now, the rest over the next days.
ASKING = [
    f"At most {MAX_QUESTIONS} questions go into ONE decision request: the ones that hold up the",
    "most work, each with its choices and the one you recommend. A longer card goes unanswered.",
    "Write every other question into the status.md of the project it belongs to, as one task",
    "for the person under its next actions, with the choices and your recommendation:",
    "  - [ ] 🧑 <question> (<choice A> / <choice B>, recommended: <choice>) 📅YYYY-MM-DD",
    f"Put it below the task that is next now. Date at most {QUESTIONS_PER_DAY} of them per day,",
    "the most urgent first, starting tomorrow: the daily views then bring up a few at a time.",
    "Do not ask again what an open task or an open decision request already asks.",
    "Say in the report how many questions you asked now and how many you scheduled.",
]

_THREAD_DONE = "done"

KINDS = (
    "task_open_thread_done",
    "task_done_thread_open",
    "status_closed_threads_open",
    "status_unknown",
    "pillar_closed_threads_open",
    "record_stale",
    "stale_binding",
    "archived_binding",
    "loose_node",
    "unknown_goal",
)

_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_UPDATED_LINE = re.compile(r"^\**最終更新\**\s*[:：]\s*\**\s*(\d{4}-\d{2}-\d{2})")
_KEY = re.compile(r"^(?P<key>[A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(?P<value>.*?)\s*$")


class CheckError(ValueError):
    """A scope the tree does not have."""


# -- reading a status.md ------------------------------------------------------------------------
def front_values(text: str) -> dict[str, str]:
    """The simple ``key: value`` lines of a leading frontmatter block (lower-cased keys)."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        line = line.rstrip("\r")
        if line in ("---", "..."):
            return out
        match = _KEY.match(line)
        if match:
            out.setdefault(match["key"].lower(), match["value"].strip().strip("'\""))
    return {}  # never closed: not frontmatter


def _day(value: str | None) -> date | None:
    match = _DATE.search(value or "")
    if not match:
        return None
    try:
        return date(int(match[1]), int(match[2]), int(match[3]))
    except ValueError:
        return None


def record_meta(text: str) -> dict[str, Any]:
    """``{"status", "state", "state_note", "updated"}`` of a status.md: its ``status:`` as
    written (lower-cased), the state it reads as (:func:`project_status.read`) and the latest
    stated date.

    The date is the later of the frontmatter ``updated:`` and the body's ``最終更新:`` line;
    both are what a person reads as "when this was last brought up to date".
    """
    front = front_values(text)
    days = [d for d in (_day(front.get("updated")),) if d]
    for line in text.splitlines()[:60]:
        match = _UPDATED_LINE.match(line.strip())
        if match and (found := _day(match[1])):
            days.append(found)
    status = (front.get("status") or "").strip().lower() or None
    read = ps.read(status)
    return {
        "status": status,
        "state": read["state"],
        "state_note": read["note"],
        "updated": max(days).isoformat() if days else None,
    }


# -- the scope ----------------------------------------------------------------------------------
def subtree(tree: dict[str, Any], node: str | None) -> set[str]:
    """Node ids in scope: *node* and everything under it, or every node when None."""
    nodes = tree["nodes"]
    if node is None:
        return set(nodes)
    if node not in nodes:
        raise CheckError("Unknown node")
    seen: set[str] = set()
    stack = [node]
    while stack:
        current = stack.pop()
        if current in seen or current not in nodes:
            continue
        seen.add(current)
        stack.extend(nodes[current]["children"])
    return seen


# -- matching tasks and threads -----------------------------------------------------------------
def _norm(text: Any) -> str:
    return " ".join(str(text or "").split())


def _keys(item: dict[str, Any]) -> set[str]:
    """What a task's text must equal for the thread to be that task's (as the board starts
    one: the task text is the note, its first 200 characters the title)."""
    return {k for k in (_norm(item.get("note")), _norm(item.get("title"))) if k}


def _is_open(item: dict[str, Any]) -> bool:
    return item.get("bucket") != "done"


def _thread(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "title": item.get("title") or item.get("thread_name") or item["id"],
        "status": item.get("status"),
        "last_activity_at": item.get("last_activity_at"),
    }


# -- the checks ---------------------------------------------------------------------------------
def _task_findings(
    node: dict[str, Any], tasks: list[dict[str, Any]], members: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not tasks or not members:
        return []
    # Index the folder once. When a thread has both the full task and its 200-character
    # title, the title alone covers every match for the full text. Index it only once
    # so the two lists we look up below are disjoint.
    positions: dict[str, list[int]] = {}
    opened: dict[str, list[int]] = {}
    unfinished: set[str] = set()
    for pos, member in enumerate(members):
        keys = _keys(member)
        is_open = _is_open(member)
        for key in keys:
            if len(key) > 200 and key[:200] in keys:
                continue
            positions.setdefault(key, []).append(pos)
            if is_open:
                opened.setdefault(key, []).append(pos)
            # A closed thread may have been put aside rather than completed.
            if member.get("status") != _THREAD_DONE:
                unfinished.add(key)

    out = []
    for task in tasks:
        text = _norm(task.get("text"))
        candidates = {text, text[:200]}
        if not task["done"] and candidates & unfinished:
            continue
        index = opened if task["done"] else positions
        groups = [index[key] for key in candidates if key in index]
        if not groups:
            continue
        # Many tasks can share a title. Count all matches but merge only the short
        # prefixes needed to show the first threads in their original board order.
        first = sorted(pos for group in groups for pos in group[:MAX_THREADS])[:MAX_THREADS]
        out.append(
            {
                "kind": "task_done_thread_open" if task["done"] else "task_open_thread_done",
                "node": node["id"],
                "path": node["path"],
                "task": task["text"],
                "line": task["line"],
                "thread_count": sum(map(len, groups)),
                "threads": [members[pos] for pos in first],
            }
        )
    return out


def _folder_findings(
    node: dict[str, Any],
    entry: dict[str, Any] | None,
    meta: dict[str, Any],
    members: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    base = {"node": node["id"], "path": node["path"]}
    if entry is not None:
        out += _task_findings(node, entry.get("tasks") or [], members)
    open_items = [i for i in members if _is_open(i)]
    status = meta.get("status")
    state = meta.get("state") or ps.read(status)["state"]
    if node["kind"] == "project" and state == ps.COMPLETED and open_items:
        out.append(
            {"kind": "status_closed_threads_open", **base, "status": status, "threads": open_items}
        )
    if node["kind"] == "project" and meta.get("state_note") in (ps.UNKNOWN, ps.UNSET):
        out.append({"kind": "status_unknown", **base, "status": status})
    updated = _day(meta.get("updated"))
    if node["kind"] == "project" and updated is not None:
        # A guessed binding (working directory, parent) is too loose to accuse a record.
        moved = [
            (stamp, i)
            for i in members
            if i.get("workspace_source") != "heuristic"
            and (stamp := parse_timestamp(i.get("last_activity_at"))) is not None
        ]
        late = [
            i
            for stamp, i in sorted(moved, key=lambda p: p[0], reverse=True)
            if stamp.date() - updated >= RECORD_LAG
        ]
        if late:
            out.append(
                {"kind": "record_stale", **base, "updated": updated.isoformat(), "threads": late}
            )
    if node["where"] == gt.LOOSE and node["parent"] is None:
        out.append({"kind": "loose_node", **base})
    if node.get("unknown"):
        out.append({"kind": "unknown_goal", **base, "setting": node.get("setting")})
    return out


def find(
    tree: dict[str, Any],
    entries: list[dict[str, Any]],
    meta: dict[str, dict[str, Any]],
    items: list[dict[str, Any]],
    *,
    node: str | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """The mismatches in scope, most actionable first.

    *tree*: :func:`goal_tree.build` with ``stale_paths``. *entries*: Workspace snapshot entries
    (their tasks). *meta*: folder path → :func:`record_meta`. *items*: board items with their
    Workspace binding, done ones included. *exclude*: item ids to leave out (the checks
    themselves, which would otherwise report the folder they run in).
    """
    scope = subtree(tree, node)
    nodes = tree["nodes"]
    known = {n["path"] for n in nodes.values() if n["kind"] != "pillar"}
    by_path = {e["path"]: e for e in entries}
    members: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        if item["id"] in exclude or item.get("archived"):
            continue
        path = gt.entry_of(item.get("workspace_path"), known)
        if path is not None:
            members.setdefault(path, []).append(item)
    findings: list[dict[str, Any]] = []
    for node_id in sorted(scope):
        current = nodes[node_id]
        if current["kind"] == "pillar":
            findings += _pillar_findings(current, nodes, members)
            continue
        if current["where"] == gt.OUT:
            continue
        findings += _folder_findings(
            current,
            by_path.get(current["path"]),
            meta.get(current["path"], {}),
            members.get(current["path"], []),
        )
    findings += _stale_findings(tree, nodes, scope, node)
    order = {k: n for n, k in enumerate(KINDS)}
    findings.sort(key=lambda f: (order[f["kind"]], f.get("path") or "", f.get("line") or 0))
    counts = {k: 0 for k in KINDS}
    for finding in findings:
        counts[finding["kind"]] += 1
        if "threads" in finding:
            listed = finding["threads"]
            finding.setdefault("thread_count", len(listed))
            finding["threads"] = [_thread(i) for i in listed[:MAX_THREADS]]
    return {
        "node": node,
        "title": nodes[node]["title"] if node else None,
        "folders": sorted(nodes[n]["path"] for n in scope if nodes[n]["kind"] != "pillar"),
        "counts": counts,
        "total": len(findings),
        "findings": findings[:MAX_FINDINGS],
        "truncated": len(findings) > MAX_FINDINGS,
    }


def _pillar_findings(
    pillar: dict[str, Any], nodes: dict[str, Any], members: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    """A pillar marked done or paused with work still moving under it."""
    if pillar.get("state") in (None, "active"):
        return []
    under = subtree({"nodes": nodes}, pillar["id"])
    moving = [
        i
        for n in sorted(under)
        if nodes[n]["kind"] != "pillar"
        for i in members.get(nodes[n]["path"], [])
        if i.get("running") or i.get("status") in ("running", "waiting", "review", "action")
    ]
    if not moving:
        return []
    return [
        {
            "kind": "pillar_closed_threads_open",
            "node": pillar["id"],
            "pillar": pillar.get("pillar"),
            "state": pillar.get("state"),
            "threads": moving,
        }
    ]


def _stale_findings(
    tree: dict[str, Any], nodes: dict[str, Any], scope: set[str], node: str | None
) -> list[dict[str, Any]]:
    """Bindings to folders that are gone: all of them for the whole tree; for a subtree, the
    ones that were (or most likely now are) inside one of its folders."""
    folders = [nodes[n]["path"] for n in scope if nodes[n]["kind"] != "pillar"]
    out = []
    for stale in tree.get("stale_paths") or ():
        inside = node is None or any(
            gt.under(stale["path"], f)
            or (stale.get("guess") and gt.under(stale["guess"], f))
            or (stale.get("archive") and gt.under(stale["archive"], f))
            for f in folders
        )
        if not inside:
            continue
        if stale.get("archive"):
            out.append(
                {
                    "kind": "archived_binding",
                    "path": stale["path"],
                    "archive": stale["archive"],
                    "threads": list(stale.get("threads") or ()),
                }
            )
        else:
            out.append(
                {
                    "kind": "stale_binding",
                    "path": stale["path"],
                    "count": stale["count"],
                    "guess": stale.get("guess"),
                }
            )
    return out


# -- what the agent is told ---------------------------------------------------------------------
def brief(report: dict[str, Any], vault_root: str, data_json: str) -> str:
    """The instructions a check thread gets beside its title."""
    where = (
        f"the subtree '{report['title']}' (node {report['node']})"
        if report["node"]
        else "the whole goal tree"
    )
    lines = [
        "[GOAL TREE CHECK]",
        f"You were started from the Console's goal tree to check {where}: where the Workspace",
        "notes (status.md next actions and milestones, overview.md done-when, the goals note's",
        "pillars) disagree with the threads (running, done, waiting on the person, bound to a",
        "folder that no longer exists).",
        f"Vault root: {vault_root} (folder paths below are relative to 02_Contexts/).",
        "",
        "The relay already found the mismatches it can decide without judgement; they are in",
        "the JSON below. Start from them, read the notes and threads they name (GET",
        "$CCDB_API_URL/api/threads/<thread_id>/messages for a thread's conversation), and look",
        "for similar mismatches nearby that a rule cannot see.",
        "",
        "Then:",
        "1. Fix what is obvious and needs no one's judgement: check off a task whose thread",
        "   finished it, bring 現在地 / 最終更新 / log.md up to date from what the threads did.",
        "   Read a file again right before you write it; change only the lines concerned.",
        "2. Do not finish, close or message other threads, and do not change a project's status,",
        "   a pillar, or a folder's goal: key on your own judgement.",
        "   Write only the Markdown notes: no commits or pushes, pull requests, issues or posts.",
        "   The vault is saved by its own sync, the same as for every other agent that edits it.",
        "3. Ask the person about the rest, not one card per finding. An archived_binding is a",
        "   project already put away under _archive/ with threads still open: ask whether they",
        "   may be finished.",
        *[f"   {line}" for line in ASKING],
        "4. End with a short report in the person's language: the notes you changed (path and",
        "   what), the mismatches you left and why, and what you asked.",
        "",
        f"Findings ({report['total']} total{', list truncated' if report['truncated'] else ''}):",
        data_json,
    ]
    return "\n".join(lines)
