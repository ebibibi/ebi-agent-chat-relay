"""``/console/api/push*``: subscribe this device to Web Push, or stop (#1812).

Behind the Console's authentication like every other route. Without a VAPID key the routes
answer ``enabled: false`` (GET) or 404, and the Console shows no push switch.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from aiohttp import web

from .push import PushError, PushNotifier, clean_subscription

if TYPE_CHECKING:
    from .server import ConsoleServer


def _error(message: str, status: int) -> web.Response:
    return web.json_response({"error": message}, status=status)


class PushRoutes:
    def __init__(self, server: ConsoleServer, identity: web.RequestKey[str]) -> None:
        self.server = server
        self._identity = identity

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_get(f"{prefix}/push", self.read)
        router.add_post(f"{prefix}/push/subscriptions", self.subscribe)
        router.add_delete(f"{prefix}/push/subscriptions", self.unsubscribe)
        router.add_post(f"{prefix}/push/test", self.test)

    def _push(self) -> PushNotifier | None:
        return getattr(self.server, "push", None)

    @staticmethod
    def _off() -> web.Response:
        return _error("push notifications are not configured in this deployment", 404)

    async def _body(self, request: web.Request) -> dict[str, Any] | web.Response:
        try:
            body = await request.json()
        except ValueError:
            return _error("the body must be JSON", 400)
        if not isinstance(body, dict):
            return _error("the body must be a JSON object", 400)
        return body

    async def read(self, request: web.Request) -> web.Response:
        """Whether push is available, the key a browser subscribes with, and this device's state."""
        push = self._push()
        if push is None:
            return web.json_response({"enabled": False})
        endpoint = request.rel_url.query.get("endpoint")
        subscribed = None
        if endpoint:
            subscribed = any(s["endpoint"] == endpoint for s in await push.subscriptions.all())
        return web.json_response(
            {"enabled": True, "public_key": push.public_key, "subscribed": subscribed}
        )

    async def subscribe(self, request: web.Request) -> web.Response:
        push = self._push()
        if push is None:
            return self._off()
        body = await self._body(request)
        if isinstance(body, web.Response):
            return body
        try:
            subscription = clean_subscription(body.get("subscription"))
        except PushError as exc:
            return _error(str(exc), 400)
        await push.subscriptions.add(
            subscription, who=request[self._identity], lang=str(body.get("lang") or "ja")
        )
        return web.json_response({"subscribed": True}, status=201)

    async def unsubscribe(self, request: web.Request) -> web.Response:
        push = self._push()
        if push is None:
            return self._off()
        body = await self._body(request)
        if isinstance(body, web.Response):
            return body
        endpoint = body.get("endpoint")
        if not isinstance(endpoint, str) or not endpoint:
            return _error("endpoint is required", 400)
        removed = await push.subscriptions.remove([endpoint])
        return web.json_response({"removed": removed})

    async def test(self, request: web.Request) -> web.Response:
        """Send a test message to the signed-in person's devices."""
        push = self._push()
        if push is None:
            return self._off()
        sent = await push.test(request[self._identity])
        return web.json_response({"sent": sent})
