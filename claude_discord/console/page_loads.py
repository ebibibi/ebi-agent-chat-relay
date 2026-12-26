"""One small record per opening of the Console, reported by the browser (#2532).

``POST /api/timing``
    What ``static/timing.js`` measured: milliseconds from the start of the navigation to the
    first byte, the scripts being ready, the first board answer and the first screen being drawn
    (null: the page was closed before that), and the slowest API calls by route pattern.

``GET /api/timing``
    Percentiles of those records and of the server's own measurements (``timing.py``) as JSON.

Only numbers and names from a fixed list are stored; any other name becomes ``other``. The
records are kept in a small file of their own: one more row in the session database would make
the Console rebuild its board.

Authentication, the CSRF header and the change rate limit are applied by the Console
middleware before these handlers run.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from aiohttp import web

from .http_helpers import error_response as _error
from .http_helpers import settings_body
from .timing import RequestTimer, percentiles, route_name

__all__ = ["PageLoadLog", "TimingRoutes", "parse_load", "summarize_loads"]

logger = logging.getLogger(__name__)

#: Records kept; the file holds at most twice as many between two rewrites.
KEEP = 500
SUMMARY_DAYS = 7
RECENT = 20
#: Longer than this is a page left behind a sleeping computer, not a measurement.
MAX_MS = 600_000
MAX_CALLS = 5
OTHER = "other"
STEPS = ("ttfb", "ready", "board", "drawn")
TYPES = frozenset({"navigate", "reload", "back_forward"})
#: The built-in views of static/app.js. A page or a saved view has a name somebody chose.
VIEWS = frozenset(
    {"goals", "focus", "me", "candidate", "ai", "todo", "idle", "recent", "tree", "snoozed"}
    | {"done", "secretary"}
)


def _milliseconds(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= MAX_MS:
        raise ValueError(f"times must be milliseconds from 0 to {MAX_MS}, or null")
    return round(value)


def _name(value: Any, known: frozenset[str]) -> str:
    if not isinstance(value, str):
        raise ValueError("names must be text")
    return value if value in known else OTHER


def _call(raw: Any, routes: frozenset[str]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("each call must be an object")
    ms = _milliseconds(raw.get("ms"))
    if ms is None:
        raise ValueError("each call needs its ms")
    return {
        "route": _name(raw.get("route"), routes),
        "ms": ms,
        "server_ms": _milliseconds(raw.get("server_ms")),
    }


def parse_load(raw: dict[str, Any], routes: frozenset[str]) -> dict[str, Any]:
    """The record with only its known fields, or ``ValueError`` saying what is wrong."""
    calls = raw.get("calls")
    if not isinstance(calls, list) or len(calls) > MAX_CALLS:
        raise ValueError(f"calls must be a list of at most {MAX_CALLS}")
    return {
        "type": _name(raw.get("type"), TYPES),
        "view": _name(raw.get("view"), VIEWS),
        **{step: _milliseconds(raw.get(step)) for step in STEPS},
        "calls": [_call(call, routes) for call in calls],
    }


def _steps(loads: list[dict[str, Any]]) -> dict[str, dict[str, int] | None]:
    return {
        step: percentiles([load[step] for load in loads if load.get(step) is not None])
        for step in STEPS
    }


def summarize_loads(loads: list[dict[str, Any]], now: float) -> dict[str, Any]:
    """The last days as percentiles, day by day (newest first), and the latest records."""
    recent = [load for load in loads if load["at"] >= now - SUMMARY_DAYS * 86400]
    days: dict[str, list[dict[str, Any]]] = {}
    for load in reversed(recent):
        date = datetime.fromtimestamp(load["at"]).astimezone().date().isoformat()
        days.setdefault(date, []).append(load)
    return {
        "days": SUMMARY_DAYS,
        "count": len(recent),
        "not_drawn": sum(load.get("drawn") is None for load in recent),
        **_steps(recent),
        "daily": [
            {"date": date, "count": len(loads), **_steps(loads)} for date, loads in days.items()
        ],
        "recent": recent[: -RECENT - 1 : -1],
    }


class PageLoadLog:
    """The latest records, in memory and in a JSON Lines file. A broken file costs only history."""

    def __init__(self, path: Path, keep: int = KEEP) -> None:
        self._path = path
        self._keep = keep
        self._loads: deque[dict[str, Any]] | None = None
        self._lines = 0
        self._lock = asyncio.Lock()
        self._failed = False

    async def read(self) -> list[dict[str, Any]]:
        async with self._lock:
            return list(await self._loaded())

    async def add(self, load: dict[str, Any]) -> None:
        async with self._lock:
            loads = await self._loaded()
            loads.append(load)
            try:
                await asyncio.to_thread(self._save, load, list(loads))
            except OSError:
                if not self._failed:
                    self._failed = True
                    logger.warning("console: page load times could not be saved", exc_info=True)

    async def _loaded(self) -> deque[dict[str, Any]]:
        if self._loads is None:
            self._loads = await asyncio.to_thread(self._load)
        return self._loads

    def _load(self) -> deque[dict[str, Any]]:
        loads: deque[dict[str, Any]] = deque(maxlen=self._keep)
        try:
            text = self._path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return loads
        except OSError:
            logger.warning("console: page load times could not be read", exc_info=True)
            return loads
        lines = text.splitlines()
        self._lines = len(lines)
        for line in lines:
            try:
                load = json.loads(line)
            except ValueError:
                continue
            if isinstance(load, dict) and isinstance(load.get("at"), int | float):
                loads.append(load)
        return loads

    def _save(self, load: dict[str, Any], loads: list[dict[str, Any]]) -> None:
        if self._lines >= self._keep * 2:
            fresh = self._path.with_suffix(".tmp")
            fresh.write_text("".join(json.dumps(item) + "\n" for item in loads), encoding="utf-8")
            fresh.replace(self._path)
            self._lines = len(loads)
            return
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(load) + "\n")
        self._lines += 1


class TimingRoutes:
    def __init__(self, timer: RequestTimer, log: PageLoadLog) -> None:
        self._timer = timer
        self._log = log
        self._names: frozenset[str] | None = None

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        self._router = router
        self._prefix = prefix
        router.add_get(f"{prefix}/timing", self.read)
        router.add_post(f"{prefix}/timing", self.report)

    def _routes(self) -> frozenset[str]:
        """Every route pattern of the Console, listed once the app is complete."""
        if self._names is None:
            self._names = frozenset(
                route_name(route, self._prefix) for route in self._router.routes()
            )
        return self._names

    async def report(self, request: web.Request) -> web.Response:
        body, err = await settings_body(request)
        if err is not None:
            return err
        try:
            load = parse_load(body, self._routes())
        except ValueError as exc:
            return _error(str(exc), 400)
        await self._log.add({"at": round(time.time()), **load})
        return web.Response(status=204)

    async def read(self, request: web.Request) -> web.Response:
        loads = await self._log.read()
        return web.json_response(
            {
                "page_loads": summarize_loads(loads, time.time()),
                "api": {
                    "since": self._timer.routes.since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "routes": self._timer.routes.summary(),
                },
                "event_loop": self._timer.lag.summary(),
            }
        )
