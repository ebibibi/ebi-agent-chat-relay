"""The Ask AI window: a small chat on an ordinary Console thread.

The window starts the thread with ``POST /items`` (``start`` and ``ai``) and follows it with the
thread's own messages and replies. This module only gates it behind the development preview and
lists what the usual AI picker offers for the first question.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from aiohttp import web

from ..backend_options import effort_levels
from ..turn_ai import TurnAI
from .board_preview import PreviewSwitch
from .commands import model_choices
from .http_helpers import error_response

QUICK_ASK = PreviewSwitch("quick question", "console.preview.quick-ask")
#: Backends the window offers.
BACKENDS = ("claude", "codex", "pi", "antigravity")
DEFAULT_AI = TurnAI(backend="claude", model="haiku")


class QuickAsk:
    def __init__(self, settings: Callable[[], Any] = lambda: None) -> None:
        self._settings = settings

    async def catalog(self, request: web.Request) -> web.Response:
        """What the picker offers for one backend; the choice itself stays in the browser."""
        if not await QUICK_ASK.active(self._settings()):
            return error_response("Preview disabled", 404)
        backend = request.query.get("backend") or DEFAULT_AI.backend
        if backend not in BACKENDS:
            return error_response("Unknown backend", 400)
        return web.json_response(
            {
                "backends": list(BACKENDS),
                "backend": backend,
                "model": DEFAULT_AI.model if backend == DEFAULT_AI.backend else None,
                "effort": None,
                "connections": [],
                "models": await model_choices(backend),
                "efforts": effort_levels(backend),
            }
        )
