"""The Workspace tasks each goal can act on, and whether the goal has stalled.

A goal on the Goals screen links Workspace projects and contexts (``goals.py``). Their open
tasks — a project's "次のアクション" lines in status.md, a context's single-actions.md — are
what the person and the agents actually do for the goal, so the screen shows them under the
goal: each one opens, runs with an agent, or jumps to the conversation already working on it.
New tasks are written to one of those same files, so a task made from a goal is tied to the
goal by where it lives, never by a second task list.

Pure functions over the Workspace snapshot and the board's items; ``goals_api`` calls them.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from .goal_focus import checkpoint
from .workspace import due_on

#: Open tasks listed per goal; the count says how many more there are.
MAX_TASKS = 5
#: A thread started from a task carries the task's text as its title, cut at this length.
TITLE_CHARS = 200
#: What a goal links its Workspace files by, in screen order.
LINKS = ("projects", "contexts", "context_projects")
#: Goals are written as ``g`` plus eight hex digits (``goals.goal_id``).
GOAL_ID = re.compile(r"g[0-9a-f]{8}")


def task_role(text: str) -> str:
    """Owner and waiting markers override any permission to run."""
    if "🧑" in text:
        return "owner"
    return "waiting" if "⏳" in text else "ai"


def task_title(text: str) -> str:
    # Workspace.finish matches the title or note exactly. Finishing preparation
    # must leave the original checkbox open.
    prefix = {"owner": "Prepare · ", "waiting": "Status · ", "ai": ""}[task_role(text)]
    return (prefix + text)[:TITLE_CHARS].strip()


def _window(due: date | None, today: date) -> str:
    if due is None or (due - today).days > 7:
        return "later"
    if due < today:
        return "overdue"
    return "today" if due == today else "week"


def _paths(goal: dict[str, Any]) -> list[str]:
    """The goal's Workspace paths in screen order: linked projects, contexts, then the
    projects its contexts brought in. Each once."""
    out: list[str] = []
    for key in LINKS:
        for entry in goal.get(key) or ():
            path = entry.get("path")
            if path and path not in out:
                out.append(path)
    return out


def _threads(items: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    """(workspace path, title) -> id of the open thread started from that task."""
    out: dict[tuple[str, str], str] = {}
    for item in items:
        path = item.get("workspace_path")
        title = str(item.get("title") or "").strip()
        if not path or not title or item.get("bucket") == "done" or item.get("archived"):
            continue
        out.setdefault((str(path), title), str(item["id"]))
    return out


def goal_tasks(
    goal: dict[str, Any],
    entries: dict[str, dict[str, Any]],
    threads: dict[tuple[str, str], str],
    today: date,
    *,
    project: str | None = None,
    limit: int | None = MAX_TASKS,
) -> dict[str, Any]:
    """The goal's open tasks (deadline first, then file order), how many there are, and the
    files a new task for the goal can go to (its linked projects and contexts)."""
    found: list[tuple[tuple[int, str, int], dict[str, Any]]] = []
    for rank, path in enumerate(_paths(goal)):
        entry = entries.get(path)
        if entry is None:
            continue
        for task in entry.get("tasks") or ():
            if task.get("done"):
                continue
            text = str(task.get("text") or "")
            due = due_on(text, today)
            row = {
                "path": path,
                "name": entry.get("name") or path.rsplit("/", 1)[-1],
                "file": entry.get("file"),
                "line": task["line"],
                "text": text,
                "role": task_role(text),
                "window": _window(due, today),
                "due": due.isoformat() if due else None,
                "overdue": bool(due and due < today),
                "revision": entry.get("revision"),
                "thread": threads.get((path, task_title(text))),
            }
            # A deadline sorts first; without one, the goal's own order and the file's.
            key = (0 if due else 1, due.isoformat() if due else "", rank * 100000 + task["line"])
            found.append((key, row))
    found.sort(key=lambda pair: pair[0])
    if project:
        # Keep imminent commitments, then prefer work on the next milestone.
        def relevance(pair):
            row = pair[1]
            due = date.fromisoformat(row["due"]) if row["due"] else None
            if due and 0 <= (due - today).days <= 7:
                return 0
            if due and (due - today).days > 30:
                return 4
            if row["name"] == project:
                return 1 if row["role"] == "owner" else 2
            return 3

        found.sort(key=relevance)
    linked = [p.get("path") for p in goal.get("projects") or ()]
    linked += [c.get("path") for c in goal.get("contexts") or ()]
    targets = [
        {
            "path": path,
            "name": entries[path].get("name") or path,
            "kind": entries[path].get("kind"),
            "revision": entries[path].get("revision"),
        }
        for path in dict.fromkeys(p for p in linked if p)
        if path in entries
    ]
    return {
        "open": len(found),
        "list": [row for _, row in found[:limit]],
        "targets": targets,
    }


def next_step(goal: dict[str, Any], entries: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The first open task, in file order, of the first linked project that has one (ADR-0039).

    Only the projects the goal links by name: a project's status.md "次のアクション" is the
    one line that says what comes next. None when no linked project has an open task.
    """
    for project in goal.get("projects") or ():
        path = project.get("path")
        entry = entries.get(path) if path else None
        if entry is None or entry.get("kind") not in (None, "project"):
            continue
        open_tasks = [t for t in entry.get("tasks") or () if not t.get("done")]
        if not open_tasks:
            continue
        first = min(open_tasks, key=lambda t: t.get("line") or 0)
        return {
            "path": path,
            "name": entry.get("name") or str(path).rsplit("/", 1)[-1],
            "text": str(first.get("text") or "")[:TITLE_CHARS],
            "line": first.get("line"),
        }
    return None


def stalled(goal: dict[str, Any]) -> bool:
    """An active goal nobody is working on: no thread in 30 days, or its threads quiet."""
    if goal.get("state") != "active":
        return False
    level = (goal.get("progress") or {}).get("level")
    return level == "none" or bool(goal.get("quiet"))


def attach(
    goals: list[dict[str, Any]],
    entries: list[dict[str, Any]],
    items: list[dict[str, Any]],
    today: date,
) -> None:
    """Set ``tasks``, ``next_step`` and ``stalled`` on every goal of the screen (in place:
    the screen is the caller's own fresh dict)."""
    by_path = {str(e["path"]): e for e in entries if e.get("path")}
    threads = _threads(items)
    for goal in goals:
        goal["tasks"] = goal_tasks(
            goal, by_path, threads, today, project=checkpoint(goal).get("project"), limit=None
        )
        goal["next_step"] = next_step(goal, by_path)
        goal["stalled"] = stalled(goal)


def goal_tag(value: Any) -> list[str]:
    """``["goal:<id>"]`` for a well-formed goal id, else no tag (never a person's text)."""
    return [f"goal:{value}"] if isinstance(value, str) and GOAL_ID.fullmatch(value) else []
