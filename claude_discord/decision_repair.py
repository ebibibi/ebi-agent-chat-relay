"""Repairs the relay makes to a decision request instead of refusing it (#1909).

The format check in :mod:`claude_discord.decision_request` refused about a quarter of the
requests agents sent, most of them by a few characters: a card of 321 characters against a
limit of 300, a context of 145 against 140. Each refusal costs the agent a rewrite, and an
agent that is refused twice tends to stop sending cards and write the question in prose.

So before the check, the relay repairs what it can without changing what the card says, and
reports every repair as a warning for the agent:

* a line break in a one-line field becomes a space;
* a line a little over its limit is cut with an ellipsis (the full text belongs in detail);
* a card a little over its total is cut from its longest context or effect lines;
* detail parts that are plain copies of the card (ask, about, choices, recommendation,
  deadline) are filled in from the card, before any cutting, so they keep the full text;
* a single choice on a card that proceeds unanswered is marked as the recommendation.

What only the agent knows (``now``, ``materials``), which choice to recommend among several,
and anything far over a limit are never invented or cut: those are still refused. The input
is never changed in place; a body the repairs do not understand passes through unchanged for
the validator to refuse.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from .decision_request import (
    MAX_CARD_CHARS,
    MAX_CONTEXT,
    MAX_DEADLINE,
    MAX_EFFECT,
    MAX_LABEL,
    MAX_TITLE,
)

ELLIPSIS = "…"
#: A card may run this far over :data:`MAX_CARD_CHARS` and still be cut by the relay. The
#: refusals measured before this change ran a median of 21 and a 90th percentile of 71 over.
MAX_CARD_TRIM = 60
#: A context or effect line is never cut below this, so a cut card still says something.
_FLOOR = {"context": 40, "effect": 20}
_LIMITS = {"title": MAX_TITLE, "context": MAX_CONTEXT, "deadline": MAX_DEADLINE}
_OPTION_LIMITS = {"label": MAX_LABEL, "effect": MAX_EFFECT}


def repair_request(body: Any, *, kind: str) -> tuple[Any, list[str]]:
    """*body* with the safe repairs made, and one warning per repair.

    *kind* is the request's kind (``waiting``, ``review``, ``action``).
    """
    if not isinstance(body, Mapping):
        return body, []
    fixed: dict[str, Any] = copy.deepcopy(dict(body))
    warnings: list[str] = []
    _join_lines(fixed, warnings)
    _fill_detail(fixed, warnings)
    _trim_lines(fixed, warnings)
    _trim_card(fixed, warnings)
    _recommend_single(fixed, kind, warnings)
    return fixed, warnings


def trim(text: str, limit: int) -> str:
    """*text* cut to *limit* characters, ending with an ellipsis when cut."""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + ELLIPSIS


def _options(body: Mapping[str, Any]) -> list[dict[str, Any]]:
    value = body.get("options")
    if not isinstance(value, list):
        return []
    return [entry for entry in value if isinstance(entry, dict)]


def _lines(body: dict[str, Any]) -> list[tuple[str, dict[str, Any], str, int]]:
    """Every one-line field of the card: (name, owner, key, limit)."""
    out = [(name, body, name, limit) for name, limit in _LIMITS.items()]
    for index, option in enumerate(_options(body)):
        for key, limit in _OPTION_LIMITS.items():
            out.append((f"options[{index}].{key}", option, key, limit))
    return [entry for entry in out if isinstance(entry[1].get(entry[2]), str)]


def _join_lines(body: dict[str, Any], warnings: list[str]) -> None:
    for name, owner, key, _ in _lines(body):
        text = owner[key].strip()
        if "\n" in text:
            owner[key] = " ".join(text.split())
            warnings.append(f"{name} had line breaks; they became spaces")


def _tolerance(limit: int) -> int:
    return max(4, limit // 4)


def _trim_lines(body: dict[str, Any], warnings: list[str]) -> None:
    for name, owner, key, limit in _lines(body):
        text = owner[key].strip()
        if limit < len(text) <= limit + _tolerance(limit):
            owner[key] = trim(text, limit)
            warnings.append(
                f"{name} was {len(text)} characters; the relay cut it to {limit} with "
                f"{ELLIPSIS}. Keep the full text in detail"
            )


def _card_total(body: dict[str, Any]) -> int:
    return sum(len(owner[key].strip()) for _, owner, key, _ in _lines(body))


def _trim_card(body: dict[str, Any], warnings: list[str]) -> None:
    before = _card_total(body)
    over = before - MAX_CARD_CHARS
    if not 0 < over <= MAX_CARD_TRIM:
        return
    cuttable = [
        (name, owner, key, _FLOOR[key if key == "effect" else "context"])
        for name, owner, key, _ in _lines(body)
        if key in ("context", "effect")
    ]
    if not cuttable:
        return
    cut: list[str] = []
    while over > 0:
        name, owner, key, floor = max(cuttable, key=lambda c: len(c[1][c[2]].strip()))
        text = owner[key].strip()
        room = len(text) - floor
        if room <= 0:
            return  # Leaves the card as it was cut so far; the check refuses it.
        owner[key] = trim(text, len(text) - min(over, room))
        over -= len(text) - len(owner[key])
        if name not in cut:
            cut.append(name)
    warnings.append(
        f"The card was {before} characters; the relay cut {', '.join(cut)} with {ELLIPSIS} to "
        f"keep it within {MAX_CARD_CHARS}. Keep the full text in detail"
    )


def _option_line(option: Mapping[str, Any]) -> str | None:
    label, effect = option.get("label"), option.get("effect")
    if not isinstance(label, str) or not isinstance(effect, str):
        return None
    return f"{label.strip()}: {effect.strip()}"


def _from_card(body: dict[str, Any]) -> dict[str, str]:
    """The detail parts the card already states, at full length."""
    parts: dict[str, str] = {}
    for part, field in (("ask", "title"), ("about", "context"), ("deadline", "deadline")):
        value = body.get(field)
        if isinstance(value, str) and value.strip():
            parts[part] = value.strip()
    options = _options(body)
    lines = [_option_line(o) for o in options]
    if options and all(lines):
        parts["choices"] = "\n".join(f"- {line}" for line in lines)
        marked = [line for o, line in zip(options, lines, strict=True) if o.get("recommended")]
        if len(marked) == 1:
            parts["recommendation"] = str(marked[0])
    return parts


def _fill_detail(body: dict[str, Any], warnings: list[str]) -> None:
    detail = body.get("detail")
    if detail is None:
        # Since #1946 the detail may be left out entirely: the card states its own parts.
        detail = body["detail"] = {}
    if not isinstance(detail, dict):
        return
    filled = []
    for part, text in _from_card(body).items():
        current = detail.get(part)
        if current is None or (isinstance(current, str) and not current.strip()):
            detail[part] = text
            filled.append(f"detail.{part}")
    if filled:
        warnings.append(
            f"{', '.join(filled)} {'was' if len(filled) == 1 else 'were'} left out; the relay "
            "copied the card's own text there"
        )


def _recommend_single(body: dict[str, Any], kind: str, warnings: list[str]) -> None:
    options = _options(body)
    if body.get("if_no_answer") is None or kind == "action" or len(options) != 1:
        return
    if options[0].get("recommended") in (None, False):
        options[0]["recommended"] = True
        warnings.append(
            "options[0] was the only choice and if_no_answer needs a recommendation; the "
            "relay marked it recommended"
        )
