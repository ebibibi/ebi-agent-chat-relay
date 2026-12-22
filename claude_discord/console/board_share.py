"""One pending, short-lived list per thread. Never cache the full Console response."""

import asyncio
import hmac
import json
import time
from typing import Any

from aiohttp import web

from claude_code_core.board_key import board_key

_FIELDS = frozenset(
    [
        "id",
        "thread_id",
        "parent_id",
        "title",
        "last_activity_at",
        "created_at",
        "status",
        "bucket",
        "running",
        "queued",
        "priority",
        "pin_position",
    ]
)


class BoardShares:
    def __init__(self) -> None:
        self._pending: dict[str, tuple[float, bytes]] = {}

    def grant(self, thread: str, items: list[dict[str, Any]]) -> None:
        if not any(item.get("thread_id") == thread for item in items):
            raise web.HTTPNotFound()
        rows = [
            {
                k: v
                for k, v in item.items()
                if k in _FIELDS and isinstance(v, (str, bool, int, float, type(None)))
            }
            for item in items
        ]
        body = json.dumps({"items": rows, "slots": {}, "places": []}, ensure_ascii=False).encode()
        now = time.monotonic()
        self._pending = {k: v for k, v in self._pending.items() if v[0] > now}
        if len(body) > 8_000_000 or (thread not in self._pending and len(self._pending) >= 8):
            raise web.HTTPServiceUnavailable()
        self._pending[thread] = (now + 300, body)
        asyncio.get_running_loop().call_later(300, self._expire, thread, now + 300)

    def _expire(self, thread: str, deadline: float) -> None:
        entry = self._pending.get(thread)
        if entry and entry[0] == deadline:
            del self._pending[thread]

    async def take(self, request: web.Request) -> web.Response:
        thread = request.match_info["thread"]
        supplied = request.headers.get("X-Board-Key", "").encode()
        if request.remote not in {"127.0.0.1", "::1"} or not hmac.compare_digest(
            supplied, board_key(thread).encode()
        ):
            raise web.HTTPForbidden()
        # No await between lookup and removal, including for concurrent consumers.
        entry = self._pending.pop(thread, None)
        if entry is None or entry[0] <= time.monotonic():
            raise web.HTTPNotFound()
        return web.Response(
            body=entry[1], content_type="application/json", headers={"Cache-Control": "no-store"}
        )
