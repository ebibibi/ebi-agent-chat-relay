"""One investigation per failure, whichever way it was reported (#1947).

A sender may report the same failure twice: as an ``alert`` core event
(``POST /api/events``, investigated by :class:`EventInvestigationCog`) and as an
``incident`` notice (``POST /api/notify`` with ``kind``, investigated by the notice
router). Each path would open its own thread. This in-process ledger lets them
find each other by the text of the failure:

- an ``incident`` notice records the text it was routed with;
- an ``alert`` from outside a chat waits a short grace period and is not
  investigated when an ``incident`` with the same text arrived around it — the
  notice path has the ``key``, the cooldown and the open-thread cap, so it wins;
- an ``alert`` that was investigated anyway records its thread, and an
  ``incident`` with the same text that arrives later is added to that thread
  instead of opening another.

The two bodies differ in markup (one may carry a mention, a status emoji, or be
cut at a length limit), so texts are compared by :func:`fingerprint`: symbols,
marks and spacing removed, and only the start kept.
"""

from __future__ import annotations

import os
import time
import unicodedata
from dataclasses import dataclass

__all__ = ["IncidentLedger", "alert_grace_seconds", "fingerprint", "incident_ledger"]

#: Characters of the normalised text that identify a failure.
FINGERPRINT_CHARS = 200
#: How long an entry is remembered.
DEFAULT_WINDOW_SECONDS = 600
DEFAULT_ALERT_GRACE_SECONDS = 15
#: Unicode categories dropped before comparing: symbols (emoji), marks
#: (variation selectors), format characters, punctuation.
_DROPPED = ("S", "M", "C", "P")


def fingerprint(text: str) -> str:
    """A comparable form of *text*: NFKC, no symbols or punctuation, one space, lowercase."""
    normal = unicodedata.normalize("NFKC", text)
    kept = "".join(" " if ch.isspace() else ch for ch in normal if not _dropped(ch))
    return " ".join(kept.lower().split())[:FINGERPRINT_CHARS]


def _dropped(ch: str) -> bool:
    return not ch.isspace() and unicodedata.category(ch)[0] in _DROPPED


def alert_grace_seconds(env: dict[str, str] | None = None) -> float:
    """``CCDB_ALERT_NOTICE_GRACE_SECONDS``: how long an API alert waits for its notice."""
    raw = (os.environ if env is None else env).get("CCDB_ALERT_NOTICE_GRACE_SECONDS", "")
    try:
        value = float(raw) if raw.strip() else DEFAULT_ALERT_GRACE_SECONDS
    except ValueError:
        return DEFAULT_ALERT_GRACE_SECONDS
    return max(0.0, value)


@dataclass
class _Entry:
    at: float
    thread_id: int | None = None


class IncidentLedger:
    """Recent failures by fingerprint, for both reporting paths. Not persisted."""

    def __init__(self, window_seconds: float = DEFAULT_WINDOW_SECONDS) -> None:
        self.window = window_seconds
        self._notices: dict[str, _Entry] = {}
        self._alerts: dict[str, _Entry] = {}

    def note_incident(self, text: str) -> None:
        """An ``incident`` notice with *text* was routed."""
        self._put(self._notices, text, None)

    def incident_seen(self, text: str) -> bool:
        """Whether an ``incident`` notice with *text* was routed within the window."""
        return self._get(self._notices, text) is not None

    def note_alert(self, text: str, thread_id: int) -> None:
        """An ``alert`` with *text* is investigated in *thread_id*."""
        self._put(self._alerts, text, thread_id)

    def alert_thread(self, text: str) -> int | None:
        """The thread investigating an ``alert`` with *text* within the window, if any."""
        entry = self._get(self._alerts, text)
        return None if entry is None else entry.thread_id

    def _put(self, table: dict[str, _Entry], text: str, thread_id: int | None) -> None:
        key = fingerprint(text)
        if not key:
            return
        self._expire(table)
        table[key] = _Entry(time.monotonic(), thread_id)

    def _get(self, table: dict[str, _Entry], text: str) -> _Entry | None:
        key = fingerprint(text)
        if not key:
            return None
        self._expire(table)
        return table.get(key)

    def _expire(self, table: dict[str, _Entry]) -> None:
        cutoff = time.monotonic() - self.window
        for key in [k for k, e in table.items() if e.at < cutoff]:
            del table[key]


def incident_ledger(host: object) -> IncidentLedger:
    """The ledger that belongs to *host* (the bot), created on first use."""
    ledger = getattr(host, "incident_ledger", None)
    if isinstance(ledger, IncidentLedger):
        return ledger
    ledger = IncidentLedger()
    setattr(host, "incident_ledger", ledger)  # noqa: B010 - the host is an attribute bag
    return ledger
