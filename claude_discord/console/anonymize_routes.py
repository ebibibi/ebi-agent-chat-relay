"""``/console/api/anonymize``: the person's side of anonymization (ADR-0056).

``GET /anonymize``
    ``{"available", "default", "unplaced", "scopes": {path: bool}, "threads": [ids that are
    on], "relay": {"ok", "code", "reason", "fix"}}``. ``available`` is false in a setup
    without a policy; the Console then shows nothing.
``PATCH /anonymize``
    ``{"path", "value": "on"|"off"|"inherit"}``, ``{"default": bool}`` or ``{"unplaced":
    "protect"|"default"}``.
``GET /anonymize/preview?path=&backend=``
    What a conversation started now would be: ``{"on", "source", "path", "late", "relay"}``.
``GET|POST /anonymize/items/{item_id}``
    The same for one item; ``{"value": "on"|"off"}`` is the person's own choice for it.

Authentication, the CSRF header and the rate limit are applied by the Console middleware.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from aiohttp import web

from .. import anonymize_link, anonymize_policy
from ..anonymize_policy import AnonymizeError, AnonymizePolicy, Decision
from .http_helpers import error_response as _error
from .http_helpers import json_object
from .workspace import WorkspaceError

if TYPE_CHECKING:
    from .server import ConsoleServer

logger = logging.getLogger(__name__)

PATH = "/anonymize"
CHANGED_BY_PERSON = "person"
_VALUES = {"on": True, "off": False, "inherit": None}
_ITEM_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

Handler = Callable[[web.Request, AnonymizePolicy], Awaitable[web.Response]]


class AnonymizeRoutes:
    def __init__(self, server: ConsoleServer, identity: Callable[[web.Request], str]) -> None:
        self._server = server
        self._identity = identity

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_post(f"{prefix}{PATH}/dictionary", self._with_policy(self._dictionary))
        router.add_get(f"{prefix}{PATH}/sent/{{item_id}}", self._with_policy(self._sent))
        router.add_get(f"{prefix}{PATH}", self.read)
        router.add_patch(f"{prefix}{PATH}", self._with_policy(self._change))
        router.add_get(f"{prefix}{PATH}/preview", self._with_policy(self._preview))
        router.add_get(f"{prefix}{PATH}/items/{{item_id}}", self._with_policy(self._item))
        router.add_post(f"{prefix}{PATH}/items/{{item_id}}", self._with_policy(self._choose))

    def _with_policy(self, handler: Handler) -> Callable[[web.Request], Awaitable[web.Response]]:
        async def run(request: web.Request) -> web.Response:
            policy = anonymize_policy.current()
            if policy is None:
                return _error("anonymization is not available in this deployment", 404)
            if not _ITEM_ID.match(request.match_info.get("item_id", "-")):
                return _error("invalid item id", 400)
            try:
                return await handler(request, policy)
            except (AnonymizeError, WorkspaceError) as exc:
                return _error(str(exc), 400)

        return run

    @staticmethod
    def _local(request: web.Request) -> bool:
        peer = request.transport.get_extra_info("peername") if request.transport else None
        return bool(
            peer
            and peer[0] in ("127.0.0.1", "::1")
            and request.url.host in ("localhost", "127.0.0.1", "::1")
            and not any(
                k.lower().startswith(("forwarded", "x-forwarded", "x-real-ip", "cf-"))
                for k in request.headers
            )
        )

    async def _sent(self, request: web.Request, policy: AnonymizePolicy) -> web.Response:
        from claude_code_core.privacy.sent import latest

        item = request.match_info["item_id"]
        if not self._local(request) or not re.fullmatch(r"t[1-9][0-9]{0,18}", item):
            return _error("local conversation required", 403)
        if not (await policy.for_item(item)).on:
            return _error("anonymization is off", 404)
        return web.json_response({"body": latest(item[1:])}, headers={"Cache-Control": "no-store"})

    async def _dictionary(self, request: web.Request, policy: AnonymizePolicy) -> web.Response:
        from claude_code_core.privacy.dictionary import add_name

        if not self._local(request):
            return _error("local console required", 403)
        body, error = await json_object(request)
        if error is not None:
            return error
        path = anonymize_policy.clean_path(body.get("path"))
        await asyncio.to_thread(self._server.workspace.entry, path)
        name, category = body.get("name"), body.get("category")
        if not isinstance(name, str) or not isinstance(category, str):
            return _error("name and category required", 400)
        try:
            await asyncio.to_thread(add_name, path, name, category)
        except (OSError, TypeError, ValueError, AttributeError):
            return _error("cannot add name; check dictionary and duplicates", 400)
        return web.json_response({"added": True})

    async def backend(self, item_id: str | None = None, chosen: str | None = None) -> str:
        """The backend whose support matters: the one chosen, else the conversation's own."""
        if chosen:
            return chosen
        settings = self._server._backend_settings()
        if settings is None:
            return "claude"
        thread = anonymize_policy.thread_of(item_id) if item_id else None
        return str(await settings.current_backend(thread))

    async def relay(
        self, item_id: str | None = None, chosen: str | None = None
    ) -> anonymize_link.Availability:
        """Whether the conversation, or a new one, can run anonymized where it runs."""
        policy = anonymize_policy.current()
        thread = anonymize_policy.thread_of(item_id) if item_id else None
        folder = await policy.folder(thread) if policy is not None else None
        if folder is None:
            components = getattr(self._server.api, "components", None)
            default = getattr(getattr(components, "backend_factory", None), "working_dir", None)
            folder = default if isinstance(default, str) else None
        return await anonymize_link.availability(await self.backend(item_id, chosen), folder=folder)

    async def _answer(
        self, decision: Decision, item_id: str | None = None, chosen: str | None = None
    ) -> web.Response:
        relay = await self.relay(item_id, chosen)
        return web.json_response({**decision.as_dict(), "relay": relay.as_dict()})

    async def read(self, request: web.Request) -> web.Response:
        policy = anonymize_policy.current()
        if policy is None:
            return web.json_response({"available": False})
        state = await policy.state()
        return web.json_response(
            {
                "available": True,
                "default": state.default,
                "unplaced": state.unplaced,
                "scopes": state.scopes,
                "threads": [str(i) for i in sorted(await policy.protected_threads())],
                "relay": (await self.relay()).as_dict(),
            }
        )

    async def _change(self, request: web.Request, policy: AnonymizePolicy) -> web.Response:
        body, error = await json_object(request)
        if error is not None:
            return error
        who = self._identity(request) or CHANGED_BY_PERSON
        if set(body) == {"default"} and isinstance(body["default"], bool):
            await policy.set_default(body["default"])
        elif set(body) == {"unplaced"}:
            await policy.set_unplaced(str(body["unplaced"]))
        elif set(body) == {"path", "value"} and str(body["value"]) in _VALUES:
            value = _VALUES[str(body["value"])]
            path = anonymize_policy.clean_path(body["path"])
            if value is not None:
                # A choice on a name that is no entry would look set and protect nothing.
                await asyncio.to_thread(self._server.workspace.entry, path)
            await policy.set_scope(path, value, who)
        else:
            return _error("send path and value (on, off, inherit), default, or unplaced", 400)
        return await self.read(request)

    async def _preview(self, request: web.Request, policy: AnonymizePolicy) -> web.Response:
        path = request.query.get("path") or None
        decision = await policy.for_path(
            anonymize_policy.clean_path(path) if path else None, "pinned" if path else None
        )
        return await self._answer(decision, chosen=request.query.get("backend"))

    async def _item(self, request: web.Request, policy: AnonymizePolicy) -> web.Response:
        item_id = request.match_info["item_id"]
        return await self._answer(await policy.for_item(item_id), item_id)

    async def _choose(self, request: web.Request, policy: AnonymizePolicy) -> web.Response:
        body, error = await json_object(request)
        if error is not None:
            return error
        if body.get("value") not in ("on", "off"):
            return _error("value must be on or off", 400)
        item_id = request.match_info["item_id"]
        who = self._identity(request) or CHANGED_BY_PERSON
        return await self._answer(await policy.choose(item_id, body["value"] == "on", who), item_id)

    # -- what the server asks before it sends -------------------------------
    async def refusal(self, item_id: str, chosen: str | None = None) -> web.Response | None:
        """Why a message to *item_id* cannot be sent now, or None. Checked before anything is
        stored or started, so the person still has the text in front of them."""
        policy = anonymize_policy.current()
        if policy is None or not (await policy.for_item(item_id)).on:
            return None
        relay = await self.relay(item_id, chosen)
        if relay.ok:
            return None
        # The code lets the page say it in the person's language.
        logger.warning("anonymize: %r not started: %s", item_id, relay.reason)
        return _error(relay.message(), 409, anonymize=relay.as_dict())

    async def adopter(self, item_id: str) -> Callable[[int], Awaitable[None]] | None:
        """Hands the value of a capture to its conversation before the first turn."""
        policy = anonymize_policy.current()
        if policy is None:
            return None
        decision = await policy.for_item(item_id)

        async def adopt(thread_key: int) -> None:
            try:
                await policy.adopt_capture(item_id, thread_key, decision)
            except Exception as exc:
                raise AnonymizeError("the anonymization choice could not be stored") from exc

        return adopt


def choice_from(body: dict[str, Any]) -> bool | None:
    """The person's own choice sent with a new capture; None leaves it to the context."""
    value = body.pop("anonymize", None)
    if value is not None and not isinstance(value, bool):
        raise AnonymizeError("anonymize must be a boolean")
    return value
