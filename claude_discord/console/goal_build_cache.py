"""Share the last Goals calculation between polls of one Console."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from ..timestamps import parse_timestamp
from . import goals as gl

# A thread can leave the current or previous activity window, become quiet,
# disappear from recent work or stop counting towards progress, without a write.
_WINDOWS = sorted(
    {
        gl.RECENT_DONE,
        timedelta(days=gl.QUIET_DAYS),
        timedelta(days=gl.ACTIVITY_DAYS),
        timedelta(days=2 * gl.ACTIVITY_DAYS),
        *(timedelta(days=d) for d in gl.PROGRESS_WINDOWS),
    }
)


def _next_change(
    items: list[dict[str, Any]], human_at: dict[str, str] | None, now: datetime
) -> datetime:
    """First instant a rolling count could change. The upper bounds are inclusive."""
    expires = datetime.max.replace(tzinfo=UTC)
    stamps = {item.get(key) for item in items for key in ("created_at", "last_activity_at")}
    if human_at:
        stamps.update(human_at.values())
    for value in stamps:
        stamp = parse_timestamp(value)
        if stamp is None:
            continue
        if stamp > now:
            expires = min(expires, stamp)
            continue
        age = now - stamp
        for window in _WINDOWS:
            if age <= window:
                expires = min(expires, stamp + window + datetime.resolution)
                break
    return expires


class GoalBuildCache:
    """One result per route. Only worker threads take the lock, never the event loop.

    Compare the actual bound rows and resolved inputs, so unrelated database writes
    don't evict the result and edits outside the Console are visible on the next read.
    Treat the returned screen as shared when adding per-request data.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last: tuple[Any, datetime, datetime, dict[str, Any]] | None = None

    def get(
        self,
        items: list[dict[str, Any]],
        human_at: dict[str, str] | None,
        inputs: tuple[Any, ...],
        now: datetime,
        build: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        key = (items, human_at, inputs)
        with self._lock:
            if self._last is not None:
                previous, start, expires, value = self._last
                if start <= now < expires and previous == key:
                    return value
            value = build()
            self._last = (key, now, _next_change(items, human_at, now), value)
            return value
