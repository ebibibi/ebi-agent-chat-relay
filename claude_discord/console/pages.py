"""``/console/api/pages``: the signed-in person's side of declarative pages.

Automation defines pages over ``/api/pages`` (see ``ext/pages_api.py``); the same definitions can
be made here with a Console sign-in, which is how the demo seeds one. When a person changes an
item's state, who resolved it is recorded as "person" and never taken from the request, so the
record can tell a click from an automated check. The person may paste the link to what they
posted; it is checked like any other link.

Files uploaded to a page are served here to the signed-in person only, with the type their bytes
prove, inert (``nosniff`` and a sandboxing CSP) and inline unless ``?download=1``.

Board pages (ADR-0048) are a development preview: while it is off the menu leaves them out and
their board answers 404.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote

from aiohttp import web

from ..database.pages_boards import get_board
from ..database.pages_cards import list_cards
from ..database.pages_repo import (
    KIND_BOARD,
    STATE_OPEN,
    PageError,
    PageNotFoundError,
    PageRepository,
)
from .board_preview import BOARDS
from .unchanged import signed_response

RESOLVED_BY_PERSON = "person"


class PageRoutes:
    """Reads the repository from the API server per call: setup attaches it after construction."""

    def __init__(self, api: Any, settings: Callable[[], Any] = lambda: None) -> None:
        self.api = api
        #: The settings table, where the choice to see board pages is kept.
        self.settings = settings

    async def listed(self, repo: PageRepository) -> list[dict[str, Any]]:
        """The pages the menu shows: board pages only while their preview is on."""
        pages = await repo.list_pages()
        if any(p.kind == KIND_BOARD for p in pages) and not await BOARDS.active(self.settings()):
            pages = [p for p in pages if p.kind != KIND_BOARD]
        return [p.as_dict() for p in pages]

    async def _run(
        self, action: Callable[[PageRepository], Awaitable[dict[str, Any]]]
    ) -> web.Response:
        repo = getattr(self.api, "page_repo", None)
        if not isinstance(repo, PageRepository):
            return web.json_response({"error": "pages are not available"}, status=404)
        try:
            return web.json_response(await action(repo))
        except json.JSONDecodeError:
            return web.json_response({"error": "invalid JSON"}, status=400)
        except PageError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except PageNotFoundError as exc:
            return web.json_response({"error": str(exc)}, status=404)

    async def define(self, request: web.Request) -> web.Response:
        async def action(repo: PageRepository) -> dict[str, Any]:
            page = await repo.put_page(request.match_info["slug"], await request.json())
            return {"page": page.as_dict()}

        return await self._run(action)

    async def board(self, request: web.Request) -> web.Response:
        """The page's board, or only ``unchanged`` when ``?since=`` names what the browser has."""
        repo = getattr(self.api, "page_repo", None)
        if not isinstance(repo, PageRepository) or not await BOARDS.active(self.settings()):
            return web.json_response({"error": "pages are not available"}, status=404)
        try:
            stored = await get_board(repo, request.match_info["slug"])
        except PageError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except PageNotFoundError as exc:
            return web.json_response({"error": str(exc)}, status=404)
        return signed_response(stored.as_dict(), since=request.query.get("since"))

    async def items(self, request: web.Request) -> web.Response:
        async def action(repo: PageRepository) -> dict[str, Any]:
            state = request.query.get("state", STATE_OPEN)
            target = request.query.get("target")
            items = await repo.list_items(request.match_info["slug"], state, target=target)
            return {"items": [i.as_dict() for i in items]}

        return await self._run(action)

    async def cards(self, request: web.Request) -> web.Response:
        async def action(repo: PageRepository) -> dict[str, Any]:
            state = request.query.get("state", STATE_OPEN)
            return {"cards": await list_cards(repo, request.match_info["slug"], state)}

        return await self._run(action)

    async def add(self, request: web.Request) -> web.Response:
        async def action(repo: PageRepository) -> dict[str, Any]:
            item, _ = await repo.add_item(request.match_info["slug"], await request.json())
            return {"item": item.as_dict()}

        return await self._run(action)

    async def change(self, request: web.Request) -> web.Response:
        async def action(repo: PageRepository) -> dict[str, Any]:
            body = await request.json()
            item = await repo.resolve_item(
                request.match_info["slug"],
                request.match_info["key"],
                {
                    "state": body.get("state"),
                    "result_url": body.get("result_url") or "",
                }
                if isinstance(body, dict)
                else {"state": None},
                resolved_by=RESOLVED_BY_PERSON,
            )
            return {"item": item.as_dict()}

        return await self._run(action)

    async def file(self, request: web.Request) -> web.StreamResponse:
        """A file uploaded to a page, for preview (inline) or saving (``?download=1``)."""
        repo = getattr(self.api, "page_repo", None)
        if not isinstance(repo, PageRepository):
            return web.json_response({"error": "pages are not available"}, status=404)
        found = await asyncio.to_thread(
            repo.files.describe,
            request.match_info["slug"],
            request.match_info["token"],
            request.match_info["name"],
        )
        path = (
            None
            if found is None
            else repo.files.resolve(
                request.match_info["slug"], request.match_info["token"], found.name
            )
        )
        if found is None or path is None:
            return web.json_response({"error": "unknown file"}, status=404)
        disposition = "attachment" if request.query.get("download") == "1" else "inline"
        return web.FileResponse(
            path,
            headers={
                "Content-Type": found.mime,
                "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(found.name)}",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "Cache-Control": "private, max-age=300",
            },
        )


def register_actions(
    router: web.UrlDispatcher, server: Any, prefix: str, identity: Callable[[web.Request], str]
) -> None:
    from ..database import board_actions as actions

    async def handle(request: web.Request) -> web.Response:
        slug = request.match_info["slug"]
        actor = identity(request)
        if request.method == "POST" and slug in server.providers.providers:
            return await server.providers.handle(request, actor)
        repo = getattr(server.api, "page_repo", None)
        if not isinstance(repo, PageRepository) or not await BOARDS.active(server._settings_repo()):
            return web.json_response({"error": "unavailable"}, status=404)
        try:
            if request.method == "GET":
                return web.json_response(
                    await actions.result(repo, slug, request.match_info["key"], actor)
                )
            return web.json_response(
                await actions.submit(
                    repo,
                    slug,
                    actor,
                    await request.json(),
                    lambda files: server._reply_files(files)[1] is None,
                )
            )
        except actions.ConflictError:
            return web.json_response({"error": "stale action"}, status=409)
        except PageNotFoundError:
            return web.json_response({"error": "unknown board or action"}, status=404)
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)

    path = prefix + "/pages/{slug}/actions"
    router.add_post(path, handle)
    router.add_get(path + "/{key}", handle)
