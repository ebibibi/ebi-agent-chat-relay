"""Which goals need the person now, found by rules alone (ADR-0051).

The Goals screen and the Secretary home show the few goals that stopped moving, went past a
date, or cannot be judged yet, each with one thing that moves it on. Every signal comes from
what is already written (dates, tasks, metrics, conversations): no model is involved, so the
same records always give the same list, and nothing here starts work or edits a goal.

Pure functions: ``goal_attention_view`` words the signals and offers the actions.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from ..timestamps import parse_timestamp
from .goal_focus import checkpoint, day

#: Goals shown at a time. The others wait behind a folded list instead of one long card.
SHOWN = 3
#: "Later" keeps a goal away this long, unless its facts change first.
LATER_DAYS = 7
#: After an action was started from the card, the goal gets this long to move.
STARTED_DAYS = 3
#: A goal whose conversations were all quiet this long has stopped.
QUIET_DAYS = 14

#: Most pressing first. What went past a date the person set comes before what is only
#: missing, and an outdated record before a goal that could be described better.
KINDS = (
    "goal_overdue",
    "milestone_overdue",
    "task_overdue",
    "all_finished",
    "task_finished",
    "focus_idle",
    "idle",
    "not_started",
    "no_next",
    "record_stale",
    "no_done_when",
    "metric_unknown",
    "no_date",
)
RANK = {kind: n for n, kind in enumerate(KINDS)}
OVERDUE = frozenset(KINDS[:3])
STOPPED = frozenset(("focus_idle", "idle", "no_next", "all_finished", "not_started"))
#: Signals whose details move with everyday work: only their presence counts as a fact.
_VOLATILE = frozenset(("record_stale",))


def signal(kind: str, fact: str = "", **details: Any) -> dict[str, Any]:
    return {"kind": kind, "fact": fact, **details}


def _ordered(signals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(signals, key=lambda s: RANK[s["kind"]])


def _moving(items: Iterable[dict[str, Any]]) -> bool:
    """Someone has the next move already: an agent is working or the person was asked."""
    return any(
        i.get("bucket") != "done"
        and (i.get("running") or i.get("status") in ("running", "waiting", "review", "action"))
        for i in items
    )


def _quiet_days(items: Iterable[dict[str, Any]], today: date) -> int | None:
    """Days since any of these conversations moved, or None when none ever did."""
    seen = [s for i in items if (s := parse_timestamp(i.get("last_activity_at")))]
    return (today - max(seen).astimezone().date()).days if seen else None


# -- a goal in the goals note -------------------------------------------------------------------
def note_goal(
    goal: dict[str, Any],
    today: date,
    *,
    items: Iterable[dict[str, Any]] = (),
    findings: Iterable[dict[str, Any]] = (),
    measured: bool = False,
) -> list[dict[str, Any]]:
    """The signals of one goal of the dashboard, most pressing first.

    *goal* carries what ``goal_tasks.attach`` adds. *items* are the board items linked to it,
    *findings* the mismatches (``goal_tree_check``) inside its part of the tree, and
    *measured* says whether results are recorded for it outside the note.
    """
    if goal.get("state") != "active":
        return []
    out: list[dict[str, Any]] = []
    due = day(goal.get("due"))
    if due and due < today:
        out.append(signal("goal_overdue", str(due), days=(today - due).days, date=str(due)))
    step = checkpoint(goal)
    end = day(step.get("date"))
    if end and end < today:
        name = " · ".join(str(step[k]) for k in ("project", "name") if step.get(k))
        out.append(
            signal(
                "milestone_overdue",
                f"{end} {name}",
                days=(today - end).days,
                date=str(end),
                name=name,
            )
        )
    tasks = goal.get("tasks") or {"open": 0, "list": []}
    late = [t for t in tasks["list"] if t.get("overdue")]
    if late:
        first = min(late, key=lambda t: t["due"])
        fact = f"{first['due']} {first['text']}"
        out.append(
            signal("task_overdue", fact, task=first, count=len(late), name=first["text"])
            | {"date": first["due"], "days": (today - date.fromisoformat(first["due"])).days}
        )
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        by_kind.setdefault(finding["kind"], []).append(finding)
    if finished := by_kind.get("task_open_thread_done"):
        first = finished[0]
        out.append(
            signal("task_finished", first["task"], finding=first, count=len(finished))
            | {"name": first["task"]}
        )
    if stale := by_kind.get("record_stale"):
        out.append(signal("record_stale", count=len(stale), name=stale[0]["path"]))
    items = list(items)
    if not _moving(items):
        quiet = _quiet_days(items, today)
        # The dashboard's "stalled" counts what the person typed. Work started with one tap
        # and finished by an agent moved the goal too, so it has not stopped.
        if goal.get("stalled") and (quiet is None or quiet >= QUIET_DAYS):
            focus = goal.get("focus")
            out.append(signal("focus_idle" if focus else "idle", focus or "", name=focus or ""))
        elif not tasks["open"]:
            out.append(signal("no_next"))
    if not goal.get("done_when"):
        out.append(signal("no_done_when"))
    unknown = [m["text"] for m in goal.get("metrics") or () if "?" in m["text"]]
    if unknown and not measured:
        out.append(signal("metric_unknown", unknown[0], name=unknown[0]))
    if not due and not end:
        out.append(signal("no_date"))
    return _ordered(out)


# -- a goal kept by the Console alone -----------------------------------------------------------
def conversations(key: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The conversations started from a Console goal, newest activity first."""
    tag = "target:" + key
    own = [i for i in items if tag in (i.get("tags") or ()) and i.get("thread_id")]
    return sorted(own, key=lambda i: str(i.get("last_activity_at") or ""), reverse=True)


def with_children(own: list[dict[str, Any]], items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*own* and every conversation started below them."""
    known = {i["id"] for i in own}
    below: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        if item.get("parent_id"):
            below.setdefault(item["parent_id"], []).append(item)
    out = list(own)
    for item in out:  # grows while it is read
        for child in below.get(item["id"], ()):
            if child["id"] not in known:
                known.add(child["id"])
                out.append(child)
    return out


def console_goal(
    key: str, row: dict[str, Any], items: list[dict[str, Any]], today: date
) -> list[dict[str, Any]]:
    """The signals of a Console goal: its own fields and the conversations started from it."""
    if row.get("complete"):
        return []
    out: list[dict[str, Any]] = []
    due = day(row.get("due"))
    if due and due < today:
        out.append(signal("goal_overdue", str(due), days=(today - due).days, date=str(due)))
    own = conversations(key, items)
    still = [i for i in own if i.get("bucket") != "done"]
    family = with_children(own, items)
    if not own:
        out.append(signal("not_started"))
    elif not _moving(family):
        if not still:
            out.append(signal("all_finished", str(len(own)), count=len(own)))
        else:
            quiet = _quiet_days(family, today)
            if quiet is not None and quiet >= QUIET_DAYS:
                out.append(
                    signal("idle", str(still[0]["id"]), days=quiet, thread=str(still[0]["id"]))
                )
    return _ordered(out)


# -- choosing what to show ----------------------------------------------------------------------
def facts(signals: list[dict[str, Any]]) -> str:
    """What "Later" was said about. A day passing changes nothing; a new date, task, metric or
    conversation does, and brings the goal back."""
    rows = [[s["kind"], "" if s["kind"] in _VOLATILE else s["fact"]] for s in signals]
    return json.dumps(rows, ensure_ascii=False)


def put_off(later: dict[str, Any], key: str, now: str, today: date) -> bool:
    entry = later.get(key)
    until = day(entry.get("until")) if isinstance(entry, dict) else None
    return bool(entry and until and until > today and entry.get("facts") == now)


def with_later(
    later: dict[str, Any], key: str, now: str, today: date, days: int = LATER_DAYS
) -> dict[str, Any]:
    """*later* with one goal put off, and entries that ran out dropped."""
    kept = {
        k: v
        for k, v in later.items()
        if isinstance(v, dict) and (until := day(v.get("until"))) and until > today
    }
    return {**kept, key: {"facts": now, "until": str(today + timedelta(days=days))}}


def choose(rows: list[dict[str, Any]], later: dict[str, Any], today: date) -> list[dict[str, Any]]:
    """The goals that need the person, most pressing first, without those put off.

    Each row is ``{"key", "title", "focus", "signals", ...}``; ``facts`` is added. Goals in
    focus come before others with the same signal, then the note's own order decides.
    """
    found = []
    for row in rows:
        if not row["signals"]:
            continue
        now = facts(row["signals"])
        if not put_off(later, row["key"], now, today):
            found.append({**row, "facts": now})
    return sorted(found, key=lambda r: (RANK[r["signals"][0]["kind"]], not r.get("focus")))
