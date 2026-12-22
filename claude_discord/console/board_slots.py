"""Trusted, in-process board slots. Push payloads cannot populate this registry."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from aiohttp import web

from ..database.pages_repo import KIND_BOARD, PageRepository
from .board_preview import BOARDS
from .http_helpers import error_response as _error


@dataclass(frozen=True)
class Placement:
    node: str
    reason: str
    token: str
    brief: str = ""
    jump: str = ""  # Optional board node when the choice has no row of its own.


@dataclass(frozen=True)
class BoardSlots:
    nodes: dict[str, str]
    placements: dict[str, Placement]
    # The writer must check the revision again at the point of mutation.
    place: Callable[[str, str, str, str], Awaitable[bool]] | None = None

    def public(self) -> dict[str, Any]:
        return {
            "targets": self.nodes,
            "placements": {
                item: {
                    "node": p.node,
                    "reason": p.reason,
                    "token": p.token if self.place else None,
                    **({"jump": p.jump} if p.jump else {}),
                }
                for item, p in self.placements.items()
                if p.node in self.nodes
            },
        }


async def enabled(server: Any, slug: str) -> BoardSlots | None:
    if hasattr(server, "providers") and slug in server.providers.providers:
        return await server.providers.slots(slug)
    slots = server.board_slots.get(slug)
    repo = getattr(server.api, "page_repo", None)
    if (
        not slots
        or not isinstance(repo, PageRepository)
        or not await BOARDS.active(server._settings_repo())
    ):
        return None
    page = await repo.get_page(slug)
    return slots if page and page.kind == KIND_BOARD else None


async def brief(server: Any, item: str) -> str:
    parts = []
    for slug in set(getattr(server, "board_slots", {})) | set(
        getattr(getattr(server, "providers", None), "providers", {})
    ):
        slots = await enabled(server, slug)
        if slots and (p := slots.placements.get(item)) and p.node in slots.nodes and p.brief:
            parts.append(p.brief)
    return "\n".join(parts)


def register(
    router: web.UrlDispatcher, server: Any, prefix: str, identity: Callable[[web.Request], str]
) -> None:
    async def place(request: web.Request) -> web.Response:
        slots = await enabled(server, request.match_info["slug"])
        if not slots or not slots.place:
            raise web.HTTPNotFound()
        try:
            body = await request.json()
        except ValueError as exc:
            raise web.HTTPBadRequest() from exc
        if (
            not isinstance(body, dict)
            or set(body) != {"item", "token", "node"}
            or not all(isinstance(v, str) for v in body.values())
        ):
            raise web.HTTPBadRequest()
        item, node, token = body["item"], body["node"], body["token"]
        p = slots.placements.get(item)
        if (
            not p
            or not token
            or token != p.token
            or node not in slots.nodes
            or not await slots.place(item, node, token, identity(request))
        ):
            return _error("stale placement", 409)
        if hasattr(server, "providers"):
            server.providers.menu_slots.pop(request.match_info["slug"], None)
        return web.json_response({"ok": True})

    router.add_post(prefix + "/pages/{slug}/place", place)
