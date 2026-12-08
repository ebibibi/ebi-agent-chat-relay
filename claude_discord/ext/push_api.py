"""``POST /api/threads/{thread_id}/push``: an agent says "the person must see this now" (#1812).

Board changes (cards, ❓ 👀 📋 ⚠️) are pushed by the Console on their own; this is for the rare
moment an agent knows something matters more than its status shows. ``urgent: true`` rings
through the person's quiet hours. Without the Console's Web Push (no VAPID key) it answers 503,
so an agent can call it unconditionally and read the answer.

Body (all optional): ``{"text": "one line, at most 120 characters", "urgent": false}``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from aiohttp import web

from ..console.push import MAX_ALERT_CHARS, PushError
from ..console.work_repo import thread_item_id

if TYPE_CHECKING:
    from .api_server import ApiServer


def _error(message: str, status: int) -> web.Response:
    return web.json_response({"error": message}, status=status)


class PushApi:
    def __init__(self, api_server: ApiServer) -> None:
        self._api = api_server

    def register(self, router: web.UrlDispatcher) -> None:
        router.add_post("/api/threads/{thread_id}/push", self.alert)

    async def alert(self, request: web.Request) -> web.Response:
        try:
            thread_id = int(request.match_info["thread_id"])
        except (KeyError, ValueError):
            return _error("Invalid thread_id", 400)
        body: Any = {}
        if request.can_read_body:
            try:
                body = await request.json()
            except ValueError:
                return _error("the body must be JSON", 400)
        if not isinstance(body, dict):
            return _error("the body must be a JSON object", 400)
        text = body.get("text") or ""
        urgent = body.get("urgent", False)
        if not isinstance(text, str) or len(text) > MAX_ALERT_CHARS:
            return _error(f"text must be a string of at most {MAX_ALERT_CHARS} characters", 400)
        if not isinstance(urgent, bool):
            return _error("urgent must be true or false", 400)
        console = getattr(self._api, "_console", None)
        push = getattr(console, "push", None)
        if console is None or push is None:
            return _error("Web Push is not configured in this deployment", 503)
        item_id = thread_item_id(thread_id)
        title = ""
        for item in await console._board_items():
            if item.get("id") == item_id:
                title = str(item.get("title") or item.get("thread_name") or "")
                break
        try:
            sent = await push.alert(item_id, title, text, urgent=urgent)
        except PushError as exc:
            return _error(str(exc), 429)
        return web.json_response({"sent": sent, "urgent": urgent})
