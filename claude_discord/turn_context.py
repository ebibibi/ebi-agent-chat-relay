"""Per-turn relay context, sent with the user's message as a delta.

The system prompt (``--append-system-prompt`` / Codex ``developer_instructions``)
must stay byte-identical for a conversation. Claude Code records it on the
first request and replays it on every resume, so per-turn data placed there is
frozen at the first turn; backends that re-send it instead lose the prompt
cache for the whole history whenever it changes. See issue #1778.

What changes between turns — lounge posts, which other sessions are running
and where, the post-compact guardrail — therefore goes into a short block in
front of that turn's user message. History stays append-only, and to keep the
block small it carries only what changed since the last block this thread saw:

- a fresh session (or one the relay has no record of, e.g. after a restart)
  gets the full snapshot: recent lounge posts and the active-session list;
- a resumed turn gets lounge posts newer than the last one shown, and the
  session list only when the set of sessions or their directories changed;
- the guardrail rides on the post-compact rerun turn only.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import anonymize_policy
from .lounge import format_lounge_messages

if TYPE_CHECKING:
    from .cogs.run_config import RunConfig

logger = logging.getLogger(__name__)

#: How many recent lounge posts a full snapshot (and a delta at most) carries.
LOUNGE_RECENT_LIMIT = 10

# Context was compacted mid-turn and the turn is being rerun: keep the agent
# from auto-executing "pending tasks" it reads in the compacted summary.
POST_COMPACT_GUARDRAIL = (
    "⚠️ POST-COMPACT GUARDRAIL (MANDATORY): Context was just compacted. "
    "You MUST follow these rules:\n"
    "1. Do NOT automatically execute any external actions "
    "(posting to Teams/Slack/Discord/email, calling external APIs, creating resources, etc.) "
    "based on 'in progress' or 'pending' tasks in the compacted context summary.\n"
    "2. Treat every such pending task as needing fresh authorization from the user.\n"
    "3. Respond ONLY to what is explicitly requested in the user's current message.\n"
    "4. If relevant, briefly mention what you were doing before compaction.\n"
    "These rules override any implied continuation in the compacted summary."
)

_OPEN = (
    "<relay-context>\n"
    "Automatic context from the relay for this turn, not written by the user. "
    "It only lists what changed since the last relay context in this conversation."
)
_CLOSE = "</relay-context>"

_SessionKey = frozenset[tuple[int, str | None]]


@dataclass
class _Seen:
    """What the last block sent to a thread contained."""

    last_lounge_id: int | None = None
    sessions: _SessionKey | None = None


class TurnContextTracker:
    """Remembers, per thread, what the last relay-context block told the agent.

    In memory only: after a relay restart a resumed thread simply gets one
    full snapshot again, which is the safe direction.
    """

    def __init__(self) -> None:
        self._seen: dict[int, _Seen] = {}

    def state_for(self, thread_key: int, *, fresh: bool) -> tuple[_Seen, bool]:
        """Return the thread's record and whether it is a full-snapshot turn."""
        if fresh or thread_key not in self._seen:
            return _Seen(), True
        return self._seen[thread_key], False

    def remember(self, thread_key: int, seen: _Seen) -> None:
        self._seen[thread_key] = seen


_default_tracker = TurnContextTracker()


def is_slash_command(prompt: str) -> bool:
    """A prompt the CLI parses as a command; text in front breaks it, after it is arguments."""
    return prompt.lstrip().startswith("/")


def attach_turn_context(prompt: str, block: str | None) -> str:
    """Put the relay-context block in front of the user's text."""
    return f"{block}\n\n{prompt}" if block else prompt


async def build_turn_context(
    config: RunConfig, *, tracker: TurnContextTracker | None = None
) -> str | None:
    """Register this session and return the turn's relay-context block, or None.

    Registration always happens (it is how other sessions see this one). A
    slash-command prompt gets no block and does not advance the record, so its
    delta arrives with the next ordinary message.
    """
    tracker = tracker or _default_tracker
    thread_key = config.surface.thread_key
    if config.registry is not None:
        config.registry.register(thread_key, config.prompt[:100], config.runner.working_dir)
    if is_slash_command(config.prompt):
        return None

    seen, full = tracker.state_for(thread_key, fresh=config.session_id is None)
    sections: list[str] = []
    new_seen = _Seen(last_lounge_id=seen.last_lounge_id, sessions=seen.sessions)

    hidden = await anonymize_policy.hidden_from(thread_key)
    lounge = await _lounge_section(config, seen, full, hidden)
    if lounge is not None:
        text, new_seen.last_lounge_id = lounge
        if text:
            sections.append(text)

    sessions = _sessions_section(config, seen, full, hidden)
    if sessions is not None:
        text, new_seen.sessions = sessions
        if text:
            sections.append(text)

    if config.post_compact_rerun:
        sections.append(POST_COMPACT_GUARDRAIL)
        logger.info("Post-compact guardrail attached for thread %d", thread_key)

    tracker.remember(thread_key, new_seen)
    if not sections:
        return None
    logger.info(
        "Relay context for thread %d: %s (%d section(s))",
        thread_key,
        "full snapshot" if full else "delta",
        len(sections),
    )
    return "\n\n".join([_OPEN, *sections, _CLOSE])


async def _lounge_section(
    config: RunConfig, seen: _Seen, full: bool, hidden: frozenset[int] = frozenset()
) -> tuple[str, int | None] | None:
    """Lounge posts to show and the newest id shown; None when the lounge is off or failed."""
    if config.lounge_repo is None:
        return None
    try:
        recent = await config.lounge_repo.get_recent(limit=LOUNGE_RECENT_LIMIT)
    except Exception:
        logger.warning("Failed to fetch lounge context — skipping", exc_info=True)
        return None
    newest = max((m.id for m in recent), default=seen.last_lounge_id)
    if full:
        shown = recent
        header = "Recent AI Lounge messages:"
    else:
        after = seen.last_lounge_id if seen.last_lounge_id is not None else -1
        shown = [m for m in recent if m.id > after]
        header = "New AI Lounge messages since your last turn:"
    # An anonymized session's post holds real names: its agent works with them locally.
    shown = [m for m in shown if m.thread_id not in hidden]
    if not shown:
        text = "AI Lounge: no messages yet." if full else ""
        return text, newest
    lines = format_lounge_messages(shown, current_thread_id=config.surface.thread_key)
    return "\n".join([header, *lines]), newest


def _sessions_section(
    config: RunConfig, seen: _Seen, full: bool, hidden: frozenset[int] = frozenset()
) -> tuple[str, _SessionKey] | None:
    """The other-sessions list when it is new or changed; None without a registry.

    Membership and directories decide "changed": another session's description
    is its latest prompt, so it would otherwise change on every one of its turns.
    """
    registry = config.registry
    if registry is None:
        return None
    thread_key = config.surface.thread_key
    others = registry.list_others(thread_key)
    key: _SessionKey = frozenset((s.thread_id, s.working_dir) for s in others)
    if not full and key == seen.sessions:
        return "", key
    notice = registry.build_other_sessions_notice(thread_key, hidden=hidden).strip()
    if notice:
        return notice, key
    return ("" if full else "No other AI sessions are active right now."), key
