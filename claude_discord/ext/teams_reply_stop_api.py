"""``POST /api/teams/reply/stop`` — stop a reply that is still being written.

While ccdb drafts a reply for a Teams thread, the customer often writes again.
The draft in progress is then answering an old question, and the person wants
to stop it and start over from the extension, where they saw the new message.
This route does the stopping; the extension then syncs and asks for a new reply
the way it already does (a new ingest, a new thread).

As with ``/done``, the ingest token is enough because the reach is narrow: only
threads this server spawned *for the named Teams thread* can be stopped, never
an arbitrary thread ID.

- Only threads with a turn running are touched; the others are left alone.
- Nothing running is not an error (200, ``stopped: []``): the draft may have
  finished between the press and the request, and regenerating is still right.
- 404 when this server never drafted a reply for that Teams thread.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from aiohttp import web

__all__ = ["handle_reply_stop"]

logger = logging.getLogger(__name__)

#: Stops one thread's turn; returns an error message, or None when it stops.
StopThread = Callable[[int], Awaitable[str | None]]


async def handle_reply_stop(
    thread_ids: list[int],
    *,
    running_thread_ids: Callable[[], set[int]],
    stop: StopThread,
) -> web.Response:
    """Stop every running reply thread in *thread_ids*."""
    if not thread_ids:
        return web.json_response(
            {"error": "No reply thread exists for this Teams thread"}, status=404
        )
    running = running_thread_ids()
    stopped: list[str] = []
    failed: list[dict[str, str]] = []
    for thread_id in thread_ids:
        if thread_id not in running:
            continue
        error = await stop(thread_id)
        if error is None:
            stopped.append(str(thread_id))
        else:
            logger.warning("teams reply stop: thread %d not stopped: %s", thread_id, error)
            failed.append({"thread_id": str(thread_id), "error": error})
    logger.info("teams reply stop: stopped %s, failed %d", stopped, len(failed))
    return web.json_response(
        {"status": "partial" if failed else "stopped", "stopped": stopped, "failed": failed},
        status=502 if failed and not stopped else 200,
    )
