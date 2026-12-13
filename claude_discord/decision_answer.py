"""What reaches the agent when the person answers on a card (#1946).

The Console used to send the button's text ("OK — merge it") as an ordinary reply. Two
things went wrong: a choice that needed a value (another day, which year) could not carry
one, and an agent that received a short label asked what exactly to do. So a tap now sends
*what* was chosen — the option's index, a value, a comment — and the relay writes the answer
from the stored card: the label, the effect the agent itself promised, the value and the
comment. The agent is told that this is the whole instruction.

The person's own free-text answer is not touched: it may be a question back, and the agent
must read it as one.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

MAX_VALUE = 2000
MAX_COMMENT = 2000
_JA = re.compile(r"[぀-ヿ㐀-鿿]")


@dataclass(frozen=True)
class Choice:
    """What the person did on the card: which options, what value, which comment."""

    options: tuple[int, ...] = ()
    value: str = ""
    comment: str = ""


def read_choice(raw: Any, card: Mapping[str, Any]) -> Choice | None:
    """The ``choice`` of a reply, checked against *card*; ``None`` if it is not one.

    *card* is the stored card (``DecisionRequest.as_dict()["card"]``). An index outside the
    card, a multi-select index on a one-tap card, or an empty answer is not a choice: the
    reply then goes through as the text the Console sent.
    """
    if not isinstance(raw, Mapping):
        return None
    options = card.get("options") or []
    picked = raw.get("options", [])
    if isinstance(picked, int) and not isinstance(picked, bool):
        picked = [picked]
    if not isinstance(picked, list) or not all(
        isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(options) for i in picked
    ):
        return None
    picked = list(dict.fromkeys(picked))
    if len(picked) > 1 and card.get("type") != "multi":
        return None
    value = raw.get("value", "")
    comment = raw.get("comment", "")
    if not isinstance(value, str) or not isinstance(comment, str):
        return None
    value, comment = value.strip()[:MAX_VALUE], comment.strip()[:MAX_COMMENT]
    if not picked and not value:
        return None
    return Choice(tuple(picked), value, comment)


def compose_answer(card: Mapping[str, Any], choice: Choice) -> str:
    """The reply the thread shows and the agent reads: complete, in the card's language."""
    title = str(card.get("title") or "")
    ja = bool(_JA.search(title))
    options = card.get("options") or []
    chosen = [options[i] for i in choice.options]
    labels = ("、" if ja else ", ").join(str(o.get("label", "")) for o in chosen)
    head = labels or choice.value
    lines = [f"「{title}」への回答: {head}" if ja else f'Answer to "{title}": {head}']
    for option in chosen:
        effect = str(option.get("effect") or "")
        if effect and effect != option.get("label"):
            prefix = f"{option.get('label')}: " if len(chosen) > 1 else ""
            lines.append(f"→ {prefix}{effect}")
    if choice.value and labels:
        lines.append(f"{'入力' if ja else 'Value'}: {choice.value}")
    if choice.comment:
        lines.append(f"{'ひとこと' if ja else 'Note'}: {choice.comment}")
    return "\n".join(lines)


#: Added to the closed-card note when the answer came from the card's own controls.
COMPLETE_ANSWER_NOTE = (
    " The person answered on the card itself: the message below is the complete instruction"
    " (the choice, the effect you wrote for it, and any value or comment). Do exactly that"
    " now, within that scope, without asking for confirmation again. A comment adds a"
    " condition; follow it too. Ask again only if something new comes up that the card did"
    " not cover, and then with a new card."
)
