"""Bring the notes up to date after a person finishes a thread (ADR-0044).

When a thread is marked done — the Console's Done button, ``/api/threads/{id}/complete`` or an
evidence-based automatic completion — a *follow-up* conversation starts beside it. It carries the
finished thread's context and does one job: make the Workspace notes (status.md, log.md, the
overview or goal note, the daily note) say what actually happened. The finished thread stays done.

How the context travels:

- **Fork** when the finished session can be branched (Claude Code, same backend, transcript on
  disk): the follow-up resumes the same session with ``--fork-session`` (#1870), so it knows
  everything the thread knew and the prompt cache is reused while it is warm.
- **Fresh** otherwise (Codex and other backends that cannot branch, a missing transcript, or an
  operator-chosen AI on another backend): a new conversation gets the title, the session's
  summary, the notes the thread wrote, its last messages and the Workspace binding.

Guards, all stored in the settings table so they survive a restart:

- ``completion_followup.of.<key>`` marks a follow-up; finishing one never starts another.
- ``completion_followup.ran.<thread>`` holds the activity (session id and last turn time) the
  last follow-up covered. The same completion twice, or reopen → done with no new turn, does not
  start a second one.

The switch: ``console.completion_followup`` (``on``/``off``) chosen in the Console, or the
operator's ``CCDB_COMPLETION_FOLLOWUP`` (``1``/``0``), which wins and cannot be changed there.
Off is the default. ``console.completion_followup.ai`` optionally pins the follow-up's AI.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from claude_code_core.account_transcripts import ambient_home, find_transcript

from ..conversation_reach import ResumeSession
from ..goal_session import is_session
from ..thread_marker import mark_spawned_thread_name
from ..turn_ai import TurnAI, TurnAIError, parse_turn_ai

__all__ = [
    "AI_KEY",
    "ENV_FORCE",
    "FORKABLE_BACKENDS",
    "SETTING_KEY",
    "CompletionFollowup",
    "FollowupContext",
    "active",
    "build_prompt",
    "chosen_ai",
    "status",
]

logger = logging.getLogger(__name__)

SETTING_KEY = "console.completion_followup"
AI_KEY = "console.completion_followup.ai"
ENV_FORCE = "CCDB_COMPLETION_FOLLOWUP"
OF_PREFIX = "completion_followup.of."
RAN_PREFIX = "completion_followup.ran."
#: Backends whose CLI can branch a session (``--fork-session``). Resuming a session on any
#: other backend would *continue* the finished thread's own session, so they never fork.
FORKABLE_BACKENDS = frozenset({"claude"})
TITLE_PREFIX = "📝 Notes: "
TITLE_LIMIT = 100
#: The fresh path's excerpt: enough to see the ending, small enough for any model.
TAIL_MESSAGES = 8
TAIL_CHARS = 1_500
MAX_NOTES = 30

Opener = Callable[..., Awaitable[Any]]
Completer = Callable[[int], Awaitable[Any]]


def _forced() -> bool | None:
    raw = os.environ.get(ENV_FORCE, "").strip().lower()
    if raw in {"1", "true", "on", "yes"}:
        return True
    if raw in {"0", "false", "off", "no"}:
        return False
    return None


async def _get(repo: Any, key: str) -> str | None:
    if repo is None or not callable(getattr(repo, "get", None)):
        return None
    try:
        return await repo.get(key)
    except Exception:
        logger.exception("completion follow-up: cannot read setting %s", key)
        return None


async def active(repo: Any) -> bool:
    """Whether finishing a thread starts a follow-up right now."""
    forced = _forced()
    if forced is not None:
        return forced
    return str(await _get(repo, SETTING_KEY) or "").strip().lower() == "on"


async def chosen_ai(repo: Any) -> TurnAI | None:
    """The AI a person pinned for follow-ups; None = the finished thread's own AI."""
    raw = await _get(repo, AI_KEY)
    if not raw:
        return None
    try:
        return parse_turn_ai(json.loads(raw))
    except (json.JSONDecodeError, TurnAIError):
        logger.warning("completion follow-up: ignoring an invalid stored AI")
        return None


async def status(repo: Any) -> dict[str, Any]:
    """``{"enabled", "forced", "store", "ai"}`` for the Console's settings panel."""
    forced = _forced()
    ai = await chosen_ai(repo)
    return {
        "enabled": await active(repo),
        "forced": forced is not None,
        "store": repo is not None,
        "ai": None
        if ai is None
        else {"backend": ai.backend, "model": ai.model, "effort": ai.effort},
    }


@dataclass(frozen=True, slots=True)
class FollowupContext:
    """What the follow-up is told about the finished thread."""

    thread_id: int
    title: str
    workspace_path: str | None
    brief: str | None = None
    summary: str | None = None
    notes: tuple[str, ...] = ()
    tail: tuple[tuple[str, str], ...] = ()  # (author, text), oldest first


_RULES = """\
Do only this, then stop:
1. Find the Workspace entry: {where}
2. status.md: mark next actions this thread finished as [x]; add the next step it left behind
   (if any) to the next actions; set the `最終更新:` (last updated) line to {today}.
3. log.md: append one dated entry ({today}) saying what was done and what came out of it
   (PR/URL/file when there is one).
4. overview.md, or the goal node's own note (the folder's AGENTS.md or status.md): correct it
   only where its description of the current state is now wrong.
5. The daily note for {today}: one heading line with a wikilink and a one-line summary, as the
   Workspace instructions describe.
Rules:
- Write only Markdown notes in the Workspace. No pull requests, issues, comments, chat or Teams
  posts, mail, lounge posts, commits or pushes; no customer-facing or shared metadata at all.
- Do not continue the thread's own work, start other threads, or ask anything. Do not mark this
  conversation (no waiting/review/action/candidate/complete calls): the relay closes it when
  your turn ends.
- If the notes already match what happened, change nothing.
- Write in the language the notes are already written in.
End with a short list of the files you changed (or "no change")."""


def build_prompt(ctx: FollowupContext, *, fork: bool, today: str) -> str:
    """The follow-up's first message; *fork* says whether it already has the context."""
    where = (
        f"this thread is bound to `{ctx.workspace_path}` (a project, or a context when it has "
        "no project)."
        if ctx.workspace_path
        else "the thread is not bound to one. Decide from the conversation which project (or "
        "else context) this work served; if none clearly fits, change nothing."
    )
    head = (
        "[AUTOMATIC POST-COMPLETION NOTE UPDATE]\n"
        f'The person has marked the conversation "{ctx.title}" finished.\n'
    )
    if fork:
        head += (
            "You are a fork of that conversation, started by the relay. The original stays "
            "finished. Your only job is to make the Workspace notes match what actually "
            "happened in it.\n"
        )
    else:
        head += (
            "You are a new conversation started by the relay; the finished one's transcript is "
            "not available to you. Your only job is to make the Workspace notes match what "
            "actually happened, judged from the material below and the notes themselves.\n"
            + _material(ctx)
        )
    parts = [head, _RULES.format(where=where, today=today)]
    if ctx.brief:
        parts.append(ctx.brief.strip())
    return "\n\n".join(parts)


def _material(ctx: FollowupContext) -> str:
    lines = ["", "## The finished conversation"]
    if ctx.summary:
        lines.append(f"Summary: {ctx.summary}")
    if ctx.notes:
        lines.append("Notes it wrote (vault-relative):")
        lines.extend(f"- {n}" for n in ctx.notes[:MAX_NOTES])
    if ctx.tail:
        lines.append("Its last messages, oldest first:")
        for author, text in ctx.tail:
            body = text if len(text) <= TAIL_CHARS else text[:TAIL_CHARS] + " …"
            lines.append(f"--- {author}:\n{body}")
    return "\n".join(lines) + "\n"


def can_fork(record: Any, ai: TurnAI, home: Path | None) -> bool:
    """Whether the follow-up can branch *record*'s session on *ai*'s backend."""
    source = getattr(record, "backend", None) or "claude"
    if source not in FORKABLE_BACKENDS or ai.backend != source:
        return False
    try:
        return find_transcript(source, home or ambient_home(source), record.session_id) is not None
    except (OSError, ValueError):
        return False


def activity_mark(record: Any) -> str:
    """What a follow-up covered: the session and its last turn."""
    return f"{record.session_id}@{record.last_used_at}"


class CompletionFollowup:
    """Start (at most) one follow-up per finished stretch of a thread's work."""

    def __init__(
        self,
        *,
        settings: Any,
        session_repo: Any,
        host: Any,
        lineage_repo: Any,
        complete: Completer,
        session_home: Callable[[int, str | None], Awaitable[Path | None]],
    ) -> None:
        self._settings = settings
        self._repo = getattr(settings, "repo", None)
        self._sessions = session_repo
        self._host = host
        self._lineage = lineage_repo
        self._complete = complete
        self._session_home = session_home
        self._locks: dict[int, asyncio.Lock] = {}

    async def is_followup(self, thread_id: int) -> bool:
        return bool(await _get(self._repo, f"{OF_PREFIX}{thread_id}"))

    async def start(
        self, thread_id: int, gather: Callable[[], Awaitable[FollowupContext]]
    ) -> dict[str, Any] | None:
        """Start the follow-up for *thread_id*; None when this feature does not apply.

        Returns ``{"status": "started", "thread_id", "mode"}`` or ``{"status": "skipped",
        "reason"}``. *gather* is called only when a follow-up will start.
        """
        if self._host is None or self._repo is None or self._sessions is None:
            return None
        if not await active(self._repo):
            return None
        if await self.is_followup(thread_id):
            return {"status": "skipped", "reason": "follow-up"}
        if await is_session(self._repo, thread_id):
            # It wrote what the person agreed to; nothing else may change because it ended.
            return {"status": "skipped", "reason": "goal session"}
        lock = self._locks.setdefault(thread_id, asyncio.Lock())
        async with lock:
            record = await self._sessions.get(thread_id)
            if record is None:
                return {"status": "skipped", "reason": "no session"}
            mark = activity_mark(record)
            if await _get(self._repo, f"{RAN_PREFIX}{thread_id}") == mark:
                return {"status": "skipped", "reason": "no new turns"}
            # Claimed before the spawn: a second Done arriving meanwhile sees it.
            await self._repo.set(f"{RAN_PREFIX}{thread_id}", mark)
            try:
                return await self._launch(thread_id, record, await gather())
            except Exception:
                await self._repo.delete(f"{RAN_PREFIX}{thread_id}")
                raise

    async def _launch(self, thread_id: int, record: Any, ctx: FollowupContext) -> dict[str, Any]:
        ai = await chosen_ai(self._repo) or await self._source_ai(thread_id)
        home = await self._session_home(thread_id, record.backend)
        fork = await asyncio.to_thread(can_fork, record, ai, home)
        today = datetime.now().astimezone().date().isoformat()
        prompt = build_prompt(ctx, fork=fork, today=today)
        title = mark_spawned_thread_name(
            (TITLE_PREFIX + (ctx.title or str(thread_id)))[:TITLE_LIMIT],
            parent_thread_id=thread_id,
        )
        key_box: list[int] = []
        known = asyncio.Event()

        async def finished(result: str | None, error: str | None) -> None:
            # A failed turn stays open (its error is the thing to look at); one that ran closes.
            await known.wait()
            if error is None and key_box:
                try:
                    await self._complete(key_box[0])
                except Exception:
                    logger.exception("completion follow-up %s could not be closed", key_box[0])

        if fork:
            key, _ = await self._host.open_session(
                near=thread_id,
                title=title,
                prompt=prompt,
                resume=ResumeSession(
                    session_id=record.session_id,
                    origin="console",
                    fork=True,
                    working_dir=record.working_dir,
                    backend=record.backend,
                    summary=record.summary,
                ),
                ai=ai,
                parent_thread_id=thread_id,
                lineage_repo=self._lineage,
                result_sink=finished,
            )
        else:
            key = await self._host.spawn(
                prompt=prompt,
                title=title,
                parent_thread_id=thread_id,
                lineage_repo=self._lineage,
                result_sink=finished,
                ai=ai,
            )
        key_box.append(int(key))
        repo = self._repo
        assert repo is not None  # start() returned early without a store
        try:
            await repo.set(f"{OF_PREFIX}{key}", str(thread_id))
        finally:
            known.set()
        logger.info(
            "completion follow-up %s started for thread %s (%s, %s)",
            key,
            thread_id,
            "fork" if fork else "fresh",
            ai.backend,
        )
        return {"status": "started", "thread_id": str(key), "mode": "fork" if fork else "fresh"}

    async def _source_ai(self, thread_id: int) -> TurnAI:
        """The finished thread's own AI: the prompt cache is per model."""
        backend = await self._settings.current_backend(thread_id)
        return TurnAI(
            backend=backend,
            model=await self._settings.current_model(backend, thread_id),
            effort=await self._settings.current_effort(backend, thread_id),
        )
