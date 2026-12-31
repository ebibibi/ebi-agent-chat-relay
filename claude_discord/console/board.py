"""Assemble the board: threads + overlays + lineage + running turns → items.

Pure functions only. The server gathers the inputs (which needs a bot and a
database); everything that decides what a human sees lives here, where a test
can pin it down without either.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from ..resumption import BY_CHILD, BY_WAIT, Resume, parents_awaiting
from ..thread_marker import (
    OUTCOME_ACTION,
    OUTCOME_CANDIDATE,
    OUTCOME_DONE,
    OUTCOME_ERROR,
    OUTCOME_REVIEW,
    OUTCOME_WAITING,
    split_marker_tags,
    thread_outcome,
)
from ..timestamps import parse_timestamp
from .work_repo import (
    DEFAULT_PRIORITY,
    STATE_DONE,
    STATE_SOMEDAY,
    WorkItem,
    thread_item_id,
)

# What the item is doing. One value per item, most urgent wins.
STATUS_RUNNING = "running"  # a turn is in flight
STATUS_WAITING = "waiting"  # ❓ the agent asked the human something
STATUS_REVIEW = "review"  # 👀 a deliverable to look at
STATUS_ACTION = "action"  # 📋 a task only the human can do
STATUS_ERROR = "error"  # ⚠️ the last turn failed
STATUS_CANDIDATE = "candidate"  # 🏁 the agent thinks it is finished; a human confirms
STATUS_DONE = "done"  # ✅ finished — only a human's verdict gives this
STATUS_SOMEDAY = "someday"  # parked by the human
STATUS_TODO = "todo"  # a capture: written down, not handed to an agent
STATUS_IDLE = "idle"  # the agent stopped without saying whose move it is
#: A standing conversation (the AI Lounge, Notifications): a feed, not a piece of
#: work, so it has no turn to end and no move to be anyone's (#1896).
STATUS_STANDING = "standing"

# Which list the item belongs in. The console's views are these buckets.
BUCKET_ME = "me"  # the ball is on the human
BUCKET_AI = "ai"  # an agent is working
BUCKET_TODO = "todo"
BUCKET_IDLE = "idle"
BUCKET_SNOOZED = "snoozed"
BUCKET_CANDIDATE = "candidate"  # the agent proposes closing it; still listed
BUCKET_DONE = "done"
BUCKET_STANDING = "standing"  # kept off every work list; the console pins it on top

# A title marker is the agent's word, never the human's verdict, so no marker
# alone yields Done: a finished item would vanish from every list on an
# agent's guess. The ✅ marker maps to a candidate too — threads an agent
# marked before candidates existed carry it, and a human's own Done is always
# recorded in the overlay, which derive_status reads first.
_OUTCOME_STATUS = {
    OUTCOME_WAITING: STATUS_WAITING,
    OUTCOME_REVIEW: STATUS_REVIEW,
    OUTCOME_ACTION: STATUS_ACTION,
    OUTCOME_ERROR: STATUS_ERROR,
    OUTCOME_CANDIDATE: STATUS_CANDIDATE,
    OUTCOME_DONE: STATUS_CANDIDATE,
}
_ME_STATUSES = {STATUS_WAITING, STATUS_REVIEW, STATUS_ACTION, STATUS_ERROR}


@dataclass(frozen=True)
class ThreadSnapshot:
    """What the chat platform says about one thread right now."""

    thread_id: int
    name: str
    archived: bool = False
    created_at: str | None = None
    last_activity_at: str | None = None
    url: str | None = None
    #: The purpose of a standing conversation ("lounge", "notifications"); None otherwise.
    standing: str | None = None


@dataclass(frozen=True)
class SessionInfo:
    """What the session table says about one thread."""

    working_dir: str | None = None
    backend: str | None = None
    model: str | None = None
    last_used_at: str | None = None
    #: Size of the model's context window and how much of it the last turn used.
    context_window: int | None = None
    context_used: int | None = None
    #: Where the session was started ("discord", "console", "cli").
    origin: str | None = None
    #: Tags derived from what started the thread (see ``teams_exporter.source_tags``).
    tags: tuple[str, ...] = ()


def item_title(item: Mapping[str, Any]) -> str:
    return str(item.get("title") or item.get("thread_name") or item.get("id") or "")


def clean_title(name: str) -> str:
    """The thread name without status markers or lineage tags."""
    _, rest = split_marker_tags(name)
    return rest.strip() or name.strip()


def derive_status(
    *,
    thread_name: str | None,
    running: bool,
    overlay: WorkItem | None,
    last_activity_at: str | None = None,
) -> str:
    """Decide one status for an item.

    A running turn beats everything: whatever the title said, the agent is
    working now. Next the human's own verdict (done / someday) — but only
    until the thread moves on. A verdict older than the thread's last message
    is stale: the conversation continued (in chat, or by a scheduled turn),
    and a question the agent asked since must reach the inbox rather than stay
    filed under Done. (Done pressed during a turn is moved to that turn's end by
    the session host, so the turn's own last words do not make it stale.) Last
    comes the marker the agent left — which can make an item a completion
    candidate but never Done: only a human finishes work. A thread without a
    marker is *idle* — the agent stopped without saying whose move it is,
    which the console shows rather than guessing.
    """
    if running:
        return STATUS_RUNNING
    if overlay is not None and overlay.state in (STATE_DONE, STATE_SOMEDAY):
        verdict_at = parse_timestamp(overlay.updated_at)
        activity = parse_timestamp(last_activity_at)
        if thread_name is None or activity is None or verdict_at is None or activity <= verdict_at:
            return STATUS_DONE if overlay.state == STATE_DONE else STATUS_SOMEDAY
    if thread_name is None:
        return STATUS_TODO
    outcome = thread_outcome(thread_name)
    return _OUTCOME_STATUS.get(outcome or "", STATUS_IDLE)


def break_cycles(parents: dict[str, str | None]) -> dict[str, str | None]:
    """Return *parents* with every link that closes a loop removed.

    Overlay parents are checked on write, but lineage parents are not the
    console's to check, and the two together can still form a loop. An item in
    a loop is reachable from no root, so a tree view would silently lose it.
    The link that closes the loop is cut, which keeps every item visible.
    """
    result = dict(parents)
    for start in list(result):
        seen: list[str] = []
        cursor: str | None = start
        while cursor is not None and cursor in result:
            if cursor in seen:
                result[seen[-1]] = None
                break
            seen.append(cursor)
            cursor = result.get(cursor)
    return result


def derive_bucket(status: str, *, snoozed: bool, awaiting_job: bool = False) -> str:
    """Which list *status* belongs in.

    *awaiting_job*: something wakes the thread without anyone (:mod:`..resumption`: a
    wait, a scheduled task, a restart, a child's report). An unmarked thread in that
    state did say whose move it is, so it is the AI's ball rather than a thread that
    stopped.
    """
    if status == STATUS_RUNNING:
        return BUCKET_AI
    if status == STATUS_IDLE and awaiting_job:
        return BUCKET_AI
    if status in (STATUS_DONE, STATUS_SOMEDAY):
        return BUCKET_DONE
    if snoozed:
        return BUCKET_SNOOZED
    if status == STATUS_CANDIDATE:
        return BUCKET_CANDIDATE
    if status in _ME_STATUSES:
        return BUCKET_ME
    if status == STATUS_TODO:
        return BUCKET_TODO
    return BUCKET_IDLE


class BuiltItems:
    """The items of the last board, reused where nothing they are made of changed (#2531).

    One agent message changes one item out of thousands, so building all of them again on
    every poll is what made a long history slow. What goes into an item is compared, not
    tracked: a caller cannot forget to announce a change.
    """

    def __init__(self) -> None:
        self._held: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}
        self._next: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}
        self._titles: dict[str, str] = {}

    def title(self, name: str) -> str:
        found = self._titles.get(name)
        if found is None:
            if len(self._titles) > MAX_TITLES:
                self._titles.clear()
            found = self._titles[name] = clean_title(name)
        return found

    def item(self, *, now: datetime, overlay: WorkItem | None, **parts: Any) -> dict[str, Any]:
        """``_item(...)`` as a dict the caller may change."""
        clock = _clock(overlay, now)
        made_of = (clock, overlay, *parts.values())
        held = self._held.get(parts["item_id"])
        if held is None or held[0] != made_of:
            held = (made_of, _item(now=now, overlay=overlay, **parts))
        self._next[parts["item_id"]] = held
        return dict(held[1])

    def finish(self) -> None:
        """Forget the items the board just built does not hold."""
        self._held, self._next = self._next, {}


#: Thread names remembered with their cleaned title.
MAX_TITLES = 20_000


def _clock(overlay: WorkItem | None, now: datetime) -> tuple[bool, bool]:
    """What passing time alone changes about an item: its snooze ended, its due date passed."""
    if overlay is None or not (overlay.snoozed_until or overlay.due_at):
        return (False, False)
    snooze, due = parse_timestamp(overlay.snoozed_until), parse_timestamp(overlay.due_at)
    return (snooze is not None and snooze > now, due is not None and due < now)


def build_board(
    *,
    threads: Iterable[ThreadSnapshot],
    overlays: Iterable[WorkItem],
    lineage: dict[int, int],
    running: set[int],
    sessions: dict[int, SessionInfo] | None = None,
    waiting: Mapping[int, Resume] | Collection[int] | None = None,
    reports: Mapping[int, int] | None = None,
    now: datetime | None = None,
    built: BuiltItems | None = None,
) -> list[dict[str, Any]]:
    """Merge every source into one flat list of items, sorted for triage.

    Args:
        threads: The threads the platform knows about.
        overlays: Every ``work_items`` row (thread overlays and captures).
        lineage: child thread id → parent thread id, from ``thread_lineage``.
        running: Threads with a turn in flight.
        sessions: Per-thread session details, when known.
        waiting: Threads that resume by themselves, with why and when; a plain
            collection means registered waits (CI, deploy, ...).
        reports: child → parent for the children that report back when they finish.
        now: Injected for tests.
        built: The items of the board before this one, to reuse what did not change.

    The list is flat; ``parent_id`` makes it a tree. A parent that is not on
    the board (an old thread that has scrolled away) is dropped rather than
    left dangling, so a client never has to handle a missing node.
    """
    now = now or datetime.now(UTC)
    sessions = sessions or {}
    resumes = (
        waiting
        if isinstance(waiting, Mapping)
        else {thread_id: Resume(BY_WAIT) for thread_id in waiting or ()}
    )
    built = built or BuiltItems()
    by_id = {o.id: o for o in overlays}
    snapshots = {t.thread_id: t for t in threads}
    items: list[dict[str, Any]] = []

    for thread_id, snap in snapshots.items():
        item_id = thread_item_id(thread_id)
        overlay = by_id.get(item_id)
        parent = overlay.parent_id if overlay and overlay.parent_id else None
        if parent is None and thread_id in lineage:
            parent = thread_item_id(lineage[thread_id])
        items.append(
            built.item(
                item_id=item_id,
                thread_id=thread_id,
                title=(overlay.title if overlay and overlay.title else built.title(snap.name)),
                thread_name=snap.name,
                overlay=overlay,
                parent_id=parent,
                running=thread_id in running,
                resume=resumes.get(thread_id),
                created_at=snap.created_at,
                last_activity_at=snap.last_activity_at,
                url=snap.url,
                archived=snap.archived,
                session=sessions.get(thread_id),
                now=now,
                standing=snap.standing,
            )
        )

    for overlay in by_id.values():
        if overlay.thread_id is not None:
            continue
        items.append(
            built.item(
                item_id=overlay.id,
                thread_id=None,
                title=overlay.title or "",
                thread_name=None,
                overlay=overlay,
                parent_id=overlay.parent_id,
                running=False,
                resume=None,
                created_at=overlay.created_at,
                last_activity_at=overlay.updated_at,
                url=None,
                archived=False,
                session=None,
                now=now,
                standing=None,
            )
        )
    built.finish()
    _await_children(items, reports or {})

    present = {i["id"] for i in items}
    parents = {i["id"]: (i["parent_id"] if i["parent_id"] in present else None) for i in items}
    parents = break_cycles(parents)
    for item in items:
        item["parent_id"] = parents[item["id"]]
    items.sort(key=triage_key)
    return items


def _await_children(items: list[dict[str, Any]], reports: Mapping[int, int]) -> None:
    """Show a parent as resuming by itself while a child still has to report to it."""
    if not reports:
        return
    unfinished = {
        int(i["thread_id"])
        for i in items
        if i["thread_id"]
        and (i["status"] == STATUS_RUNNING or i["status"] in _ME_STATUSES or i["awaiting_job"])
    }
    awaiting = parents_awaiting(reports, unfinished)
    for item in items:
        if (
            item["status"] == STATUS_IDLE
            and not item["awaiting_job"]
            and item["snoozed_until"] is None
            and int(item["thread_id"]) in awaiting
        ):
            item["awaiting_job"] = True
            item["resume"] = Resume(BY_CHILD).as_dict()
            item["bucket"] = BUCKET_AI


def _item(
    *,
    item_id: str,
    thread_id: int | None,
    title: str,
    thread_name: str | None,
    overlay: WorkItem | None,
    parent_id: str | None,
    running: bool,
    resume: Resume | None,
    created_at: str | None,
    last_activity_at: str | None,
    url: str | None,
    archived: bool,
    session: SessionInfo | None,
    now: datetime,
    standing: str | None = None,
) -> dict[str, Any]:
    # A standing conversation is a feed: lounge echoes are not turns, and a
    # human's Done or snooze must not hide the feed itself.
    status = (
        STATUS_STANDING
        if standing
        else derive_status(
            thread_name=thread_name,
            running=running,
            overlay=overlay,
            last_activity_at=last_activity_at,
        )
    )
    snoozed_until = overlay.snoozed_until if overlay and not standing else None
    snooze_end = parse_timestamp(snoozed_until)
    snoozed = snooze_end is not None and snooze_end > now
    # A snooze is the person's own word on when to see it again; only a registered wait,
    # which was always shown while snoozed, goes before it.
    awaiting_job = resume is not None and (resume.by == BY_WAIT or not snoozed)
    due_at = overlay.due_at if overlay else None
    due = parse_timestamp(due_at)
    return {
        "id": item_id,
        "thread_id": str(thread_id) if thread_id is not None else None,
        "title": title,
        "thread_name": thread_name,
        "status": status,
        "bucket": (
            BUCKET_STANDING
            if standing
            else derive_bucket(status, snoozed=snoozed, awaiting_job=awaiting_job)
        ),
        "awaiting_job": awaiting_job,
        "resume": resume.as_dict() if resume is not None and awaiting_job else None,
        "standing": standing,
        "priority": overlay.priority if overlay else DEFAULT_PRIORITY,
        "due_at": due_at,
        "overdue": due is not None and due < now and status not in (STATUS_DONE, STATUS_SOMEDAY),
        "snoozed_until": snoozed_until if snoozed else None,
        "project": overlay.project if overlay else None,
        "workspace_path": overlay.workspace_path if overlay else None,
        "workspace_source": overlay.workspace_source if overlay else None,
        "workspace_reason": overlay.workspace_reason if overlay else None,
        "place": overlay.place if overlay else None,
        "readiness": overlay.readiness if overlay else None,
        "readiness_at": overlay.readiness_at if overlay else None,
        "pinned_at": overlay.pinned_at if overlay else None,
        "pin_position": overlay.pin_position if overlay else None,
        "paused_at": overlay.paused_at if overlay else None,
        "later_at": overlay.later_at if overlay else None,
        "note": overlay.note if overlay else None,
        "parent_id": parent_id,
        "running": running,
        "archived": archived,
        "created_at": created_at,
        "last_activity_at": last_activity_at,
        # When the item itself last changed (marked done, renamed, ...): trim_done keeps
        # a thread finished today even when its conversation went quiet weeks ago.
        "updated_at": overlay.updated_at if overlay else last_activity_at,
        "url": url,
        "working_dir": session.working_dir if session else None,
        "backend": session.backend if session else None,
        "model": session.model if session else None,
        "context": _context(session),
        "origin": session.origin if session else None,
        "tags": _tags(overlay, session),
    }


def _tags(overlay: WorkItem | None, session: SessionInfo | None) -> list[str]:
    """The item's own tags plus the ones its origin implies, sorted and without repeats."""
    own = overlay.tags if overlay else ()
    derived = session.tags if session else ()
    return sorted({*own, *derived})


def _context(session: SessionInfo | None) -> dict[str, Any] | None:
    """How full the thread's context window is, as of its last turn; None when unknown."""
    if session is None or not session.context_window or session.context_used is None:
        return None
    used = max(0, session.context_used)
    window = session.context_window
    return {"used": used, "window": window, "pct": min(100, round(used / window * 100))}


def triage_key(item: dict[str, Any]) -> tuple[Any, ...]:
    """Most urgent first: priority, then overdue, then due date, then oldest wait.

    Within the same priority the item that has waited longest comes first: a
    question the agent asked yesterday has cost more than one asked a minute
    ago.
    """
    due = item.get("due_at") or "9999"
    waited = item.get("last_activity_at") or "9999"
    return (item.get("priority", DEFAULT_PRIORITY), not item.get("overdue"), due, waited)


# Finished items older than this stay off the polled board; the Done view asks for all.
DONE_KEEP_DAYS = 7


def trim_done(
    items: list[dict[str, Any]], *, now: datetime, keep_days: int = DONE_KEEP_DAYS
) -> list[dict[str, Any]]:
    """*items* without the finished ones nobody has touched for *keep_days*.

    The board is polled every few seconds and finished items only ever accumulate, so
    sending all of them makes every poll grow with the history. A finished item that is
    the ancestor of one still shown is kept, so the tree never points at a missing parent.
    """
    cutoff = now - timedelta(days=keep_days)

    def recent(item: dict[str, Any]) -> bool:
        for key in ("last_activity_at", "updated_at", "created_at"):
            moment = parse_timestamp(item.get(key))
            if moment is not None and moment >= cutoff:
                return True
        return False

    keep = {i["id"] for i in items if i.get("bucket") != BUCKET_DONE or recent(i)}
    parents = {i["id"]: i.get("parent_id") for i in items}
    for item_id in list(keep):
        parent = parents.get(item_id)
        # Each step adds a new id, so even a cycle ends once it reaches a kept one.
        while parent and parent in parents and parent not in keep:
            keep.add(parent)
            parent = parents.get(parent)
    return [i for i in items if i["id"] in keep]
