"""The goal computations as they were before they were indexed and kept (#2533).

Straight copies of the slow versions. The tests run them beside the current ones on generated
data: whatever the current ones do to be fast, the answers must stay equal.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from claude_discord.console.goal_tree_check import _is_open
from claude_discord.console.goals import (
    ACTIVITY_DAYS,
    GOOD_TOUCHED_7,
    PROGRESS_WINDOWS,
    UNPLACED_GROWTH_MIN,
    UNPLACED_WARN_PERCENT,
    _counts,
    _under,
    chosen_goal,
)
from claude_discord.goal_session import is_session_item
from claude_discord.timestamps import parse_timestamp


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split())


def _matches(task: dict[str, Any], item: dict[str, Any]) -> bool:
    text = _norm(task.get("text"))
    if not text:
        return False
    keys = {k for k in (_norm(item.get("note")), _norm(item.get("title"))) if k}
    return text in keys or text[:200] in keys


def task_findings(
    node: dict[str, Any], tasks: list[dict[str, Any]], members: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    out = []
    for task in tasks:
        matched = [i for i in members if _matches(task, i)]
        if not matched:
            continue
        base = {
            "node": node["id"],
            "path": node["path"],
            "task": task["text"],
            "line": task["line"],
        }
        if not task["done"] and all(i.get("status") == "done" for i in matched):
            out.append({"kind": "task_open_thread_done", **base, "threads": matched})
        elif task["done"] and (still := [i for i in matched if _is_open(i)]):
            out.append({"kind": "task_done_thread_open", **base, "threads": still})
    return out


def assign(
    items: list[dict[str, Any]],
    goals: list[dict[str, Any]],
    project_kind: dict[str, str],
) -> dict[str, tuple[str, str]]:
    by_id = {i["id"]: i for i in items}
    known = {g["id"] for g in goals}
    out: dict[str, tuple[str, str]] = {}

    def own(item: dict[str, Any]) -> tuple[str, str] | None:
        choice = chosen_goal(item)
        if choice == "none":
            return ("none", "chosen")
        if choice in known:
            return (f"goal:{choice}", "chosen")
        path = item.get("workspace_path")
        if path:
            for goal in goals:
                if any(_under(path, p) for p in goal["projects"]):
                    return (f"goal:{goal['id']}", "project")
        return None

    def by_context(item: dict[str, Any]) -> tuple[str, str] | None:
        path = item.get("workspace_path")
        if not path:
            return None
        best: tuple[int, str] | None = None
        for goal in goals:
            for context in goal.get("contexts") or ():
                if _under(path, context) and (best is None or len(context) > best[0]):
                    best = (len(context), goal["id"])
        return (f"goal:{best[1]}", "context") if best else None

    def place(item: dict[str, Any], seen: set[str]) -> tuple[str, str]:
        if item["id"] in out:
            return out[item["id"]]
        found = own(item)
        if found is None:
            parent = by_id.get(item.get("parent_id") or "")
            if parent is not None and parent["id"] not in seen:
                where, _ = place(parent, seen | {item["id"]})
                if where != "none":
                    found = (where, "parent")
        if found is None:
            found = by_context(item)
        if found is None:
            path = item.get("workspace_path")
            if path and project_kind.get(path) == "project":
                found = (f"project:{path}", "project")
            else:
                found = ("none", "none")
        out[item["id"]] = found
        return found

    for item in items:
        place(item, set())
    return out


def _within(value: str | None, now: datetime, days: int) -> bool:
    stamp = parse_timestamp(value)
    return stamp is not None and timedelta(0) <= now - stamp <= timedelta(days=days)


def _person_spoke(human_at: dict[str, str] | None, now: datetime) -> Any:
    """``(item, days) → bool``: whether the person worked in the thread within *days*.

    With *human_at* (thread id → the person's last message there, ADR-0039) only a message a
    person wrote counts; without it (attention metering off) any activity does, as before.
    """
    if human_at is None:
        return lambda item, days: _within(item.get("last_activity_at"), now, days)
    return lambda item, days: _within(human_at.get(str(item.get("thread_id") or "")), now, days)


def _progress(
    members: list[dict[str, Any]], now: datetime, human_at: dict[str, str] | None = None
) -> dict[str, Any]:
    """How much the person works on a goal: started, finished, running, waiting, touched.

    ``level`` is ``good`` with GOOD_TOUCHED_7 or more threads the person worked in during the
    last week, ``low`` with any in the last 30 days, else ``none``. Started and finished count
    the threads the person worked in during the last 30 days; ``ai_only_*`` are the threads
    that moved in the window without the person (None when there is no record of the person).
    """
    short, long = PROGRESS_WINDOWS
    counts = _counts(members)
    spoke = _person_spoke(human_at, now)
    mine = [i for i in members if spoke(i, long)]
    touched_7 = sum(1 for i in members if spoke(i, short))
    touched_30 = len(mine)
    level = "good" if touched_7 >= GOOD_TOUCHED_7 else "low" if touched_30 else "none"

    def ai_only(days: int) -> int | None:
        if human_at is None:
            return None
        return sum(
            1
            for i in members
            if _within(i.get("last_activity_at"), now, days) and not spoke(i, days)
        )

    return {
        "started_7": sum(1 for i in mine if _within(i.get("created_at"), now, short)),
        "started_30": sum(1 for i in mine if _within(i.get("created_at"), now, long)),
        "done_30": sum(
            1
            for i in mine
            if i.get("bucket") == "done" and _within(i.get("last_activity_at"), now, long)
        ),
        "running": counts["running"],
        "yours": counts["yours"],
        "touched_7": touched_7,
        "touched_30": touched_30,
        "ai_only_7": ai_only(short),
        "ai_only_30": ai_only(long),
        "level": level,
    }


def focus_rate(
    items: list[dict[str, Any]],
    placed: dict[str, tuple[str, str]],
    now: datetime,
    human_at: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Per window, the share of the person's recent threads that serve a goal (not a project
    alone). Without a record of the person, every thread active in the window counts."""
    spoke = _person_spoke(human_at, now)
    out: dict[str, dict[str, Any]] = {}
    for days in PROGRESS_WINDOWS:
        recent = [i for i in items if spoke(i, days) and not is_session_item(i)]
        linked = sum(1 for i in recent if placed[i["id"]][0].startswith("goal:"))
        total = len(recent)
        out[str(days)] = {
            "days": days,
            "linked": linked,
            "total": total,
            "unlinked": total - linked,
            "percent": linked * 100 // total if total else None,
        }
    return out


def activity(
    items: list[dict[str, Any]],
    goals: list[dict[str, Any]],
    project_kind: dict[str, str],
    now: datetime,
    warn_percent: int = UNPLACED_WARN_PERCENT,
    placed: Any = None,
) -> dict[str, Any]:
    """How many threads started lately, and how many of them no goal and no project holds.

    Counted by when a thread started (last activity moves with every message, so a week could
    not be compared with the one before). A thread bound to a context only is unplaced: a
    context has no definition of done (ADR-0033).
    """
    window = timedelta(days=ACTIVITY_DAYS)
    live_items = [i for i in items if not i.get("archived") and not is_session_item(i)]
    placed = assign(live_items, goals, project_kind)  # Never the caller's.
    counts = {"started": 0, "unplaced": 0, "previous_started": 0, "previous_unplaced": 0}
    for item in live_items:
        start = parse_timestamp(item.get("created_at"))
        if start is None or start > now:
            continue
        age = now - start
        prefix = "" if age <= window else "previous_" if age <= 2 * window else None
        if prefix is None:
            continue
        counts[prefix + "started"] += 1
        if placed[item["id"]][0] == "none":
            counts[prefix + "unplaced"] += 1
    unplaced = counts["unplaced"]
    share = bool(counts["started"]) and unplaced * 100 >= warn_percent * counts["started"]
    growing = unplaced >= UNPLACED_GROWTH_MIN and unplaced > counts["previous_unplaced"]
    return {
        "days": ACTIVITY_DAYS,
        **counts,
        "warn": bool(unplaced) and (share or growing),
        "warn_percent": warn_percent,
    }
