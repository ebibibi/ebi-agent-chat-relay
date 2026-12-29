"""The development preview switch for board pages (ADR-0048), and the parts a next one can reuse.

A person turns a preview on in the Console's development preview panel. The choice is one row of
the settings table, so it applies at once. Off is the default and the safe answer: a missing
settings store, a value other than ``on`` and an unreadable table all read as off.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from aiohttp import web

from .http_helpers import error_response as _error
from .http_helpers import preview_enabled

logger = logging.getLogger(__name__)


class PreviewSwitch:
    """One preview: its name for the log and its key in the settings table."""

    def __init__(self, name: str, key: str) -> None:
        self.name = name
        self.key = key

    async def _chosen(self, repo: Any) -> bool | None:
        if not callable(getattr(repo, "get", None)):
            return None
        try:
            value = await repo.get(self.key)
        except Exception:
            logger.exception("%s preview: cannot read the Console setting", self.name)
            return None
        return None if value is None else str(value).strip().lower() == "on"

    async def active(self, repo: Any) -> bool:
        return bool(await self._chosen(repo))

    async def status(self, repo: Any) -> dict[str, Any]:
        """The same shape as the goal tree's layout setting; the panel draws it."""
        chosen = await self._chosen(repo)
        return {
            "enabled": bool(chosen),
            "forced": False,
            "chosen": chosen,
            "store": callable(getattr(repo, "set", None)),
        }

    async def choose(self, repo: Any, on: bool) -> None:
        await repo.set(self.key, "on" if on else "off")


BOARDS = PreviewSwitch("board pages", "console.preview.boards")
HTML_COMMENTS = PreviewSwitch("HTML comments", "console.preview.html_comments")
KANBAN = PreviewSwitch("kanban", "console.preview.kanban")
COMPACT_PHONE = PreviewSwitch("compact phone header", "console.preview.compact-phone")


class PreviewRoutes:
    def __init__(
        self,
        switch: PreviewSwitch,
        settings: Callable[[], Any],
        identity: Callable[[web.Request], str],
    ) -> None:
        self.switch = switch
        self.settings = settings
        self.identity = identity

    async def read(self, request: web.Request) -> web.Response:
        return web.json_response(await self.switch.status(self.settings()))

    async def change(self, request: web.Request) -> web.Response:
        enabled = await preview_enabled(request)
        if isinstance(enabled, web.Response):
            return enabled
        repo = self.settings()
        if not callable(getattr(repo, "set", None)):
            return _error("this deployment has no settings store", 503)
        await self.switch.choose(repo, enabled)
        logger.info(
            "console: %r turned the %s preview %s",
            self.identity(request),
            self.switch.name,
            "on" if enabled else "off",
        )
        return web.json_response(await self.switch.status(repo))
