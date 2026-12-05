"""Console routes for decision defaults (#1759).

``GET /api/defaults/decision-defaults``
    What proceeds when nobody answers a card: ``{"enabled": bool, "scopes": [{"key",
    "label", "enabled", "source": "console"|"file"|"default", "switchable"}], "file":
    {"configured": bool, "error": str|null}, "store": bool}``.

``POST /api/defaults/decision-defaults``
    ``{"scope": "<key>", "mode": "on"|"off"|"default"}``. Only the fixed catalog in
    :data:`claude_discord.decision_default.CATALOG` can be switched; any other key is refused,
    so nothing a browser sends can make silence approve publishing, sending, payment, deletion
    or production changes. ``default`` removes the switch and lets the scope file decide.

Authentication, the CSRF header and the change rate limit are applied by the Console
middleware before these handlers run.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from aiohttp import web

from .. import decision_default
from ..parent_mode import parse_mode

__all__ = ["DecisionDefaultsRoutes"]

logger = logging.getLogger(__name__)


def _error(message: str, status: int) -> web.Response:
    return web.json_response({"error": message}, status=status)


class DecisionDefaultsRoutes:
    def __init__(
        self,
        backend_settings: Callable[[], Any],
        identity: Callable[[web.Request], str],
    ) -> None:
        self._backend_settings = backend_settings
        self._identity = identity

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_get(f"{prefix}/defaults/decision-defaults", self.read)
        router.add_post(f"{prefix}/defaults/decision-defaults", self.change)

    def _repo(self) -> Any:
        return getattr(self._backend_settings(), "repo", None)

    async def read(self, request: web.Request) -> web.Response:
        return web.json_response(await decision_default.status(self._repo()))

    async def change(self, request: web.Request) -> web.Response:
        repo = self._repo()
        if repo is None:
            return _error("this deployment has no settings store", 503)
        try:
            body = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _error("body must be JSON", 400)
        if not isinstance(body, dict):
            return _error("body must be a JSON object", 400)
        key = body.get("scope")
        if not isinstance(key, str) or key not in decision_default.CATALOG:
            return _error("scope must be one of: " + ", ".join(decision_default.CATALOG), 400)
        try:
            enabled = parse_mode(body.get("mode"))
        except ValueError as exc:
            return _error(str(exc), 400)
        if "mode" not in body:
            return _error("mode must be on, off or default", 400)
        await decision_default.set_switch(repo, key, enabled)
        logger.info(
            "console: %r switched decision default %s to %s",
            self._identity(request),
            key,
            "default" if enabled is None else ("on" if enabled else "off"),
        )
        return web.json_response(await decision_default.status(repo))
