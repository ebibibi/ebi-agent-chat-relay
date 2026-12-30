"""No finished turn leaves a conversation without a next step (#2789, ADR-0059).

Once a turn is over, the conversation must be in exactly one of three states: it
needs the person (an open card, an error), it is finished (done, or proposed as
finished), or it resumes by itself (:mod:`claude_discord.resumption`). When a turn
ends in none of them:

1. the relay resumes the same session **once** and asks the agent to choose one;
2. if that did not settle it, the relay sends the person a card itself.

The relay never completes the conversation: only the agent proposes that, and only a
person (or evidence, ADR-0002) confirms it. Nothing here looks for old conversations:
it runs at the end of a turn and nowhere else, so turning it on touches nothing that
stopped before.

This module holds the wording and the hook; the facts live with the control-plane API
(:mod:`claude_discord.ext.turn_settlement_api`), which installs itself here. Without a
running API there is nobody to ask, and turns end as they did before.

``CCDB_SETTLE_TURNS=0`` (or ``off``/``false``/``no``) turns it off.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable
from typing import Protocol

from . import live_runs
from .decision_accept import Fallback, is_japanese
from .decision_repair import trim
from .decision_request import MAX_DETAIL_PART, MAX_TITLE, MIN_TITLE, DecisionRequestSpec, Option

__all__ = [
    "BROKE_OFF",
    "ENV_VAR",
    "NEXT_STEP_HEADER",
    "REASON_NOT_STARTED",
    "REASON_STOPPED",
    "REASON_UNDECIDED",
    "TurnSettler",
    "build_next_step_prompt",
    "clear_settler",
    "enabled",
    "next_step_choices",
    "next_step_card",
    "set_settler",
    "settle_left",
    "settler",
]

logger = logging.getLogger(__name__)

ENV_VAR = "CCDB_SETTLE_TURNS"
NEXT_STEP_HEADER = "[NEXT STEP NOT SET — automatic follow-up]"

#: Said when the agent's process ended without reporting a result and nobody stopped it.
BROKE_OFF = "The turn broke off: the agent's process ended without saying how it finished."

#: The agent was asked and still did not say.
REASON_UNDECIDED = "undecided"
#: A person pressed Stop: asking the agent would restart what they just stopped.
REASON_STOPPED = "stopped"
#: The conversation was opened without starting its agent (``auto_start: false``).
REASON_NOT_STARTED = "not_started"


def enabled() -> bool:
    """On unless the deployment turned it off."""
    return os.environ.get(ENV_VAR, "").strip().lower() not in {"0", "off", "false", "no"}


class TurnSettler(Protocol):
    """What the end of a turn asks of the control plane."""

    async def settled(self, thread_id: int, *, since: float | None) -> bool:
        """Whether somebody or something has the next move. *since*: when the turn began."""
        ...

    async def settle_with_card(self, thread_id: int, reason: str) -> bool:
        """Send the person a card for *thread_id*; False when it could not be marked."""
        ...

    async def show_outcome(self, thread_id: int, outcome: str) -> bool:
        """Mark a conversation whose own surface cannot show an outcome."""
        ...

    async def work_continues(self, thread_id: int) -> None:
        """Take 🏁 off *thread_id*: it just arranged for more work."""
        ...


_settler: TurnSettler | None = None


def set_settler(settler: TurnSettler | None) -> None:
    """Install the control plane's settler (the API server does)."""
    global _settler  # noqa: PLW0603
    _settler = settler


def clear_settler(settler: TurnSettler) -> None:
    """Uninstall *settler*, unless another server has installed its own since."""
    global _settler  # noqa: PLW0603
    if _settler is settler:
        _settler = None


def settler() -> TurnSettler | None:
    """The installed settler, or None when there is none or the feature is off."""
    return _settler if enabled() else None


async def settle_left(thread_ids: Iterable[int]) -> None:
    """Conversations whose promised continuation was called off: a card where nothing else holds.

    One with a turn running is left alone; the end of that turn settles it.
    """
    current = settler()
    if current is None:
        return
    for thread_id in thread_ids:
        if live_runs.get(thread_id) is not None:
            continue
        try:
            if not await current.settled(thread_id, since=None):
                await current.settle_with_card(thread_id, REASON_UNDECIDED)
        except Exception:
            logger.exception("thread %d could not be settled", thread_id)


# -- asking the agent ------------------------------------------------------------------


def next_step_choices(*, waits_available: bool) -> str:
    """The three states, as the agent sets them."""
    later = (
        "register what will wake you: a wait (POST /api/waits) or a scheduled task "
        "with this thread's thread_id"
        if waits_available
        else "register a scheduled task with this thread's thread_id"
    )
    return (
        "- Finished, nothing left for you or for them: mark it as a completion candidate "
        '(/candidate, see "Finishing a Thread").\n'
        "- The person has to answer, look at something or do something: send it as a card on "
        'the matching marker (/waiting, /review or /action, see "Asking the user").\n'
        f"- Something outside has to finish first, or it is for later: {later}."
    )


def build_next_step_prompt(*, waits_available: bool) -> str:
    """The one automatic follow-up. Framed so it is never mistaken for the human."""
    return (
        f"{NEXT_STEP_HEADER}\n"
        "This is NOT from your human; the relay sends it once and never again for this turn.\n"
        "Your turn ended without saying what happens next, so this conversation would look "
        "stopped. Set exactly one of these now:\n"
        f"{next_step_choices(waits_available=waits_available)}\n"
        "If you stopped halfway through work you were already asked to do, finish it first. "
        "Otherwise do not start new work. Do not repeat your previous reply; end the turn "
        "with one short line."
    )


# -- asking the person -----------------------------------------------------------------

_TEXT = {
    "ja": {
        "title": {
            REASON_UNDECIDED: "この会話の次を決めてください",
            REASON_STOPPED: "停止した会話をどうするか決めてください",
            REASON_NOT_STARTED: "この依頼を始めるか決めてください",
        },
        "context": {
            REASON_UNDECIDED: "AIが、終わったのか続きがあるのかを言わずに止まりました。",
            REASON_STOPPED: "途中で停止しました。続きは行われていません。",
            REASON_NOT_STARTED: "会話は作られましたが、AIはまだ始めていません。",
        },
        "go": {
            REASON_UNDECIDED: ("続きを進める", "残りを確かめ、頼まれた範囲の続きを進める"),
            REASON_STOPPED: ("続きから再開する", "止めたところから、頼まれた範囲の続きを進める"),
            REASON_NOT_STARTED: ("始める", "最初の投稿のとおりに作業を始める"),
        },
        "finish": ("完了にする", "新しい作業はせず、この会話を完了にする。あとで再開できる"),
        "deadline": "期限なし（答えるまでこのまま待ちます）",
        "named": "「{}」の次を決めてください",
    },
    "en": {
        "title": {
            REASON_UNDECIDED: "Decide what happens next here",
            REASON_STOPPED: "Decide what to do with the stopped work",
            REASON_NOT_STARTED: "Decide whether to start this",
        },
        "context": {
            REASON_UNDECIDED: "The agent stopped without saying whether it is finished.",
            REASON_STOPPED: "The work was stopped partway. Nothing has continued since.",
            REASON_NOT_STARTED: "The conversation was opened, but the agent has not started.",
        },
        "go": {
            REASON_UNDECIDED: ("Carry on", "Check what is left and continue what was asked"),
            REASON_STOPPED: ("Resume", "Continue what was asked from where it stopped"),
            REASON_NOT_STARTED: ("Start", "Start the work described in the first post"),
        },
        "finish": ("Mark it complete", "No new work; complete this conversation. Can be reopened"),
        "deadline": "No deadline (it waits for your answer)",
        "named": "Decide what is next for “{}”",
    },
}


def next_step_card(reason: str, fallback: Fallback) -> DecisionRequestSpec:
    """The relay's own card, for a conversation nobody gave a next step. Always valid."""
    japanese = is_japanese(fallback.last_message, fallback.thread_name)
    words = _TEXT["ja" if japanese else "en"]
    name = " ".join(fallback.thread_name.split())
    title = words["title"][reason]
    if len(name) >= MIN_TITLE:
        room = MAX_TITLE - len(words["named"]) + len("{}")
        title = words["named"].format(trim(name, room))
    context = words["context"][reason]
    detail = {"ask": title, "about": context, "deadline": words["deadline"]}
    if fallback.last_message.strip():
        detail["now"] = trim(fallback.last_message.strip(), MAX_DETAIL_PART)
    return DecisionRequestSpec(
        kind="waiting",
        key="",
        title=title,
        context=context,
        options=(Option(*words["go"][reason]), Option(*words["finish"])),
        deadline=words["deadline"],
        detail=detail,
    )
