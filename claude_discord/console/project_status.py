"""A project's state, read from the ``status:`` key of its status.md frontmatter.

One vocabulary, decided for the Workspace (2026-12-14), so the goal tree, its check and any
other reader agree on what a project's ``status:`` means:

* ``planning`` — being thought out, not yet worked on in earnest
* ``active`` — the person moves it forward now
* ``waiting`` — the ball is with someone else (a reply, a contract) or a fixed date
* ``maintenance`` — finished and running; the person acts when asked
* ``paused`` — stopped by the person's own choice
* ``completed`` — over (handed over included), waiting to be archived

Older words are read as one of these: ``someday`` is ``paused``; ``done`` and the other
words that already meant "over" (the check's former list) are ``completed``. An unknown value
or no value at all reads as ``active`` and carries a note, so the check can warn about it.
"""

from __future__ import annotations

from typing import Any

PLANNING = "planning"
ACTIVE = "active"
WAITING = "waiting"
MAINTENANCE = "maintenance"
PAUSED = "paused"
COMPLETED = "completed"

#: Every state, in the order the screen lists them (moving first, then the quiet ones).
STATES = (PLANNING, ACTIVE, WAITING, MAINTENANCE, PAUSED, COMPLETED)
#: States the goal tree shows by default ("what moves").
MOVING = frozenset({PLANNING, ACTIVE, WAITING})

#: Older or other words for a state.
ALIASES: dict[str, str] = {
    "someday": PAUSED,
    "done": COMPLETED,
    "complete": COMPLETED,
    "archived": COMPLETED,
    "closed": COMPLETED,
    "stopped": COMPLETED,
    "cancelled": COMPLETED,
    "完了": COMPLETED,
}

#: Notes on how a value was read: an old word, an unknown word, no value.
LEGACY = "legacy"
UNKNOWN = "unknown"
UNSET = "unset"


def read(raw: Any) -> dict[str, Any]:
    """``{"state", "raw", "note"}`` for one ``status:`` value (already lower-cased or not).

    ``note`` is None for a word of the vocabulary, :data:`LEGACY` for an older word,
    :data:`UNKNOWN` for anything else and :data:`UNSET` when there is no value.
    """
    value = str(raw).strip().strip("'\"").lower() if raw is not None else ""
    if not value:
        return {"state": ACTIVE, "raw": None, "note": UNSET}
    if value in STATES:
        return {"state": value, "raw": value, "note": None}
    if value in ALIASES:
        return {"state": ALIASES[value], "raw": value, "note": LEGACY}
    return {"state": ACTIVE, "raw": value, "note": UNKNOWN}


def tally(states: list[str]) -> dict[str, int]:
    """How many of each state, only the ones present, in :data:`STATES` order."""
    return {s: n for s in STATES if (n := states.count(s))}
