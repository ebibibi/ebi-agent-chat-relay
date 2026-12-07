"""What a goal is aiming at in numbers, and what the person is putting their time into now.

Two labelled bullets of a goal in the goals note (ADR-0039)::

    - **指標**: 指名相談 0 / 月1件（前回 1）
    - いまの注力: 2️⃣ YouTube D枠を月1本

A metric line is ``<name> <current> / <target>``; an optional ``(前回 <value>)`` at the end
gives the value before it, from which the change is worked out when both are numbers. The
note keeps no history of its own, so the person (or an agent) writes the previous value when
they update the current one. Nothing is fetched: a metric is exactly what the note says.

Pure functions over text that ``goals.plain`` has already reduced to what a person reads.
"""

from __future__ import annotations

import re
from typing import Any

#: Metric lines read per goal; the first leads the goal's row.
MAX_METRICS = 3
MAX_TEXT = 120
MAX_FOCUS = 200

_PREVIOUS = re.compile(
    r"\s*[（(]\s*(?:前回|prev(?:ious)?|last)\s*[:：]?\s*([^）)]+?)\s*[）)]\s*$", re.IGNORECASE
)
_SLASH = re.compile(r"\s*[/／]\s*")
_NUMBER = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")


def number(text: str | None) -> float | None:
    """The first number written in *text* (``1,234`` reads as 1234), or None."""
    match = _NUMBER.search(text or "")
    if not match:
        return None
    try:
        return float(match[0].replace(",", ""))
    except ValueError:
        return None


def _tidy(value: float) -> int | float:
    return int(value) if value == int(value) else round(value, 2)


def metric(text: str) -> dict[str, Any] | None:
    """One metric line read as ``{name, current, target, previous, delta, text}``.

    A line without ``/`` is kept as its name alone (current and target None), so a metric
    written loosely still shows; ``delta`` is set only when current and previous are numbers.
    """
    text = " ".join(text.split())[:MAX_TEXT]
    if not text:
        return None
    previous = None
    found = _PREVIOUS.search(text)
    if found:
        previous = found[1].strip()
        text = text[: found.start()].strip()
    slashes = list(_SLASH.finditer(text))
    name, current, target = text, None, None
    if slashes:
        cut = slashes[-1]
        left, target = text[: cut.start()].strip(), text[cut.end() :].strip() or None
        head, _, last = left.rpartition(" ")
        if last and number(last) is not None:
            name, current = head.strip(), last
        else:
            name = left
    now, before = number(current), number(previous)
    delta = _tidy(now - before) if now is not None and before is not None else None
    return {
        "name": name,
        "current": current,
        "target": target,
        "previous": previous,
        "delta": delta,
        "text": " ".join(text.split()),
    }


def metrics(values: list[str]) -> list[dict[str, Any]]:
    """The goal's metric lines, in the note's order, up to MAX_METRICS."""
    out = [m for m in (metric(v) for v in values) if m is not None]
    return out[:MAX_METRICS]


def focus(values: list[str]) -> str | None:
    """What the goal's "いまの注力" lines say, joined, or None when it has none."""
    text = " / ".join(" ".join(v.split()) for v in values if v.strip())
    if not text:
        return None
    return text if len(text) <= MAX_FOCUS else text[: MAX_FOCUS - 1] + "…"
