"""How long every Console API answer takes, and whether the event loop was blocked (#2532).

The Console shares one process and one event loop with the running sessions, so a slow answer
may be waiting for work that is not its own. The time an answer took and the longest time the
loop was blocked meanwhile (by this request or by anything else) are sent with the answer as a
``Server-Timing`` header, kept in memory for ``GET /console/api/timing`` and logged when the
answer was slow.

A request is named by its route pattern (``GET /items/{item_id}/messages``). Its address, query,
content and sender are never read here. Measuring must not cost an answer: a failure in this
module is logged once and the answer goes out without its numbers.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from aiohttp import web

__all__ = ["LoopLag", "RequestTimer", "RouteTimings", "percentiles", "route_name"]

logger = logging.getLogger(__name__)

#: An answer slower than this is logged.
SLOW_MS = 1000
#: One line per route in this time; the next line says how many it stands for.
SLOW_LOG_SECONDS = 60.0
#: Answers remembered per route. The routes are fixed, so this bounds the memory.
ROUTE_SAMPLES = 200
LAG_INTERVAL_SECONDS = 0.25
#: Five minutes of lag samples.
LAG_SAMPLES = 1200

UNMATCHED = "unmatched"
_STARTED = "console_timing_started"

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def percentiles(values: Sequence[float]) -> dict[str, int] | None:
    """Median, 90th percentile (nearest rank) and maximum, or None without values."""
    if not values:
        return None
    ordered = sorted(values)

    def rank(share: float) -> int:
        return round(ordered[max(0, math.ceil(share * len(ordered)) - 1)])

    return {"p50": rank(0.5), "p90": rank(0.9), "max": round(ordered[-1])}


def route_name(route: web.AbstractRoute, prefix: str) -> str:
    """``GET /items/{item_id}``: the pattern a request matched, never its address."""
    if route.resource is None:
        return UNMATCHED
    return f"{route.method} {route.resource.canonical.removeprefix(prefix)}"


class LoopLag:
    """How late a short timer fires: the time the event loop was busy with something else."""

    def __init__(self, interval: float = LAG_INTERVAL_SECONDS, samples: int = LAG_SAMPLES) -> None:
        self._interval = interval
        self._samples: deque[tuple[float, float]] = deque(maxlen=samples)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._due = 0.0

    def start(self) -> None:
        self.stop()
        self._loop = asyncio.get_running_loop()
        self._arm(self._loop)

    def stop(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = None

    def _arm(self, loop: asyncio.AbstractEventLoop) -> None:
        self._due = loop.time() + self._interval
        self._timer = loop.call_at(self._due, self._tick, loop)

    def _tick(self, loop: asyncio.AbstractEventLoop) -> None:
        now = loop.time()
        self._samples.append((now, max(0.0, now - self._due)))
        self._arm(loop)

    def worst_since(self, started: float) -> float:
        """The longest block seen since *started* (loop time), in milliseconds."""
        if self._loop is None or self._timer is None:
            return 0.0
        # A block that has just ended has not reached the timer yet: it is overdue instead.
        worst = max(0.0, self._loop.time() - self._due)
        for when, lag in reversed(self._samples):
            if when < started:
                break
            worst = max(worst, lag)
        return worst * 1000

    def summary(self) -> dict[str, int] | None:
        return percentiles([lag * 1000 for _, lag in self._samples])


class RouteTimings:
    """The latest answers of every route, in memory."""

    def __init__(self, samples: int = ROUTE_SAMPLES) -> None:
        self._samples = samples
        self._routes: dict[str, deque[tuple[float, float]]] = {}
        self._counts: dict[str, int] = {}
        self.since = datetime.now(UTC)

    def record(self, route: str, ms: float, lag_ms: float) -> None:
        self._routes.setdefault(route, deque(maxlen=self._samples)).append((ms, lag_ms))
        self._counts[route] = self._counts.get(route, 0) + 1

    def summary(self) -> list[dict[str, Any]]:
        """One row per route, the slowest 90th percentile first."""
        rows = []
        for route, samples in self._routes.items():
            took = percentiles([ms for ms, _ in samples]) or {}
            lag = percentiles([lag for _, lag in samples]) or {}
            rows.append(
                {"route": route, "count": self._counts[route], **took, "lag_p90": lag.get("p90")}
            )
        return sorted(rows, key=lambda row: row["p90"], reverse=True)


class RequestTimer:
    """Times every answer below *prefix* of the app it is installed in."""

    def __init__(self, prefix: str) -> None:
        self._prefix = prefix
        self.lag = LoopLag()
        self.routes = RouteTimings()
        #: route -> (when it was last logged, slow answers since then)
        self._logged: dict[str, tuple[float, int]] = {}
        self._failed = False

    def install(self, app: web.Application) -> None:
        """Call before the app starts, after its own middlewares were given."""
        app.middlewares.insert(0, self._middleware)
        # Not in the middleware: aiohttp compresses the body after it, on the event loop, and
        # that can be a third of the time. The signal fires when the headers are about to go.
        app.on_response_prepare.append(self._prepared)
        app.on_startup.append(self._start)
        app.on_cleanup.append(self._stop)

    async def _start(self, _app: web.Application) -> None:
        self.lag.start()

    async def _stop(self, _app: web.Application) -> None:
        self.lag.stop()

    @web.middleware
    async def _middleware(self, request: web.Request, handler: Handler) -> web.StreamResponse:
        if request.path.startswith(self._prefix):
            request[_STARTED] = asyncio.get_running_loop().time()
        return await handler(request)

    async def _prepared(self, request: web.Request, response: web.StreamResponse) -> None:
        started = request.get(_STARTED)
        if started is None:
            return
        try:
            self._finish(request, response, started)
        except Exception:
            if not self._failed:
                self._failed = True
                logger.warning("console: a request could not be measured", exc_info=True)

    def _finish(self, request: web.Request, response: web.StreamResponse, started: float) -> None:
        now = asyncio.get_running_loop().time()
        ms = (now - started) * 1000
        lag_ms = self.lag.worst_since(started)
        route = route_name(request.match_info.route, self._prefix)
        response.headers["Server-Timing"] = (
            f'app;desc="{route}";dur={ms:.1f}, loop;dur={lag_ms:.1f}'
        )
        # A refusal is answered before any work; counted, it would make the route look fast.
        if 400 <= response.status < 500:
            return
        self.routes.record(route, ms, lag_ms)
        if ms >= SLOW_MS:
            self._log(route, ms, lag_ms, now)

    def _log(self, route: str, ms: float, lag_ms: float, now: float) -> None:
        last, skipped = self._logged.get(route, (-math.inf, 0))
        if now - last < SLOW_LOG_SECONDS:
            self._logged[route] = (last, skipped + 1)
            return
        self._logged[route] = (now, 0)
        logger.warning(
            "console: %s took %.0f ms (event loop blocked for up to %.0f ms; %d more since the"
            " last line)",
            route,
            ms,
            lag_ms,
            skipped,
        )
