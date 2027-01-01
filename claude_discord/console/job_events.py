"""A private job's failure as the core event ``job.failed`` (ADR-0040, ADR-0061).

Whoever handles ``job.failed`` in this deployment hears of a private job like of any other. The
event says which run failed and how, in the relay's own words: the command, its environment and its
output stay on the machine.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any

from ..core_events import KIND_JOB_FAILED, CoreEvent, event_bus

logger = logging.getLogger(__name__)

#: An embedding program may add its handlers after the Console started.
GRACE_SECONDS = 600.0


def failure_event(run: dict[str, Any]) -> CoreEvent:
    error = run["error"] or run["status"]
    data = {
        "job_id": run["job_id"],
        "job_name": run["job_name"],
        "error": error,
        "schedule": "; ".join(run["schedules"]) or "only by hand",
        "status": run["status"],
        "trigger": run["cause"],
        "run": run["id"],
    }
    if run["exit_code"] is not None:
        data["exit_code"] = run["exit_code"]
    return CoreEvent(
        kind=KIND_JOB_FAILED,
        name=run["job_name"],
        text=f"Private job {run['job_id']}, run {run['id']}: {run['status']}. {error}",
        data=data,
        source="private-jobs",
    )


class JobFailureEvents:
    """Publishes failures once somebody can take them."""

    def __init__(self, bot: Any) -> None:
        self._bot = bot
        self._since = time.monotonic()

    async def ready(self) -> bool:
        """Whether to publish now. Before that, a handler could not open its conversation."""
        wait = getattr(self._bot, "wait_until_ready", None)
        waiting = wait() if callable(wait) else None
        if inspect.isawaitable(waiting):
            try:
                await asyncio.wait_for(waiting, 0.05)
            except (TimeoutError, RuntimeError):  # RuntimeError: not logged in yet.
                return False
        if event_bus(self._bot).subscribers(KIND_JOB_FAILED):
            return True
        return time.monotonic() - self._since >= GRACE_SECONDS

    def publish(self, run: dict[str, Any]) -> None:
        bus = event_bus(self._bot)
        if bus.subscribers(KIND_JOB_FAILED):  # Nobody listening is the usual case, not a warning.
            bus.publish(failure_event(run))
