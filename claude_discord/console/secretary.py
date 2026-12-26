"""Secretary mode: the board narrowed to what a person must decide now (ADR-0024).

The classic Console lists agent threads; a person juggling dozens of them opens
each one that waits on them and re-reads it to learn what is being asked. This
module turns the board into the person's unit instead — decisions — built from the
**decision requests** the asking agents wrote themselves (:mod:`..decision_request`):

* ``decide`` — cards for questions (❓) and tasks (📋), ranked like Focus;
* ``review`` — cards for deliverables to look at (👀);
* ``unexplained`` — items waiting on the person whose agent wrote no request. They are
  listed apart, by title only: v1 summarised them with a cheap model, and a summary of a
  thread's last message (a usage footer, a CI notice) explained nothing;
* ``working`` — what agents are doing, one line each; no progress text;
* ``done_today`` — finished today, including completion candidates to confirm;
* ``candidates`` — completion candidates (🏁), one card each, newest first (#1828);
* ``idle`` — threads whose agent stopped without a marker and without a request, most recent
  first, within :data:`IDLE_DAYS` (#1828). A child's stop is its parent's to handle.

``unexplained``, ``candidates`` and ``idle`` are drawn as one-tap cards (continue / complete /
later / hold); the last agent message they quote is read by the browser for the cards it shows,
so the board stays a pure function. An item put on hold is snoozed: it leaves all three until it
wakes.

**Later** only changes the order (#2407): the card goes to the end of its own list, in the order
pressed, and still waits on the person. **Hold** is what takes a card out of the lists.

A request shows while it stands: until it is answered on its card, replaced by the same key,
closed by its agent or its thread is finished. It keeps showing while its thread is running: an
answer to one of several cards starts a turn, and the other questions still stand (#1503). A reply
typed in the thread or a bare marker directly closes nothing: a thread may ask several things
at once (#1438). Background reconciliation may close an individual card when a later human
answer is confirmed; the person can also dismiss a card without replying.

The cards are sent whole, not only the first few: a family's situation panel shows the same
cards for its own threads (situation.js), so the Console reads one list for both screens.

Like :mod:`.guide`, it reads only what it is given and asks no model, so every poll costs
nothing and gives the same answer twice.

:class:`SecretaryEventRepository` keeps the trial's metrics: which threads were
opened, in which mode, and which answers were sent from a card. Metadata only.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from aiohttp import web

from claude_code_core import sqlite_pool

from ..decision_request import material_state
from ..timestamps import format_timestamp, parse_timestamp
from .guide import DUE_SOON, reasons
from .http_helpers import error_response as _error

if TYPE_CHECKING:
    from .server import ConsoleServer

MAX_CARDS = 100
MAX_UNEXPLAINED = 20
MAX_WORKING = 20
MAX_DONE = 20
#: One-tap cards (candidates, stopped threads) sent per kind; the rest are counted.
MAX_QUICK = 20
#: A stopped thread older than this is no longer on the person's mind.
IDLE_DAYS = 14

#: The markers a request rides on.
_MARKED_STATUSES = frozenset({"waiting", "review", "action"})
#: Statuses where the next move is the person's, request or not.
_PERSON_STATUSES = _MARKED_STATUSES | {"error"}
_FINISHED_STATUSES = frozenset({"done", "candidate"})


def _order(item: Mapping[str, Any]) -> tuple[Any, ...]:
    """Focus's order, a person's own threads before delegated ones."""
    return (
        bool(item.get("parent_id")),
        -int(item.get("focus") or 0),
        item.get("due_at") or "9999",
        item.get("last_activity_at") or "",
    )


#: Agent time an answer unblocks from which a card counts as high leverage.
LEVERAGE_MINUTES = 60

# Ranking tiers (ADR-0041): what the person finishes fastest for the most agent work first.
_TIER_AUTH = 0  # a sign-in wait: seconds for the person, then an agent resumes at once
_TIER_DUE = 1  # overdue or due within DUE_SOON
_TIER_LEVERAGE = 2  # an answer unblocks at least LEVERAGE_MINUTES of agent work
_TIER_REST = 3  # Focus's order, as before


def _rank(
    request: Mapping[str, Any], item: Mapping[str, Any], *, now: datetime
) -> tuple[tuple[Any, ...], dict[str, Any]]:
    """The sort key of a standing request and the facts behind it, shown on the card.

    A request without ``due_at`` or ``unblocks`` keeps Focus's order (the last tier), so
    requests written before ADR-0041 rank as they did.
    """
    card = request.get("card") or {}
    raw = card.get("unblocks")
    unblocks: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
    auth = unblocks.get("kind") == "auth"
    minutes = unblocks.get("ai_minutes")
    minutes = minutes if isinstance(minutes, int) and not isinstance(minutes, bool) else None
    due = parse_timestamp(card.get("due_at")) or parse_timestamp(item.get("due_at"))
    overdue = bool(item.get("overdue")) or (due is not None and due < now)
    due_soon = not overdue and due is not None and due - now < DUE_SOON
    leverage = (minutes or 0) >= LEVERAGE_MINUTES
    due_key = due.timestamp() if due is not None else float("inf")
    if auth:
        key: tuple[Any, ...] = (_TIER_AUTH, due_key, -(minutes or 0))
    elif overdue or due_soon:
        key = (_TIER_DUE, due_key, -(minutes or 0))
    elif leverage:
        key = (_TIER_LEVERAGE, -(minutes or 0), due_key)
    else:
        key = (_TIER_REST,)
    facts = {
        "auth": auth,
        "due_at": due.isoformat() if due is not None else None,
        "overdue": overdue,
        "due_soon": due_soon,
        "ai_minutes": minutes,
        "leverage": leverage,
    }
    return (*key, _order(item), request["id"]), facts


def _card_reasons(item: Mapping[str, Any], facts: Mapping[str, Any], *, now: datetime) -> list[str]:
    """Why the card ranks where it does, most compelling first (codes the client words)."""
    out = ["auth"] if facts["auth"] else []
    if facts["overdue"]:
        out.append("overdue")
    elif facts["due_soon"]:
        out.append("due_soon")
    elif facts["due_at"]:
        out.append("due")
    if facts["leverage"]:
        out.append("leverage")
    out.extend(
        r for r in reasons(item, now=now) if r not in out and r not in {"overdue", "due_soon"}
    )
    return out


def _title(item: Mapping[str, Any]) -> str:
    return item.get("title") or item.get("thread_name") or ""


def _stands(request: Mapping[str, Any], item: Mapping[str, Any] | None) -> bool:
    """Whether *request* still asks something of the person (see the module docstring)."""
    if item is None or item.get("archived"):
        return False
    status = item.get("status")
    # An open request stands until it is answered or closed, marker or not (#1438): a reply
    # about something else clears the thread's marker but not the questions it still asks.
    # A running thread hides nothing either (#1503): answering one of several cards starts a
    # turn, and the cards not yet answered must not vanish with it.
    return status not in _FINISHED_STATUSES


def _card(
    request: Mapping[str, Any],
    item: Mapping[str, Any],
    facts: Mapping[str, Any],
    *,
    now: datetime,
) -> dict[str, Any]:
    return {
        "request_id": request["id"],
        "deferred_at": request.get("deferred_at"),
        "later_at": request.get("later_at"),
        "id": item["id"],
        "thread_id": request.get("thread_id"),
        "item_title": _title(item),
        "kind": request.get("kind"),
        "origin": request.get("origin"),
        "card": request.get("card") or {},
        "detail": request.get("detail") or {},
        "files": list(request.get("files") or []),
        "material": material_state(
            (request.get("detail") or {}).get("materials"), request.get("files") or []
        ),
        "since": request.get("created_at"),
        "reasons": _card_reasons(item, facts, now=now),
        "rank": {"due_at": facts["due_at"], "ai_minutes": facts["ai_minutes"]},
        "place": item.get("place"),
        "parent_id": item.get("parent_id"),
    }


def _line(item: Mapping[str, Any]) -> dict[str, Any]:
    return {"id": item["id"], "title": _title(item), "since": item.get("last_activity_at")}


def _quiet(item: Mapping[str, Any]) -> bool:
    """Not running, not queued, not put on hold (snoozed) by the person."""
    return not (item.get("running") or item.get("queued") or item.get("snoozed_until"))


def _recent_first(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda i: i.get("last_activity_at") or "", reverse=True)


def _later_last(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same entries, those put off with Later at the end in the order it was pressed.

    Called on a list already cut to what is sent, so putting a card off never pushes it past
    the cut, where the person could not reach it.
    """
    return sorted(entries, key=lambda e: e.get("later_at") or "")


def _items_later_last(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """:func:`_later_last` for threads: new activity since Later puts one back in place."""

    def pressed(item: Mapping[str, Any]) -> str:
        later = parse_timestamp(item.get("later_at"))
        activity = parse_timestamp(item.get("last_activity_at"))
        if later is None or (activity is not None and activity > later):
            return ""
        return item["later_at"]

    return sorted(items, key=pressed)


def _local_day(value: str | None) -> date | None:
    moment = parse_timestamp(value)
    return moment.astimezone().date() if moment is not None else None


def _day_bounds(now: datetime) -> tuple[datetime, datetime]:
    """When the local day of *now* starts and ends. Converting every item's time to a local
    date instead costs more than the rest of the summary."""
    today = datetime.combine(now.astimezone().date(), time())
    return today.astimezone(), (today + timedelta(days=1)).astimezone()


def apply_deferrals(
    items: Iterable[dict[str, Any]], requests: Iterable[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Suppress next-move recommendations only when every open request was deferred."""
    by_thread: dict[str, list[bool]] = {}
    for request in requests:
        by_thread.setdefault(str(request.get("thread_id")), []).append(
            bool(request.get("deferred_at"))
        )
    return [
        {
            **item,
            "decision_deferred": bool(by_thread.get(str(item.get("thread_id"))))
            and all(by_thread[str(item.get("thread_id"))]),
        }
        for item in items
    ]


def build_secretary(
    items: Iterable[dict[str, Any]],
    requests: Iterable[Mapping[str, Any]] = (),
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """The secretary home for the board *items* and the open *requests*, deterministically."""
    now = now or datetime.now(UTC)
    items = [i for i in items if not i.get("archived")]
    by_thread = {str(i.get("thread_id")): i for i in items if i.get("thread_id") is not None}
    standing = [
        (r, by_thread[str(r.get("thread_id"))])
        for r in requests
        if _stands(r, by_thread.get(str(r.get("thread_id"))))
    ]
    ranked = sorted(
        ((r, i, *_rank(r, i, now=now)) for r, i in standing), key=lambda entry: entry[2]
    )
    cards = [_card(r, i, facts, now=now) for r, i, _, facts in ranked]
    deferred = [c for c in cards if c["deferred_at"]]
    decide = [c for c in cards if not c["deferred_at"] and c["kind"] != "review"]
    review = [c for c in cards if not c["deferred_at"] and c["kind"] == "review"]
    explained = {i["id"] for _, i in standing}
    unexplained = sorted(
        (
            i
            for i in items
            if i.get("status") in _PERSON_STATUSES
            and i.get("focus") is not None
            and i["id"] not in explained
            and not i.get("snoozed_until")
        ),
        key=_order,
    )
    candidates = _recent_first(i for i in items if i.get("status") == "candidate" and _quiet(i))
    idle_since = now - timedelta(days=IDLE_DAYS)
    idle = _recent_first(
        i
        for i in items
        if i.get("status") == "idle"
        and not i.get("awaiting_job")
        and i.get("thread_id") is not None
        and not i.get("parent_id")
        and i["id"] not in explained
        and _quiet(i)
        and (parse_timestamp(i.get("last_activity_at")) or idle_since) > idle_since
    )
    working = sorted(
        (i for i in items if i.get("status") == "running" or i.get("running")),
        key=lambda i: i.get("last_activity_at") or "",
        reverse=True,
    )
    day_start, day_end = _day_bounds(now)
    finished = sorted(
        (
            i
            for i in items
            if i.get("status") in _FINISHED_STATUSES
            and (moment := parse_timestamp(i.get("last_activity_at"))) is not None
            and day_start <= moment < day_end
        ),
        key=lambda i: i.get("last_activity_at") or "",
        reverse=True,
    )
    return {
        "deferred": deferred[:MAX_CARDS],
        "deferred_more": max(0, len(deferred) - MAX_CARDS),
        "decide": _later_last(decide[:MAX_CARDS]),
        "decide_more": max(0, len(decide) - MAX_CARDS),
        "review": _later_last(review[:MAX_CARDS]),
        "review_more": max(0, len(review) - MAX_CARDS),
        "unexplained": [
            {**_line(i), "status": i.get("status")}
            for i in _items_later_last(unexplained[:MAX_UNEXPLAINED])
        ],
        "unexplained_more": max(0, len(unexplained) - MAX_UNEXPLAINED),
        "working": [_line(i) for i in working[:MAX_WORKING]],
        "working_more": max(0, len(working) - MAX_WORKING),
        "done_today": [
            {**_line(i), "candidate": i.get("status") == "candidate"} for i in finished[:MAX_DONE]
        ],
        "candidates": [_line(i) for i in candidates[:MAX_QUICK]],
        "candidates_more": max(0, len(candidates) - MAX_QUICK),
        "idle": [_line(i) for i in _items_later_last(idle[:MAX_QUICK])],
        "idle_more": max(0, len(idle) - MAX_QUICK),
        "calm": not decide and not review and not unexplained,
    }


# -- trial metrics ----------------------------------------------------------

EVENT_KINDS = frozenset({"open", "answer"})
MODES = frozenset({"classic", "secretary"})
_ITEM_ID = re.compile(r"^[A-Za-z0-9_:.-]{1,128}$")
#: A wait longer than this is a stale clock, not a measurement.
MAX_WAIT_SECONDS = 400 * 24 * 3600
MAX_STATS_DAYS = 60
#: Rows older than this are dropped when the table is opened.
RETENTION = timedelta(days=180)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS console_secretary_events (
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    item_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    waited_seconds INTEGER
);
CREATE INDEX IF NOT EXISTS idx_console_secretary_events_at ON console_secretary_events(at);
"""


class SecretaryEventRepository:
    """Which threads a person opened and which answers a card sent. One connection per call."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    async def init_db(self) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await db.executescript(_SCHEMA)
            await db.execute(
                "DELETE FROM console_secretary_events WHERE at < ?",
                (format_timestamp(datetime.now(UTC) - RETENTION),),
            )

    async def record(
        self,
        kind: str,
        item_id: str,
        *,
        mode: str,
        waited_seconds: int | None = None,
        at: datetime | None = None,
    ) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await db.execute(
                "INSERT INTO console_secretary_events (at, kind, item_id, mode, waited_seconds)"
                " VALUES (?, ?, ?, ?, ?)",
                (format_timestamp(at or datetime.now(UTC)), kind, item_id, mode, waited_seconds),
            )

    async def stats(self, *, days: int = 7, now: datetime | None = None) -> dict[str, Any]:
        """Per local day, oldest first, only days with events."""
        now = now or datetime.now(UTC)
        since = format_timestamp(now - timedelta(days=days))
        rows = await sqlite_pool.fetch_tuples(
            self._db_path,
            "SELECT at, kind, item_id, mode, waited_seconds FROM console_secretary_events"
            " WHERE at >= ? ORDER BY at",
            (since,),
        )
        per_day: dict[date, dict[str, Any]] = {}
        for at, kind, item_id, mode, waited in rows:
            day = _local_day(at)
            if day is None:
                continue
            bucket = per_day.setdefault(
                day, {"opened": set(), "by_mode": {}, "answers": 0, "waits": []}
            )
            if kind == "open":
                bucket["opened"].add(item_id)
                bucket["by_mode"].setdefault(mode, set()).add(item_id)
            elif kind == "answer":
                bucket["answers"] += 1
                if waited is not None:
                    bucket["waits"].append(waited)
        return {
            "days": [
                {
                    "date": day.isoformat(),
                    "opened_threads": len(b["opened"]),
                    "by_mode": {m: len(ids) for m, ids in sorted(b["by_mode"].items())},
                    "card_answers": b["answers"],
                    "answer_wait_seconds_median": (
                        round(statistics.median(b["waits"])) if b["waits"] else None
                    ),
                }
                for day, b in sorted(per_day.items())
            ]
        }


class SecretaryRoutes:
    """``/console/api/secretary/*``: record a trial event, read the trial's numbers."""

    def __init__(self, server: ConsoleServer, repo: SecretaryEventRepository | None) -> None:
        self.server = server
        self.repo = repo

    async def record(self, request: web.Request) -> web.Response:
        if self.repo is None:
            return _error("metrics are not available", 404)
        body, err = await self.server._json(request)
        if err:
            return err
        event, problem = _event(body)
        if problem:
            return _error(problem, 400)
        await self.repo.record(**event)
        return web.Response(status=204)

    async def stats(self, request: web.Request) -> web.Response:
        if self.repo is None:
            return web.json_response({"days": []})
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            return _error("days must be an integer", 400)
        days = max(1, min(MAX_STATS_DAYS, days))
        return web.json_response(await self.repo.stats(days=days))


def _event(body: Mapping[str, Any]) -> tuple[dict[str, Any], str | None]:
    kind = body.get("kind")
    if kind not in EVENT_KINDS:
        return {}, "kind must be open or answer"
    item_id = body.get("item_id")
    if not isinstance(item_id, str) or not _ITEM_ID.match(item_id):
        return {}, "item_id is invalid"
    mode = body.get("mode", "classic")
    if mode not in MODES:
        return {}, "mode must be classic or secretary"
    waited = body.get("waited_seconds")
    if waited is not None and (
        isinstance(waited, bool)
        or not isinstance(waited, int)
        or not 0 <= waited <= MAX_WAIT_SECONDS
    ):
        return {}, "waited_seconds is invalid"
    return {"kind": kind, "item_id": item_id, "mode": mode, "waited_seconds": waited}, None
