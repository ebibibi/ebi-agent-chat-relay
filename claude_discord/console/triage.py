"""Automatic triage: a fast model reads each open item and guesses how much it matters.

A human rarely fills in priority and due date for every thread, so the board
used to sort most of them as "P2, no deadline". Here a small model (Haiku by
default) reads an item's title and its latest messages and answers with a
priority, a deadline if the conversation names one, why, and the human's next
step. The answer is stored apart from ``work_items`` so it can never overwrite
what a person chose: a priority or due date a human set always wins, and
setting one pins it against later guesses.

The model runs as a one-shot ``claude -p`` with tools, hooks and settings off,
in a scratch directory: it reads the text it is given and nothing else.
An item is triaged again only when it has new activity.

``focus_score`` turns the result into one ranking, "what should I do now",
for the console's Focus view.

The same call also says whether the conversation would make a video the person
could record (``video``), with a working title and talking points. A yes shows
as the ``video-idea`` tag; a person who removes that tag pins it off, so the
model never puts it back.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
import os
import re
import signal
import tempfile
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import aiosqlite

from claude_code_core import sqlite_pool
from claude_code_core.async_tasks import map_limited
from claude_code_core.child_env import strip_transport_credentials
from claude_code_core.row_cache import RowCache
from claude_code_core.runner import resolve_cli_argv

from .. import anonymize_link, anonymize_policy
from ..background import BackgroundWorker, repeat
from ..timestamps import now_timestamp, parse_timestamp
from .work_repo import DEFAULT_PRIORITY, READINESS_NOW, READINESS_WAITING

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "haiku"
ASK_TIMEOUT_SECONDS = 60.0
#: Seconds between passes over the board.
INTERVAL_SECONDS = 60.0
#: Items triaged per pass; a backlog drains over a few minutes, not in one burst.
PER_PASS = 6
CONCURRENCY = 3
#: A failed item is retried after this long, even without new activity.
RETRY_SECONDS = 30 * 60
MAX_MESSAGES = 16
MAX_MESSAGE_CHARS = 700
MAX_PROMPT_CHARS = 8000
MAX_NOTE_CHARS = 120
MAX_PLACE_CHARS = 40
#: Place labels offered to the model, so it reuses "home" instead of inventing "house".
MAX_KNOWN_PLACES = 20
#: Ebi Workspace entries offered to the model, and how sure it must be to bind a thread.
MAX_WORKSPACE_ENTRIES = 150
MAX_WORKSPACE_LINE_CHARS = 140
WORKSPACE_CONFIDENCE = 0.7

#: Statuses that are not work to triage.
#: A completion candidate waits only for the human to confirm it, so it is not ranked either.
_SKIP_STATUSES = frozenset({"done", "candidate", "someday", "running", "standing"})
#: Statuses where the next move is the human's.
_HUMAN_STATUSES = frozenset({"waiting", "review", "action", "error"})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_triage (
    item_id TEXT PRIMARY KEY,
    priority INTEGER,
    due_at TEXT,
    reason TEXT,
    next_step TEXT,
    basis TEXT,
    model TEXT,
    updated_at TEXT,
    pinned_priority INTEGER NOT NULL DEFAULT 0,
    pinned_due INTEGER NOT NULL DEFAULT 0
);
"""
#: Columns added after the first release of the table: (name, SQL type).
_ADDED_COLUMNS = (
    ("ready", "INTEGER"),
    ("ready_at", "TEXT"),
    ("waiting_for", "TEXT"),
    ("place", "TEXT"),
    ("pinned_place", "INTEGER NOT NULL DEFAULT 0"),
    ("minutes", "INTEGER"),
    ("needs_human", "INTEGER"),
    ("video_idea", "INTEGER"),
    ("video_title", "TEXT"),
    ("video_points", "TEXT"),
    ("pinned_video", "INTEGER NOT NULL DEFAULT 0"),
)
#: Part of every basis: a new prompt re-triages everything once.
PROMPT_VERSION = "6"
#: The longest estimate kept; anything beyond a working day is "deep" either way.
MAX_MINUTES = 480
#: Effort buckets by the human's minutes before the turn goes back to the agent:
#: ⚡ quick (a yes/no, a choice), ⏱ short (read and check something), 🧘 deep (the rest).
QUICK_MINUTES = 3
SHORT_MINUTES = 20
#: The tag a video idea carries, whether the model or a person set it.
VIDEO_TAG = "video-idea"
MAX_VIDEO_TITLE_CHARS = 80
MAX_VIDEO_POINT_CHARS = 100
MAX_VIDEO_POINTS = 4

_PROMPT = """\
You triage a person's work queue. Read one item and judge these separate things:
whether a concrete outstanding action is actually assigned to the person,
how important it is, whether the person can act on it right now or must wait,
whether it can only be done in one place or on one device, and how long the person's
part takes.

Now: {now} (the person's local time)
Item title: {title}
Item status: {status}
Places this person already uses: {places}
Conversation, oldest first (the person and their AI agent):
{messages}

Answer with one JSON object and nothing else:
{{"priority": 0-3, "due": "YYYY-MM-DD" | "YYYY-MM-DDTHH:MM" | null, "reason": "…", "next": "…",
 "ready": true | false, "ready_at": "YYYY-MM-DDTHH:MM" | null, "waiting_for": "…",
 "place": "…" | null, "minutes": 1-480, "needs_human": true | false,
 "video": true | false, "video_title": "…", "video_points": ["…", "…"]}}

priority: 0 = must happen today, blocks others, a customer or a hard deadline is waiting;
1 = this week, or someone is waiting; 2 = normal; 3 = low, someday, or just information.
due: only a deadline the conversation states or clearly implies, in local time; otherwise null.
reason: why this priority, at most 60 characters.
needs_human: true ONLY when the latest conversation leaves a concrete, outstanding action
for this person. A discussion ending with acknowledgment/thanks, an answered question,
background advice, optional future follow-ups, agent work, or merely open project tasks are
not outstanding human actions. Do not invent a task to fill the queue. Recency and an open
thread do not imply work. A real unanswered decision or explicitly requested review is work.
next: the specific outstanding human action, at most 60 characters. When needs_human is
false, next is "", ready is false, ready_at is null and waiting_for is "".
Treat a provider/backend error in the latest agent message, including its structured embed
title or description, as a failed run rather than an unanswered question. Surface the specific
latest blocking reason in reason, next or waiting_for. Do not ask the owner to reply just because
a run failed; needs_human is true only when the error gives a concrete owner action. Do not
recommend retrying a blocked request or bypassing provider controls.
Read the latest exchange as the current state; earlier asks may already be settled.
ready: true only if the person can do "next" right now, at their desk, without waiting.
false if "next" has to wait: for a time or date ("tomorrow at 20:00", "after the meeting"),
for another person's reply or work, for an agent or a job to finish, or for an event.
Importance does not make an item ready: an urgent item that must wait is ready: false.
ready_at: when "next" becomes possible, if the conversation says or implies it; otherwise null.
waiting_for: when ready is false, what the person waits for, at most 40 characters; else "".
place: where "next" can only be done, if it is bound to one: a location (home, the office),
a device or network (the company PC, a lab machine, a phone), or similar. Reuse a label from
"Places this person already uses" when one fits; otherwise at most 12 characters.
null when it can be done anywhere. Being at a place is not waiting: ready stays true.
minutes: how long the person needs for "next" before they can hand the turn back to the
agent — reading what they must read, deciding, checking or doing it, and writing the reply.
1-2 for a yes/no, a choice between offered options or an "OK"; about 5-15 to read a draft,
check a result or try something; 30 or more when "next" is real work: testing on a machine,
reviewing a long deliverable, a meeting, a call or a manual task outside the chat.
Estimate the person's time, not the agent's, and not the time spent waiting.
video: true when this could be a video for the person's public tech channel: a change,
retirement or outage of a product viewers use; a fact newly found by testing; an operation
worth demonstrating. false for chores and small talk, and always false when the substance is
confidential: a specific employer's or customer's work, internal systems, prices, or anything
personal, family or health. When in doubt, false.
video_title: if video, a working title (<= 40 chars), else "". video_points: if video, 2-4
points to say (<= 50 chars each) from the conversation, in order, else [].
Write reason, next, waiting_for, place and video texts in the conversation's language.
"""

_WORKSPACE_PROMPT = """
The person keeps projects and contexts in a notes workspace. Entries (path — what it is):
{entries}

Also answer, in the same JSON object:
"workspace": the one entry path above this work belongs to, copied exactly, or null;
"workspace_confidence": 0.0-1.0, how sure you are.
Pick an entry only when the conversation is clearly about that project or context; prefer
the most specific project over its parent context. Small talk, one-off questions and work
that fits no entry get null.
"""

_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True)
class TriageResult:
    """What the model answered for one item."""

    priority: int
    due_at: str | None
    reason: str
    next_step: str
    ready: bool = True
    ready_at: str | None = None
    waiting_for: str = ""
    place: str | None = None
    #: The human's minutes for the next step before the agent can carry on.
    minutes: int | None = None
    #: The Ebi Workspace entry the model thinks this belongs to, and how sure it is.
    workspace_path: str | None = None
    workspace_confidence: float = 0.0
    needs_human: bool | None = None
    #: Whether the conversation would make a video, with a working title and talking points.
    video: bool | None = None
    video_title: str = ""
    video_points: tuple[str, ...] = ()


@dataclass(frozen=True)
class Triage:
    """One row of ``ai_triage``."""

    item_id: str
    priority: int | None
    due_at: str | None
    reason: str | None
    next_step: str | None
    basis: str | None
    updated_at: str | None
    pinned_priority: bool
    pinned_due: bool
    ready: bool | None = None
    ready_at: str | None = None
    waiting_for: str | None = None
    place: str | None = None
    pinned_place: bool = False
    minutes: int | None = None
    needs_human: bool | None = None
    video_idea: bool | None = None
    video_title: str | None = None
    video_points: tuple[str, ...] = ()
    #: A person removed the video tag: the model's "yes" no longer shows.
    pinned_video: bool = False


class TriageRepository:
    """The model's guesses, one row per item, plus which fields a human pinned."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._rows = RowCache[Triage]("item_id", _to_triage)

    @property
    def db_path(self) -> str:
        return self._db_path

    async def init_db(self) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await db.executescript(_SCHEMA)
            have = {row[1] for row in await db.execute_fetchall("PRAGMA table_info(ai_triage)")}
            for name, kind in _ADDED_COLUMNS:
                if name not in have:
                    await db.execute(f"ALTER TABLE ai_triage ADD COLUMN {name} {kind}")

    async def all(self) -> dict[str, Triage]:
        rows = await sqlite_pool.fetch_rows(self._db_path, "SELECT * FROM ai_triage")
        return {str(key): row for key, row in self._rows.objects(rows).items()}

    async def get(self, item_id: str) -> Triage | None:
        rows = await sqlite_pool.fetch_rows(
            self._db_path, "SELECT * FROM ai_triage WHERE item_id = ?", (item_id,)
        )
        return _to_triage(rows[0]) if rows else None

    async def save(self, item_id: str, result: TriageResult, *, basis: str, model: str) -> None:
        async with sqlite_pool.write(self._db_path) as db:
            await db.execute(
                "INSERT INTO ai_triage (item_id, priority, due_at, reason, next_step, ready,"
                " ready_at, waiting_for, place, minutes, needs_human, video_idea, video_title,"
                " video_points, basis, model, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(item_id) DO UPDATE SET priority = excluded.priority,"
                " due_at = excluded.due_at, reason = excluded.reason,"
                " next_step = excluded.next_step, ready = excluded.ready,"
                " ready_at = excluded.ready_at, waiting_for = excluded.waiting_for,"
                " place = excluded.place, minutes = excluded.minutes,"
                " needs_human = excluded.needs_human, video_idea = excluded.video_idea,"
                " video_title = excluded.video_title, video_points = excluded.video_points,"
                " basis = excluded.basis, model = excluded.model, updated_at = excluded.updated_at",
                (
                    item_id,
                    result.priority,
                    result.due_at,
                    result.reason,
                    result.next_step,
                    int(result.ready),
                    result.ready_at,
                    result.waiting_for,
                    result.place,
                    result.minutes,
                    None if result.needs_human is None else int(result.needs_human),
                    None if result.video is None else int(result.video),
                    result.video_title or None,
                    json.dumps(list(result.video_points), ensure_ascii=False)
                    if result.video_points
                    else None,
                    basis,
                    model,
                    now_timestamp(),
                ),
            )

    async def pin(
        self,
        item_id: str,
        *,
        priority: bool = False,
        due: bool = False,
        place: bool = False,
        video: bool = False,
    ) -> None:
        """A human set these fields: the model's guess no longer applies to them."""
        if not priority and not due and not place and not video:
            return
        async with sqlite_pool.write(self._db_path) as db:
            await db.execute(
                "INSERT INTO ai_triage (item_id, pinned_priority, pinned_due, pinned_place,"
                " pinned_video) VALUES (?, ?, ?, ?, ?) ON CONFLICT(item_id) DO UPDATE SET"
                " pinned_priority = MAX(pinned_priority, excluded.pinned_priority),"
                " pinned_due = MAX(pinned_due, excluded.pinned_due),"
                " pinned_place = MAX(pinned_place, excluded.pinned_place),"
                " pinned_video = MAX(pinned_video, excluded.pinned_video)",
                (item_id, int(priority), int(due), int(place), int(video)),
            )


def _to_triage(row: aiosqlite.Row) -> Triage:
    return Triage(
        item_id=row["item_id"],
        priority=row["priority"],
        due_at=row["due_at"],
        reason=row["reason"],
        next_step=row["next_step"],
        basis=row["basis"],
        updated_at=row["updated_at"],
        pinned_priority=bool(row["pinned_priority"]),
        pinned_due=bool(row["pinned_due"]),
        ready=None if row["ready"] is None else bool(row["ready"]),
        ready_at=row["ready_at"],
        waiting_for=row["waiting_for"],
        place=row["place"],
        pinned_place=bool(row["pinned_place"]),
        minutes=row["minutes"],
        needs_human=None if row["needs_human"] is None else bool(row["needs_human"]),
        video_idea=None if row["video_idea"] is None else bool(row["video_idea"]),
        video_title=row["video_title"],
        video_points=_load_points(row["video_points"]),
        pinned_video=bool(row["pinned_video"]),
    )


def _load_points(raw: str | None) -> tuple[str, ...]:
    """The stored JSON list; a damaged value reads as no points rather than breaking the board."""
    if not raw:
        return ()
    try:
        data = json.loads(raw)
    except ValueError:
        return ()
    return tuple(str(p) for p in data if isinstance(p, str)) if isinstance(data, list) else ()


# -- the model -------------------------------------------------------------


def prompt_messages(messages: Sequence[tuple[str, str]]) -> str:
    """Keep the most recent conversation within the shared prompt budget."""
    lines = [
        f"[{who}] {' '.join(text.split())[:MAX_MESSAGE_CHARS]}"
        for who, text in messages[-MAX_MESSAGES:]
        if text.strip()
    ]
    body = "\n".join(lines)
    if len(body) > MAX_PROMPT_CHARS:
        body = "…" + body[-MAX_PROMPT_CHARS:]
    return body or "(no messages)"


def build_prompt(
    *,
    title: str,
    status: str,
    messages: Sequence[tuple[str, str]],
    now: datetime,
    places: Iterable[str] = (),
    workspace: Sequence[tuple[str, str]] = (),
) -> str:
    """The prompt for one item. *messages* are (who, text), oldest first.

    *workspace* lists Ebi Workspace entries as (path, one-line description); when given,
    the model also says which entry the work belongs to.
    """
    return _PROMPT.format(
        now=now.astimezone().strftime("%Y-%m-%d %H:%M (%a)"),
        title=" ".join(title.split())[:200] or "(untitled)",
        status=status,
        places=", ".join(sorted({p for p in places if p})[:MAX_KNOWN_PLACES]) or "(none yet)",
        messages=prompt_messages(messages),
    ) + (_WORKSPACE_PROMPT.format(entries=_workspace_lines(workspace)) if workspace else "")


def _workspace_lines(workspace: Sequence[tuple[str, str]]) -> str:
    lines = []
    for path, about in list(workspace)[:MAX_WORKSPACE_ENTRIES]:
        about = " ".join(about.split())
        lines.append(f"- {path} — {about}"[:MAX_WORKSPACE_LINE_CHARS] if about else f"- {path}")
    return "\n".join(lines)


def _parse_due(value: Any, now: datetime) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            # A date with no time is due by the end of that day.
            local = datetime.fromisoformat(text).replace(hour=23, minute=59)
        else:
            local = datetime.fromisoformat(text)
    except ValueError:
        return None
    moment = local.astimezone(UTC) if local.tzinfo else local.astimezone().astimezone(UTC)
    # A "deadline" years away or long past is a misreading, not a deadline.
    if not now - timedelta(days=365) <= moment <= now + timedelta(days=730):
        return None
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _short(value: Any) -> str:
    return " ".join(str(value or "").split())[:MAX_NOTE_CHARS]


def reply_object(raw: str) -> dict[str, Any] | None:
    """Extract the model's JSON object even when it is wrapped in prose."""
    match = _JSON_OBJECT.search(raw or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def parse_reply(raw: str, *, now: datetime) -> TriageResult | None:
    """The model's JSON, validated; None when it is not usable."""
    data = reply_object(raw)
    if data is None:
        return None
    priority = data.get("priority")
    if isinstance(priority, bool) or not isinstance(priority, int | float):
        return None
    return TriageResult(
        priority=max(0, min(3, int(priority))),
        due_at=_parse_due(data.get("due"), now),
        reason=_short(data.get("reason")),
        next_step="" if data.get("needs_human") is False else _short(data.get("next")),
        ready=data.get("ready") is not False and data.get("needs_human") is not False,
        ready_at=None
        if data.get("needs_human") is False
        else _parse_due(data.get("ready_at"), now),
        waiting_for=_short(data.get("waiting_for"))[:60],
        place=_short(data.get("place"))[:MAX_PLACE_CHARS] or None,
        minutes=_minutes(data.get("minutes")),
        workspace_path=_workspace_answer(data.get("workspace")),
        workspace_confidence=_confidence(data.get("workspace_confidence")),
        needs_human=data.get("needs_human") if type(data.get("needs_human")) is bool else None,
        **_video(data),
    )


def _video(data: dict[str, Any]) -> dict[str, Any]:
    """The video answer: a yes without a title is not something to record from."""
    said = data.get("video")
    if type(said) is not bool:
        return {"video": None, "video_title": "", "video_points": ()}
    title = " ".join(str(data.get("video_title") or "").split())[:MAX_VIDEO_TITLE_CHARS]
    raw = data.get("video_points")
    points = tuple(
        " ".join(p.split())[:MAX_VIDEO_POINT_CHARS]
        for p in (raw if isinstance(raw, list) else [])
        if isinstance(p, str) and p.strip()
    )[:MAX_VIDEO_POINTS]
    if not said or not title:
        return {"video": False, "video_title": "", "video_points": ()}
    return {"video": True, "video_title": title, "video_points": points}


def _minutes(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return max(1, min(MAX_MINUTES, round(value)))


def effort(minutes: int | None) -> str | None:
    """The bucket the Console sorts by: ``quick``, ``short`` or ``deep``; None when unknown."""
    if minutes is None:
        return None
    if minutes <= QUICK_MINUTES:
        return "quick"
    return "short" if minutes <= SHORT_MINUTES else "deep"


def _workspace_answer(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().strip("/")
    return text[:1000] or None


def _confidence(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return 0.0
    return max(0.0, min(1.0, float(value)))


def triage_env() -> dict[str, str]:
    """The environment for the model call: no relay or console credentials."""
    env = strip_transport_credentials(dict(os.environ))
    return {k: v for k, v in env.items() if not k.startswith("CCDB_CONSOLE")}


def failure_reason(stderr: bytes, stdout: bytes) -> str:
    """Why a one-shot CLI failed, fit for a log.

    Some CLIs report a failure on stdout only. That can also hold part of an answer, which is
    never logged, so stdout only yields a fixed phrase for a failure that is known.
    """
    text = stderr.decode(errors="replace").strip()
    if text:
        return text[-300:]
    out = stdout.decode(errors="replace").lower()
    if "limit reached" in out or "hit your limit" in out or "usage limit" in out:
        return "usage limit"
    if "/login" in out or "not logged in" in out:
        return "not signed in"
    return "no reason given"


async def stop_process(proc: asyncio.subprocess.Process) -> None:
    """End a one-shot CLI and whatever it started (its own process group).

    Killing only the CLI is not enough: a child that keeps the output open would leave the
    caller waiting for it, and holding its slot, for good.
    """
    killpg = getattr(os, "killpg", None)  # not on Windows
    if killpg is not None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(ProcessLookupError):
        proc.kill()
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(proc.communicate(), 5)


_NO_HOOKS = '{"disableAllHooks": true}'


async def ask_model(
    prompt: str,
    *,
    command: str = "claude",
    model: str = DEFAULT_MODEL,
    timeout: float = ASK_TIMEOUT_SECONDS,
    web_search: bool = False,
    effort: str | None = None,
    env: Mapping[str, str] | None = None,
) -> str | None:
    """One ``claude -p`` call without hooks or settings. Only quick questions opt into search."""
    argv = resolve_cli_argv(command)
    if argv is None:
        logger.warning("console triage: cannot start %s on this platform", command)
        return None
    args = [
        *argv,
        "-p",
        "--model",
        model,
        "--tools",
        "WebSearch" if web_search else "",
        *(
            [
                "--allowedTools",
                "WebSearch",
                "--strict-mcp-config",
                "--no-session-persistence",
                "--disable-slash-commands",
            ]
            if web_search
            else []
        ),
        *(["--effort", effort] if effort else []),
        "--setting-sources",
        "",
        # The anonymizing relay brings its own settings file and takes no second one. No settings
        # are loaded above, so there are no hooks to switch off either way.
        *([] if (await anonymize_policy.own_call()).on else ["--settings", _NO_HOOKS]),
        "--",
        prompt,
    ]
    try:
        async with anonymize_link.launching(
            "claude", args, env={**triage_env(), **(env or {})}, cwd=tempfile.gettempdir()
        ) as launch:
            return await _answer(launch, command, timeout)
    except anonymize_link.AnonymizeUnavailableError as exc:
        logger.info("console: a model call was not made: %s", exc)
        return None


async def _answer(launch: anonymize_link.Launch, command: str, timeout: float) -> str | None:
    """Start *launch* and return what it printed, or None on any failure."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *launch.argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=launch.env,
            cwd=launch.cwd,
            start_new_session=True,
        )
    except (OSError, ValueError) as exc:
        logger.warning("console triage: could not start %s: %s", command, exc)
        return None
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        await stop_process(proc)
        logger.warning("console triage: the model did not answer in %ss", timeout)
        return None
    if proc.returncode != 0:
        logger.warning(
            "console triage: exit %s: %s", proc.returncode, failure_reason(stderr, stdout)
        )
        return None
    return stdout.decode(errors="replace")


# -- the board -------------------------------------------------------------


class TriagedItems:
    """The triaged items of the last board, reused where nothing they depend on changed.

    Only items whose result does not move with the clock are kept: a due date gets closer
    and a wait ends without anybody writing a row.
    """

    def __init__(self) -> None:
        self._held: dict[str, tuple[dict[str, Any], Triage | None, dict[str, Any]]] = {}

    def apply(
        self, items: Iterable[dict[str, Any]], rows: dict[str, Triage], *, now: datetime
    ) -> list[dict[str, Any]]:
        before, held = self._held, {}
        out = []
        for item in items:
            row = rows.get(item["id"])
            if item.get("due_at") or (row is not None and (row.due_at or row.ready_at)):
                out.append(_triaged(item, row, now=now))
                continue
            last = before.get(item["id"])
            if last is None or last[1] != row or last[0] != item:
                last = (item, row, _triaged(item, row, now=now))
            held[item["id"]] = last
            out.append(last[2])
        self._held = held
        return out


def apply_triage(
    items: Iterable[dict[str, Any]],
    rows: dict[str, Triage],
    *,
    now: datetime | None = None,
    reuse: TriagedItems | None = None,
) -> list[dict[str, Any]]:
    """Copies of *items* with the model's guesses filled in where a human set nothing.

    A filled-in field is marked (``priority_by`` / ``due_by`` = ``"ai"``) so the
    client can tell a guess from a decision. A priority other than the default
    counts as a human's even without a pin: it was set before triage existed.

    With *reuse* the result shares dicts with later calls: treat it as read-only, and do
    not change *items* afterwards either.
    """
    now = now or datetime.now(UTC)
    if reuse is not None:
        return collapse_series(reuse.apply(items, rows, now=now))
    return collapse_series([_triaged(i, rows.get(i["id"]), now=now) for i in items])


def _triaged(item: dict[str, Any], row: Triage | None, *, now: datetime) -> dict[str, Any]:
    """A copy of *item* with the guesses of *row*; see :func:`apply_triage`."""
    new = dict(item)
    if row is not None and row.priority is not None:
        new["ai"] = {
            "priority": row.priority,
            "due_at": row.due_at,
            "reason": row.reason,
            "next_step": row.next_step,
            "ready": row.ready,
            "ready_at": row.ready_at,
            "waiting_for": row.waiting_for,
            "place": row.place,
            "minutes": row.minutes,
            "updated_at": row.updated_at,
            "needs_human": row.needs_human,
        }
        new["effort"] = effort(row.minutes)
        human_priority = row.pinned_priority or item.get("priority") != DEFAULT_PRIORITY
        if not human_priority:
            new["priority"] = row.priority
            new["priority_by"] = "ai"
        if row.place and not item.get("place") and not row.pinned_place:
            new["place"] = row.place
            new["place_by"] = "ai"
        if row.due_at and not item.get("due_at") and not row.pinned_due:
            due = parse_timestamp(row.due_at)
            new["due_at"] = row.due_at
            new["due_by"] = "ai"
            new["overdue"] = (
                due is not None and due < now and item.get("status") not in _SKIP_STATUSES
            )
    _apply_video(new, item, row)
    human = human_readiness(item)
    current = row is not None and row.basis == _basis(item)
    # Continuing conversations are not tasks. Unknown/stale guesses cannot invent one;
    # a person's explicit current readiness or a captured task remains authoritative.
    needs_human = (
        not item.get("thread_id")
        or human is not None
        or bool(
            current
            and row is not None
            and row.needs_human is True
            and row.next_step
            and row.next_step.strip()
        )
    )
    new["triage_current"] = current
    new["needs_human"] = needs_human
    new["focus"] = focus_score(new, now=now) if needs_human else None
    # A stale override is dropped from the output too, so the client draws the guess.
    new["readiness"] = None if human is None else item["readiness"]
    if human is None:
        ready = actionable(row, now=now)
    else:
        ready = human
        new["readiness_by"] = "you"
    new["actionable"] = ready if new["focus"] is not None else None
    return new


def _apply_video(new: dict[str, Any], item: dict[str, Any], row: Triage | None) -> None:
    """Show the model's "worth a video" as the video tag, with its notes for recording.

    A tag a person set always shows; the model's yes shows unless a person removed
    the tag (``pinned_video``). The notes come along whoever set the tag.
    """
    own = VIDEO_TAG in (item.get("tags") or [])
    by_ai = bool(row and row.video_idea and not row.pinned_video and not own)
    if by_ai:
        new["tags"] = sorted({*(item.get("tags") or []), VIDEO_TAG})
        new["tags_by_ai"] = [VIDEO_TAG]
    if (own or by_ai) and row is not None and row.video_idea and row.video_title:
        new["video_idea"] = {
            "title": row.video_title,
            "points": list(row.video_points),
            "tag_by": "ai" if by_ai else "you",
        }


def _series_key(item: dict[str, Any]) -> str | None:
    """Items that share this key are one series in Focus; None keeps the item on its own."""
    if item.get("focus") is None or item.get("pinned_at"):
        return None
    title = " ".join(str(item.get("title") or "").split()).casefold()
    return title or None


def collapse_series(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Let the newest of several same-title items stand for all of them in Focus.

    A job that opens a fresh thread on every run (a bot upgrade, a docs sync)
    leaves a row of identical items, each idle and so each ranked; the older
    ones are superseded by the newest. The newest keeps its rank and carries
    ``series`` (how many it stands for); the rest leave Focus but stay on the
    board, so the other lists still show every one. A pinned item is the
    human's choice and is never folded away.
    """
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        key = _series_key(item)
        if key is not None:
            groups.setdefault(key, []).append(item)
    folded: dict[str, str] = {}
    counts: dict[str, int] = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        newest = max(members, key=lambda i: i.get("last_activity_at") or i.get("created_at") or "")
        counts[newest["id"]] = len(members)
        folded.update({m["id"]: newest["id"] for m in members if m is not newest})
    if not folded:
        return items
    out = []
    for item in items:
        if item["id"] in counts:
            item = {**item, "series": counts[item["id"]]}
        elif item["id"] in folded:
            item = {**item, "focus": None, "actionable": None, "series_of": folded[item["id"]]}
        out.append(item)
    return out


def human_readiness(item: dict[str, Any]) -> bool | None:
    """A person's "can do now" (True) or "waiting" (False); None leaves it to the guess.

    Unlike a priority or a place, readiness is a property of the moment. On a
    thread the override answers the situation it was set in: activity after it
    (a reply, a finished turn) returns the item to the model, which reads that
    activity, so a stale "can do now" never hides a wait that came later.
    Written-down work has no such activity and keeps the override until cleared.
    """
    value = item.get("readiness")
    if value not in (READINESS_NOW, READINESS_WAITING):
        return None
    if item.get("thread_id"):
        set_at = parse_timestamp(item.get("readiness_at"))
        activity = parse_timestamp(item.get("last_activity_at"))
        if set_at is None or (activity is not None and activity > set_at):
            return None
    return value == READINESS_NOW


def actionable(row: Triage | None, *, now: datetime) -> bool:
    """Whether the human can act on the item now: a second axis, apart from importance.

    Waiting (for a time, a person, a job) is not actionable until the time it
    named has come. With no guess yet, an item counts as actionable.
    """
    if row is None or row.ready is None or row.ready:
        return True
    ready_at = parse_timestamp(row.ready_at)
    return ready_at is not None and ready_at <= now


def focus_score(item: dict[str, Any], *, now: datetime) -> int | None:
    """How important this item is to the human; None when it is not theirs at all.

    Priority decides first (P0 above P1 whatever else is true), then how close
    the deadline is, then whose move it is. Each weight is smaller than the gap
    between two priorities, so a lower priority never overtakes a higher one.
    Work an agent is doing, finished or parked work, and snoozed items are out.
    Whether it can be done now is a separate axis: see ``actionable``.
    """
    if (
        item.get("decision_deferred")
        or item.get("running")
        or item.get("queued")
        or item.get("bucket") in ("done", "snoozed", "ai")
        or item.get("status") in _SKIP_STATUSES
    ):
        return None
    score = (3 - int(item.get("priority", DEFAULT_PRIORITY))) * 100
    due = parse_timestamp(item.get("due_at"))
    if due is not None:
        left = due - now
        if left < timedelta(0):
            score += 40
        elif left < timedelta(hours=24):
            score += 30
        elif left < timedelta(days=3):
            score += 15
        elif left < timedelta(days=7):
            score += 5
    if item.get("status") in _HUMAN_STATUSES:
        score += 20
    return score


def known_places(items: Iterable[dict[str, Any]], rows: dict[str, Triage]) -> list[str]:
    """Place labels in use: the ones people set first, then the model's."""
    human = [i["place"] for i in items if i.get("place")]
    guessed = [r.place for r in rows.values() if r.place]
    return list(dict.fromkeys(human + guessed))


# -- the loop --------------------------------------------------------------

ReadMessages = Callable[[dict[str, Any]], Awaitable[list[tuple[str, str]]]]
Ask = Callable[[str], Awaitable[str | None]]


def _basis(item: dict[str, Any]) -> str:
    """What the triage was based on: it is redone when this changes."""
    stamp = item.get("last_activity_at") or item.get("created_at") or ""
    return f"{PROMPT_VERSION}|{stamp}|{item.get('status')}"


class Triager(BackgroundWorker):
    """Triages items with new activity, a few per pass, in the background."""

    def __init__(
        self,
        repo: TriageRepository,
        *,
        ask: Ask,
        read_messages: ReadMessages,
        model: str = DEFAULT_MODEL,
        per_pass: int = PER_PASS,
        concurrency: int = CONCURRENCY,
        registered_places: Callable[[], Awaitable[list[str]]] | None = None,
        workspace_index: Callable[[], Awaitable[list[tuple[str, str]]]] | None = None,
        on_workspace: Callable[[dict[str, Any], str], Awaitable[None]] | None = None,
        review_requests: Callable[[Sequence[dict[str, Any]]], Awaitable[int]] | None = None,
    ) -> None:
        self.repo = repo
        self._ask = ask
        self._read = read_messages
        self._model = model
        self._per_pass = per_pass
        self._concurrency = concurrency
        self._registered = registered_places
        self._workspace_index = workspace_index
        self._on_workspace = on_workspace
        self._review_requests = review_requests
        self._failed: dict[str, tuple[str, float]] = {}

    def due(self, items: Iterable[dict[str, Any]], rows: dict[str, Triage]) -> list[dict[str, Any]]:
        """The items to triage this pass, most recently active first."""
        now = time.monotonic()
        todo = []
        for item in items:
            if item.get("status") in _SKIP_STATUSES or item.get("archived"):
                continue
            basis = _basis(item)
            row = rows.get(item["id"])
            if row is not None and row.basis == basis:
                continue
            failed = self._failed.get(item["id"])
            if failed and failed[0] == basis and now - failed[1] < RETRY_SECONDS:
                continue
            todo.append(item)
        todo.sort(key=lambda i: i.get("last_activity_at") or "", reverse=True)
        return todo[: self._per_pass]

    async def run_once(self, items: Sequence[dict[str, Any]]) -> int:
        """Triage what is due; the number of items that got an answer."""
        rows = await self.repo.all()
        batch = self.due(items, rows)
        managed = await self._registered() if self._registered is not None else []
        places = list(dict.fromkeys(managed + known_places(items, rows)))
        workspace: list[tuple[str, str]] = []
        if batch and self._workspace_index is not None:
            try:
                workspace = await self._workspace_index()
            except Exception:
                logger.exception("console triage: Workspace index unavailable")
        results = await map_limited(
            batch, self._concurrency, lambda item: self._triage(item, places, workspace)
        )
        if self._review_requests is not None:
            try:
                await self._review_requests(items)
            except Exception:
                logger.exception("console: request cleanup failed")
        return sum(results)

    async def _triage(
        self,
        item: dict[str, Any],
        places: Iterable[str] = (),
        workspace: Sequence[tuple[str, str]] = (),
    ) -> bool:
        basis = _basis(item)
        # Only a thread nobody decided for, and whose session recorded nothing, is guessed.
        guess = bool(workspace) and item.get("workspace_source") not in ("pinned", "recorded")
        try:
            messages = await self._read(item)
            prompt = build_prompt(
                title=item.get("title") or item.get("thread_name") or "",
                status=str(item.get("status")),
                messages=messages,
                now=datetime.now(UTC),
                places=places,
                workspace=workspace if guess else (),
            )
            listed = [path for path, _ in workspace] if guess else []
            async with anonymize_policy.deciding_for(item, entries=listed):
                answer = await self._ask(prompt)
            result = parse_reply(answer or "", now=datetime.now(UTC))
            if result is None:
                raise ValueError("no usable answer")
            # A backend-following ask names the model it used for this item.
            model = str(getattr(self._ask, "model", self._model))
            await self.repo.save(item["id"], result, basis=basis, model=model)
            known = {path for path, _ in workspace}
            if (
                guess
                and self._on_workspace is not None
                and result.workspace_path in known
                and result.workspace_confidence >= WORKSPACE_CONFIDENCE
            ):
                await self._on_workspace(item, result.workspace_path)
        except Exception as exc:
            logger.info("console triage: %s skipped: %s", item["id"], exc)
            self._failed[item["id"]] = (basis, time.monotonic())
            return False
        self._failed.pop(item["id"], None)
        return True

    def start(self, board: Callable[[], Awaitable[list[dict[str, Any]]]], interval: float) -> None:
        async def run() -> None:
            await self.run_once(await board())

        self._task = asyncio.ensure_future(
            repeat(run, lambda: interval, logger, "console triage: pass failed")
        )
