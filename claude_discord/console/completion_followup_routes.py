"""Console routes for the post-completion note update (ADR-0043).

``GET /api/defaults/completion-followup[?backend=<name>]``
    ``{"enabled", "forced", "store", "ai": null|{"backend","model","effort"}, "backends",
    "efforts": {backend: [...]}, "models": [{"value","label"}]}``. ``models`` lists the
    choices for ``?backend=`` (or the pinned AI's backend, or the default backend).

``POST /api/defaults/completion-followup``
    ``{"enabled": bool}`` and/or ``{"ai": null | {"backend","model","effort"}}``. ``ai: null``
    returns to the default: the finished thread's own AI. The AI is validated like any screen
    AI (:func:`claude_discord.turn_ai.parse_turn_ai`), so nothing a browser sends reaches a CLI
    command line unchecked. ``enabled`` is refused while the operator's environment variable
    decides it.

Authentication, the CSRF header and the change rate limit are applied by the Console
middleware before these handlers run.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from aiohttp import web

from ..backend_settings import ALL_BACKENDS
from ..turn_ai import TurnAIError, parse_turn_ai
from . import completion_followup as cf
from .commands import effort_levels, model_choices

__all__ = ["CompletionFollowupRoutes"]

logger = logging.getLogger(__name__)
PATH = "/defaults/completion-followup"


def _error(message: str, status: int) -> web.Response:
    return web.json_response({"error": message}, status=status)


class CompletionFollowupRoutes:
    def __init__(
        self,
        backend_settings: Callable[[], Any],
        identity: Callable[[web.Request], str],
    ) -> None:
        self._backend_settings = backend_settings
        self._identity = identity

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_get(f"{prefix}{PATH}", self.read)
        router.add_post(f"{prefix}{PATH}", self.change)

    def _repo(self) -> Any:
        return getattr(self._backend_settings(), "repo", None)

    async def _state(self, backend: str | None = None) -> dict[str, Any]:
        repo = self._repo()
        state = await cf.status(repo)
        settings = self._backend_settings()
        if backend not in ALL_BACKENDS:
            backend = (state["ai"] or {}).get("backend")
        if backend not in ALL_BACKENDS:
            backend = await settings.current_backend() if settings is not None else "claude"
        try:
            models = await model_choices(str(backend))
        except Exception:
            logger.warning("completion follow-up: model choices unavailable", exc_info=True)
            models = []
        return {
            **state,
            "backends": list(ALL_BACKENDS),
            "efforts": {b: effort_levels(b) for b in ALL_BACKENDS},
            "models_for": backend,
            "models": models,
        }

    async def read(self, request: web.Request) -> web.Response:
        return web.json_response(await self._state(request.query.get("backend")))

    async def change(self, request: web.Request) -> web.Response:
        repo = self._repo()
        if repo is None:
            return _error("this deployment has no settings store", 503)
        try:
            body = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _error("invalid JSON", 400)
        if not isinstance(body, dict) or not ({"enabled", "ai"} & set(body)):
            return _error("send enabled and/or ai", 400)
        if "enabled" in body:
            if not isinstance(body["enabled"], bool):
                return _error("enabled must be true or false", 400)
            if (await cf.status(repo))["forced"]:
                return _error(f"{cf.ENV_FORCE} decides this on the server", 409)
        ai = None
        if body.get("ai") is not None:
            try:
                ai = parse_turn_ai(body["ai"])
            except TurnAIError as exc:
                return _error(str(exc), 400)
        if "enabled" in body:
            await repo.set(cf.SETTING_KEY, "on" if body["enabled"] else "off")
        if "ai" in body:
            if ai is None:
                await repo.delete(cf.AI_KEY)
            else:
                stored = {"backend": ai.backend, "model": ai.model, "effort": ai.effort}
                await repo.set(cf.AI_KEY, json.dumps(stored))
        logger.info(
            "completion follow-up changed by %s: %s",
            self._identity(request),
            {k: body[k] for k in ("enabled", "ai") if k in body},
        )
        return web.json_response(await self._state())
