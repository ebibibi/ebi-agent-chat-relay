"""Placement backfill: ask once where older threads belong, so they can land under a goal.

Automatic triage guesses a thread's Workspace entry only when the thread has new activity
(``triage._basis``). Threads finished before that guess existed, and threads that went quiet,
are never asked again: they stay unbound, or bound only to a context, and the Goals view counts
them as unplaced (ADR-0033). This module walks those threads slowly in the background and asks
the triage model the one question that matters for placement: which Workspace entry is this?

- Only what nobody decided is asked about: a binding a person pinned or a session recorded, a
  person's "no Workspace", and a person's goal choice (the ``goal:`` tag) are never touched.
- An unbound thread may get any entry. A thread bound only to a context is asked with that
  context's projects listed first, and moves only to a project.
- The answer is stored as an ``inferred`` binding, with the same confidence threshold triage
  uses, through the same rank-checked write, so a stronger binding still wins.
- Each thread is asked once per basis (its last activity and current binding); the row in
  ``workspace_backfill`` is the mark. New activity or a changed binding asks again.

See ADR-0034.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import time
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from claude_code_core.sqlite_pool import connect as pooled_connect

from .goals import chosen_goal
from .triage import (
    _JSON_OBJECT,
    MAX_MESSAGE_CHARS,
    MAX_MESSAGES,
    MAX_PROMPT_CHARS,
    WORKSPACE_CONFIDENCE,
    _confidence,
    _workspace_answer,
    _workspace_lines,
)

logger = logging.getLogger(__name__)

#: Bump to ask every thread again (a new prompt, a new rule).
VERSION = "1"
#: Seconds between passes; threads asked per pass; model calls at once.
INTERVAL_SECONDS = 120.0
PER_PASS = 3
CONCURRENCY = 1
#: A failed thread is retried after this long.
RETRY_SECONDS = 60 * 60
#: Finished threads this recent are asked about: the Goals view and its unplaced count look
#: back 7 days for starts and the 7 before that (goals.ACTIVITY_DAYS), finished threads 7.
WINDOW_DAYS = 14
#: Set to 0 / false / off to turn the backfill off.
ENABLE_ENV = "CCDB_CONSOLE_PLACEMENT_BACKFILL"

KIND_PROJECT = "project"
KIND_CONTEXT = "context"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS workspace_backfill (
    item_id TEXT PRIMARY KEY,
    basis TEXT NOT NULL,
    answer TEXT,
    confidence REAL,
    bound INTEGER NOT NULL DEFAULT 0,
    model TEXT,
    updated_at TEXT
);
"""

_PROMPT = """\
You file one conversation between a person and their AI agent into the person's notes
workspace, so it shows up under the right project.

Conversation title: {title}
{current}
Conversation, oldest first:
{messages}

Workspace entries (path — what it is):
{entries}

Answer with one JSON object and nothing else:
{{"workspace": "<an entry path above, copied exactly>" | null, "workspace_confidence": 0.0-1.0}}
Pick an entry only when the conversation is clearly about that project or context; prefer the
most specific project over its parent context. Small talk, one-off questions and work that fits
no entry get null.
"""

_CURRENT_CONTEXT = (
    "It is filed under the context {context} for now. The projects inside that context are "
    "listed first; answer one of them when the conversation is clearly about it, otherwise null."
)


def enabled() -> bool:
    return os.environ.get(ENABLE_ENV, "1").strip().lower() not in ("0", "false", "off", "no")


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def basis(item: dict[str, Any]) -> str:
    """What an answer was based on: asked again when the thread or its binding changes."""
    stamp = item.get("last_activity_at") or item.get("created_at") or ""
    return f"{VERSION}|{stamp}|{item.get('workspace_path') or ''}"


def projects_under(context: str, kinds: dict[str, str]) -> list[str]:
    """The projects inside *context*, shortest path first."""
    prefix = context + "/"
    found = [p for p, k in kinds.items() if k == KIND_PROJECT and p.startswith(prefix)]
    return sorted(found, key=lambda p: (p.count("/"), p))


def needs_placement(
    item: dict[str, Any], kinds: dict[str, str], now: datetime, window_days: int = WINDOW_DAYS
) -> bool:
    """Whether *item* is a thread nobody placed that the Goals view would count as unplaced.

    *item* is a board item after ``Workspace.bind_items``: a working-directory guess is already
    in ``workspace_path``, so a thread whose folder says its project is not asked about.
    """
    if item.get("archived") or item.get("status") == "running":
        return False
    if item.get("workspace_source") in ("pinned", "recorded"):
        return False
    if chosen_goal(item) is not None:
        return False
    if item.get("bucket") == "done" or item.get("status") == "done":
        when = _stamp(item.get("last_activity_at")) or _stamp(item.get("created_at"))
        if when is None or now - when > timedelta(days=window_days):
            return False
    path = item.get("workspace_path")
    if not path or path not in kinds:
        return True
    return kinds[path] == KIND_CONTEXT and bool(projects_under(path, kinds))


def build_prompt(
    *,
    title: str,
    messages: Sequence[tuple[str, str]],
    workspace: Sequence[tuple[str, str]],
    context: str | None = None,
    first: Iterable[str] = (),
) -> str:
    """The question for one thread; entries in *first* are listed ahead of the rest."""
    lines = [
        f"[{who}] {' '.join(text.split())[:MAX_MESSAGE_CHARS]}"
        for who, text in messages[-MAX_MESSAGES:]
        if text.strip()
    ]
    body = "\n".join(lines)
    if len(body) > MAX_PROMPT_CHARS:
        body = "…" + body[-MAX_PROMPT_CHARS:]
    leading = list(dict.fromkeys(first))
    ordered = [e for p in leading for e in workspace if e[0] == p]
    ordered += [e for e in workspace if e[0] not in set(leading)]
    return _PROMPT.format(
        title=" ".join(title.split())[:200] or "(untitled)",
        current=_CURRENT_CONTEXT.format(context=context) if context else "It is not filed yet.",
        messages=body or "(no messages)",
        entries=_workspace_lines(ordered),
    )


def parse_answer(raw: str) -> tuple[str | None, float] | None:
    """(entry path or None, confidence) from the model's JSON; None when unusable."""
    match = _JSON_OBJECT.search(raw or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "workspace" not in data:
        return None
    return _workspace_answer(data.get("workspace")), _confidence(data.get("workspace_confidence"))


@dataclass(frozen=True)
class Mark:
    """One row of ``workspace_backfill``: what was asked about a thread and what came back."""

    item_id: str
    basis: str
    answer: str | None
    confidence: float | None
    bound: bool


class BackfillRepository:
    """The mark that a thread was already asked about, so it is not asked twice."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    async def init_db(self) -> None:
        async with pooled_connect(self._db_path) as db:
            await db.executescript(_SCHEMA)
            await db.commit()

    async def all(self) -> dict[str, Mark]:
        async with pooled_connect(self._db_path) as db:
            rows = await db.execute_fetchall(
                "SELECT item_id, basis, answer, confidence, bound FROM workspace_backfill"
            )
        return {r[0]: Mark(r[0], r[1], r[2], r[3], bool(r[4])) for r in rows}

    async def save(
        self,
        item_id: str,
        *,
        basis: str,
        answer: str | None,
        confidence: float,
        bound: bool,
        model: str,
    ) -> None:
        async with pooled_connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO workspace_backfill"
                " (item_id, basis, answer, confidence, bound, model, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(item_id) DO UPDATE SET"
                " basis = excluded.basis, answer = excluded.answer,"
                " confidence = excluded.confidence, bound = excluded.bound,"
                " model = excluded.model, updated_at = excluded.updated_at",
                (item_id, basis, answer, confidence, int(bound), model, _now()),
            )
            await db.commit()


Board = Callable[[], Awaitable[list[dict[str, Any]]]]
Ask = Callable[[str], Awaitable[str | None]]
ReadMessages = Callable[[dict[str, Any]], Awaitable[list[tuple[str, str]]]]
Index = Callable[[], Awaitable[list[tuple[str, str]]]]
Kinds = Callable[[], Awaitable[dict[str, str]]]
Bind = Callable[[dict[str, Any], str], Awaitable[None]]


class PlacementBackfill:
    """Asks about a few unplaced threads per pass, in the background, and binds the sure ones."""

    def __init__(
        self,
        repo: BackfillRepository,
        *,
        ask: Ask,
        read_messages: ReadMessages,
        workspace_index: Index,
        workspace_kinds: Kinds,
        bind: Bind,
        model: str = "",
        per_pass: int = PER_PASS,
        concurrency: int = CONCURRENCY,
        window_days: int = WINDOW_DAYS,
    ) -> None:
        self.repo = repo
        self._ask = ask
        self._read = read_messages
        self._index = workspace_index
        self._kinds = workspace_kinds
        self._bind = bind
        self._model = model
        self._per_pass = per_pass
        self._concurrency = concurrency
        self._window_days = window_days
        self._failed: dict[str, tuple[str, float]] = {}
        self._task: asyncio.Task[None] | None = None

    def due(
        self,
        items: Iterable[dict[str, Any]],
        marks: dict[str, Mark],
        kinds: dict[str, str],
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """The threads to ask about this pass: open ones first, then the most recently active."""
        now = now or datetime.now(UTC)
        clock = time.monotonic()
        todo = []
        for item in items:
            if not needs_placement(item, kinds, now, self._window_days):
                continue
            current = basis(item)
            mark = marks.get(item["id"])
            if mark is not None and mark.basis == current:
                continue
            failed = self._failed.get(item["id"])
            if failed and failed[0] == current and clock - failed[1] < RETRY_SECONDS:
                continue
            todo.append(item)
        todo.sort(
            key=lambda i: i.get("last_activity_at") or i.get("created_at") or "", reverse=True
        )
        todo.sort(key=lambda i: i.get("bucket") == "done")
        return todo[: self._per_pass]

    async def run_once(self, items: Sequence[dict[str, Any]], now: datetime | None = None) -> int:
        """Ask about what is due; the number of threads that were bound."""
        kinds = await self._kinds()
        if not kinds:
            return 0
        batch = self.due(items, await self.repo.all(), kinds, now)
        if not batch:
            return 0
        workspace = await self._index()
        gate = asyncio.Semaphore(self._concurrency)

        async def one(item: dict[str, Any]) -> bool:
            async with gate:
                return await self._place(item, workspace, kinds)

        return sum(await asyncio.gather(*(one(i) for i in batch)))

    async def _place(
        self, item: dict[str, Any], workspace: Sequence[tuple[str, str]], kinds: dict[str, str]
    ) -> bool:
        current = basis(item)
        path = item.get("workspace_path")
        context = path if path and kinds.get(path) == KIND_CONTEXT else None
        try:
            prompt = build_prompt(
                title=item.get("title") or item.get("thread_name") or "",
                messages=await self._read(item),
                workspace=workspace,
                context=context,
                first=projects_under(context, kinds) if context else (),
            )
            answer = parse_answer(await self._ask(prompt) or "")
            if answer is None:
                raise ValueError("no usable answer")
            target, confidence = answer
            known = {p for p, _ in workspace}
            usable = (
                target in known
                and target != path
                and confidence >= WORKSPACE_CONFIDENCE
                and (context is None or kinds.get(target) == KIND_PROJECT)
            )
            if usable and target is not None:
                await self._bind(item, target)
            model = str(getattr(self._ask, "model", self._model))
            await self.repo.save(
                item["id"],
                basis=current,
                answer=target,
                confidence=confidence,
                bound=usable,
                model=model,
            )
        except Exception as exc:
            logger.info("console placement: %s skipped: %s", item["id"], exc)
            self._failed[item["id"]] = (current, time.monotonic())
            return False
        self._failed.pop(item["id"], None)
        return usable

    def start(self, board: Board, interval: float = INTERVAL_SECONDS) -> None:
        async def loop() -> None:
            await self.repo.init_db()
            while True:
                await asyncio.sleep(interval)
                try:
                    await self.run_once(await board())
                except Exception:
                    logger.exception("console placement: pass failed")

        self._task = asyncio.ensure_future(loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
