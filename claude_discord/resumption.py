"""What will start a conversation's next turn by itself (#2789).

A conversation whose turn is over either needs the person, is finished, or resumes
on its own. The first two are markers on its name; this module answers the third,
once, for both readers: the Console's board (every conversation at a time) and the
end of a turn (:mod:`claude_discord.ext.turn_settlement_api`, one at a time).

Four things resume a conversation:

- ``wait``: a registered wait (:mod:`claude_discord.waits`);
- ``schedule``: an enabled scheduled task bound to it, which also covers a wakeup;
- ``restart``: a reserved restart it asked to continue after, or is reporting on;
- ``child``: an unfinished thread it spawned that reports back to it.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .timestamps import format_timestamp

logger = logging.getLogger(__name__)

__all__ = [
    "BY_CHILD",
    "BY_RESTART",
    "BY_SCHEDULE",
    "BY_WAIT",
    "Resume",
    "forget_after_restart",
    "hold_until_restart",
    "own_resumes",
    "parents_awaiting",
    "reporting_links",
]

BY_WAIT = "wait"
BY_SCHEDULE = "schedule"
BY_RESTART = "restart"
BY_CHILD = "child"


@dataclass(frozen=True)
class Resume:
    """Why a conversation will continue without anyone, and when if that is known."""

    by: str
    at: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {"by": self.by, "at": self.at}


# Conversations that end when the reserved restart has happened (upgrade notices).
# In memory on purpose: the next process settles them, so within one process this is
# the whole truth. Whoever adds one also persists it for that next process.
_until_restart: set[int] = set()


def hold_until_restart(thread_id: int) -> None:
    _until_restart.add(int(thread_id))


def forget_after_restart(thread_id: int) -> None:
    _until_restart.discard(int(thread_id))


def _restarting() -> set[int]:
    from .restart_reservation import get_restart_reservation

    reservation = get_restart_reservation()
    asked = reservation.resuming_threads if reservation is not None else frozenset()
    return _until_restart | asked


def _next_runs(tasks: Iterable[Mapping[str, Any]]) -> dict[int, float]:
    """The earliest next run of the enabled tasks bound to each conversation."""
    found: dict[int, float] = {}
    for task in tasks:
        thread_id = task.get("thread_id")
        if not task.get("enabled") or not thread_id:
            continue
        at = float(task["next_run_at"])
        found[int(thread_id)] = min(at, found.get(int(thread_id), at))
    return found


async def own_resumes(*, wait_repo: Any, task_repo: Any) -> dict[int, Resume]:
    """Every conversation that resumes by itself, children aside.

    A source that cannot be read is logged and counts as none. When several apply, the
    one that says the most about when wins: a wait, then a schedule, then a restart.
    """
    found = {thread_id: Resume(BY_RESTART) for thread_id in _restarting()}
    if task_repo is not None:
        try:
            for thread_id, at in _next_runs(await task_repo.get_all()).items():
                moment = format_timestamp(datetime.fromtimestamp(at, UTC))
                found[thread_id] = Resume(BY_SCHEDULE, moment)
        except Exception:
            logger.exception("scheduled tasks could not be read")
    if wait_repo is not None:
        try:
            waiting = await wait_repo.active_thread_ids()
            found.update({int(thread_id): Resume(BY_WAIT) for thread_id in waiting})
        except Exception:
            logger.exception("active waits could not be read")
    return found


async def reporting_links(lineage_repo: Any) -> dict[int, int]:
    """child → parent for the children that will still report back; none when unreadable."""
    from .ext.parent_notify import max_per_child

    if lineage_repo is None:
        return {}
    try:
        return dict(await lineage_repo.reporting_links(max_per_child()))
    except Exception:
        logger.exception("child threads could not be read")
        return {}


def parents_awaiting(links: Mapping[int, int], unfinished: Collection[int]) -> set[int]:
    """Parents some child will still report to, following chains upwards.

    *links*: child → parent for the children that report back. *unfinished*: threads
    that will move again (running, waiting on the person, resuming by themselves).
    """
    awaiting: set[int] = set()
    frontier = set(unfinished)
    while frontier:
        parents = {links[child] for child in frontier if child in links} - awaiting
        awaiting |= parents
        frontier = parents
    return awaiting
