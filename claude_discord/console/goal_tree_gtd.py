"""GTD checks of the goal tree's projects (ADR-0043): what a weekly review would ask.

:mod:`goal_tree_check` finds where the notes and the threads disagree. This module adds the
questions a GTD weekly review asks of every project that is still moving, again decided from
the files and the board alone, so the same input always gives the same list:

* ``missing_next`` — a running project with no next action anyone could do now.
* ``missing_outcome`` — a running project that never wrote down when it is done.
* ``stalled`` — a running project with nothing written or done for a long time, by every
  dated trace there is (its status.md date, its log, its threads).
* ``review_outcome`` — every milestone is checked off but the project is still open: is the
  outcome reached?

A rule here only speaks when the files give it grounds, and says why: a project that is paused,
finished, waiting on someone, waiting for a date it names, kept in an outside tracker (GitHub,
Forgejo, Azure DevOps …), or that has a thread moving right now is left alone, and a project
whose dates are unknown is never called stalled. Each finding carries its ``evidence``, and
the report counts what was left alone and why (``suppressed``).

This module is pure: the caller reads the files and the board.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from . import goals as gl

KINDS = ("missing_next", "review_outcome", "stalled", "missing_outcome")

#: No dated trace for this long (status.md date, log, threads) is a stalled project.
STALL_AFTER = timedelta(days=30)
#: A thread that moved this recently means the project is being worked on.
RECENT = timedelta(days=7)
#: Bytes of a log.md read from its end to find its latest dated heading.
LOG_TAIL_BYTES = 200_000

#: ``status:`` values of a project that is over (as :data:`goal_tree_check.CLOSED_STATUSES`).
CLOSED = frozenset(
    {"done", "completed", "complete", "archived", "closed", "stopped", "cancelled", "完了"}
)
#: ``status:`` values of a project the person has put down for now.
PAUSED = frozenset(
    {"paused", "someday", "on-hold", "onhold", "hold", "inactive", "dormant", "休止", "保留"}
)
#: ``status:`` values of a project that waits on someone else.
WAITING = frozenset({"waiting", "blocked", "待ち", "連絡待ち"})

#: Why a project was left alone (keys of the report's ``suppressed`` counts).
WHY_CLOSED = "closed"
WHY_PAUSED = "paused"
WHY_PILLAR = "pillar_paused"
WHY_WAITING = "waiting"
WHY_SCHEDULED = "scheduled"
WHY_EXTERNAL = "external"
WHY_ACTIVE = "active_threads"
WHY_NO_DATE = "no_date"
WHY_NO_RECORD = "no_record"

_NEXT_HEADINGS = (
    "次のアクション",
    "🔥 次に取り組むこと",
    "次に取り組むこと",
    "最優先next action",
    "next actions",
    "next action",
)
_WAITING_HEADINGS = ("連絡待ち", "ブロッカー")
#: A 連絡待ち line's follow-up date, as goodmorning reads it.
_FOLLOW_UP = re.compile(r"📅\s*(\d{4}-\d{2}-\d{2})")
_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
_PLACEHOLDER = re.compile(r"^[\s*_`]*(?:なし|無し|特になし|none|n/?a|—|-|–|（なし|\(none)", re.I)
#: A next action that cannot be done now because it waits on someone or something.
_WAITS = re.compile(r"⏳|待ち|保留|ブロック|blocked|waiting for|on hold", re.I)
#: A table row the person marked finished.
_ROW_DONE = re.compile(r"✅|完了|済み|\bdone\b|~~", re.I)
#: Words that say the project's work is tracked somewhere else.
_TRACKER = re.compile(
    r"github\.com/[^\s)]+/(?:issues|projects|pulls)"
    r"|\bgithub\s*(?:issues?|projects?)\b|\bforgejo\b|dev\.azure\.com|\bazure\s*devops\b"
    r"|\bado\b|\bjira\b|\bbacklog\b|\blinear\b|issues?\s*で管理|issue\s*駆動|で管理(?:する|中)",
    re.I,
)
_OUTCOME_HEADING = re.compile(
    r"ゴール|完了条件|達成条件|成功条件|done[- ]when|definition of done|outcome", re.I
)
_PURPOSE_HEADING = re.compile(r"目的|\bpurpose\b|\bwhy\b", re.I)
_TABLE_SEPARATOR = re.compile(r"^\|?[\s:|-]+\|?$")
_LOG_HEADING = re.compile(r"^#{1,4}\s*(\d{4}-\d{2}-\d{2})", re.M)
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


# -- reading ------------------------------------------------------------------------------------
def _day(value: Any) -> date | None:
    match = _DATE.search(str(value or ""))
    if not match:
        return None
    try:
        return date(int(match[1]), int(match[2]), int(match[3]))
    except ValueError:
        return None


def _sections(text: str, wanted: tuple[str, ...]) -> list[str]:
    """Lines of every ``## heading`` section whose heading is one of *wanted* (lower-cased)."""
    out: list[str] = []
    inside = False
    fence = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            fence = not fence
        if not fence and line.startswith("## "):
            inside = line[3:].strip().lower() in wanted
            continue
        if inside:
            out.append(line)
    return out


def _table_rows(lines: list[str]) -> tuple[int, int]:
    """``(open, waiting)`` rows of the tables in *lines* (a header row and the separator
    don't count; a row marked ✅ / 完了 is done)."""
    open_rows = waiting = 0
    header = True
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            header = True
            continue
        if _TABLE_SEPARATOR.match(stripped):
            continue
        if header:
            header = False
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if not any(cells) or _ROW_DONE.search(stripped):
            continue
        open_rows += 1
        if _WAITS.search(stripped):
            waiting += 1
    return open_rows, waiting


def gtd_meta(
    text: str, entry: dict[str, Any] | None, overview: str | None = None
) -> dict[str, Any]:
    """What the GTD rules read from a project's status.md.

    *entry*: the Workspace entry of the folder (its parsed ``tasks``, ``waiting`` and open
    dated ``milestones``), so a task counts here exactly as the board counts it. Next actions
    written as a table, which the board cannot check off, are counted from *text*.
    *overview*: the folder's overview.md, for :func:`outcome_meta`.
    """
    entry = entry or {}
    tasks = [t for t in entry.get("tasks") or () if not t.get("done")]
    blocked = sum(1 for t in tasks if _WAITS.search(str(t.get("text") or "")))
    section = _sections(text, _NEXT_HEADINGS)
    rows, rows_waiting = _table_rows(section)
    prose = "\n".join(
        line for line in section if not re.match(r"^\s*(?:[-*+]|\d+[.)])\s+\[[ xX]\]", line)
    )
    if not section and not tasks:
        # A tracker-only project may deliberately have no local task section.
        prose = "\n".join(line for line in text.splitlines() if not line.startswith(("- [", "* [")))
    waiting = [w["text"] for w in entry.get("waiting") or () if not _PLACEHOLDER.match(w["text"])]
    follow_ups = [
        d
        for line in _sections(text, _WAITING_HEADINGS)
        if not _PLACEHOLDER.match(_ITEM.sub("", line))
        for m in _FOLLOW_UP.finditer(line)
        if (d := _day(m[1]))
    ]
    dates = [d for m in entry.get("milestones") or () if (d := _day(m.get("date")))]
    return {
        "open": len(tasks) + rows,
        "doable": len(tasks) - blocked + rows - rows_waiting,
        "waiting": len(waiting),
        "external": bool(_TRACKER.search(prose)),
        "scheduled": min(dates + follow_ups).isoformat() if dates or follow_ups else None,
        **outcome_meta(overview),
    }


def criteria(overview: str | None) -> str | None:
    """Use the same readable outcome for diagnostics and for the tree."""
    if not overview:
        return None
    standard = gl.done_criteria(overview)
    if standard:
        return standard
    normalized = "\n".join(
        "## Done when" if line.startswith("## ") and _OUTCOME_HEADING.search(line[3:]) else line
        for line in overview.splitlines()
    )
    return gl.done_criteria(normalized)


def outcome_meta(overview: str | None) -> dict[str, bool]:
    purpose = any(
        line.startswith("## ") and _PURPOSE_HEADING.search(line[3:])
        for line in (overview or "").splitlines()
    )
    return {"outcome": bool(criteria(overview)), "purpose": purpose}


def log_date(data: bytes | None) -> str | None:
    """The latest ``## YYYY-MM-DD`` heading of a log.md, or None. The caller passes its
    first and last :data:`LOG_TAIL_BYTES` (logs grow at either end)."""
    if not data:
        return None
    text = data.decode("utf-8", errors="replace")
    days = [d for m in _LOG_HEADING.finditer(text) if (d := _day(m[1]))]
    return max(days).isoformat() if days else None


# -- deciding -----------------------------------------------------------------------------------
def _stamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _resting(node: dict[str, Any], nodes: dict[str, Any]) -> bool:
    """Whether a pillar above *node* is marked done or paused."""
    seen: set[str] = set()
    up = node.get("parent")
    while up in nodes and up not in seen:
        seen.add(up)
        above = nodes[up]
        if above["kind"] == "pillar" and above.get("state") not in (None, "active"):
            return True
        up = above.get("parent")
    return False


def _last_trace(
    meta: dict[str, Any], members: list[dict[str, Any]]
) -> tuple[date | None, str | None]:
    """The latest dated trace of a project and where it was found."""
    traces: list[tuple[date, str]] = []
    if day := _day(meta.get("updated")):
        traces.append((day, "status"))
    if day := _day(meta.get("logged")):
        traces.append((day, "log"))
    for item in members:
        if item.get("workspace_source") == "heuristic":
            continue
        if stamp := _stamp(item.get("last_activity_at")):
            traces.append((stamp.date(), "thread"))
    if not traces:
        return None, None
    return max(traces)


def judge(
    node: dict[str, Any],
    nodes: dict[str, Any],
    meta: dict[str, Any],
    members: list[dict[str, Any]],
    now: datetime,
) -> tuple[list[dict[str, Any]], list[str]]:
    """The GTD findings of one project node, and the reasons it was left alone."""
    gtd = meta.get("gtd")
    if node["kind"] != "project":
        return [], []
    if gtd is None:
        return [], [WHY_NO_RECORD]
    status = meta.get("status")
    if status in CLOSED:
        return [], [WHY_CLOSED]
    if status in PAUSED:
        return [], [WHY_PAUSED]
    if _resting(node, nodes):
        return [], [WHY_PILLAR]
    today = now.date()
    moving = [
        i
        for i in members
        if i.get("bucket") != "done"
        and (
            i.get("running")
            or i.get("status") in ("running", "waiting", "review", "action")
            or ((s := _stamp(i.get("last_activity_at"))) is not None and now - s <= RECENT)
        )
    ]
    last, source = _last_trace(meta, members)
    table = node.get("milestones") or {}
    scheduled = _day(gtd.get("scheduled"))
    upcoming = scheduled if scheduled is not None and scheduled > today else None
    evidence = {
        "status": status,
        "open_tasks": gtd["open"],
        "doable_tasks": gtd["doable"],
        "waiting": gtd["waiting"],
        "milestones": {"done": table.get("done", 0), "total": table.get("total", 0)},
        "done_when": node.get("done_when"),
        "purpose": bool(gtd.get("purpose")),
        "last_trace": last.isoformat() if last else None,
        "last_source": source,
        "idle_days": (today - last).days if last else None,
        "moving_threads": len(moving),
        "next_date": upcoming.isoformat() if upcoming else None,
    }
    base = {"node": node["id"], "path": node["path"], "evidence": evidence}
    out: list[dict[str, Any]] = []
    why: list[str] = []

    # An outcome review comes first: it may close the project, which settles the rest.
    if table.get("total") and table.get("done") == table.get("total"):
        out.append({"kind": "review_outcome", **base})
    elif not node.get("done_when") and not gtd.get("outcome"):
        out.append({"kind": "missing_outcome", **base})

    holds = _holds(status, gtd, upcoming, moving)
    if gtd["doable"] == 0 and not any(f["kind"] == "review_outcome" for f in out):
        if holds:
            why.append(holds)
        else:
            out.append({"kind": "missing_next", **base})

    if last is None:
        why.append(WHY_NO_DATE)
    elif today - last >= STALL_AFTER:
        if holds:
            why.append(holds)
        else:
            out.append({"kind": "stalled", **base})
    return out, sorted(set(why))


def _holds(
    status: str | None, gtd: dict[str, Any], upcoming: date | None, moving: list[Any]
) -> str | None:
    """Why a project without a doable action, or without recent traces, is not stuck."""
    if moving:
        return WHY_ACTIVE
    if status in WAITING or gtd["waiting"] or (gtd["open"] and gtd["doable"] == 0):
        return WHY_WAITING
    if upcoming is not None:
        return WHY_SCHEDULED
    if gtd["external"]:
        return WHY_EXTERNAL
    return None


__all__ = ["KINDS", "gtd_meta", "judge", "log_date", "outcome_meta"]
