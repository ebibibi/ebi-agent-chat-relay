"""``/api/pages``: how sessions, scripts and scheduled jobs add a screen to the Console."""

from __future__ import annotations

import json
import logging
from typing import Any

from aiohttp import web

from ..database.board_schema import MAX_BOARD_BYTES
from ..database.page_files import PageFileError
from ..database.pages_boards import get_board, put_board
from ..database.pages_cards import list_cards
from ..database.pages_repo import (
    DEFAULT_ITEM_LIMIT,
    STATE_OPEN,
    PageError,
    PageNotFoundError,
    PageRepository,
)
from .repository_handler import RepositoryHandler

logger = logging.getLogger(__name__)


_guarded = RepositoryHandler(
    "Pages are not available", invalid=(PageFileError, PageError), missing=PageNotFoundError
)


def _slug(request: web.Request) -> str:
    return request.match_info["slug"]


def _limit(request: web.Request) -> int:
    raw = request.query.get("limit", str(DEFAULT_ITEM_LIMIT))
    try:
        return int(raw)
    except ValueError as exc:
        raise PageError("limit must be an integer") from exc


@_guarded
async def handle_list_pages(request: web.Request, repo: PageRepository) -> web.Response:
    return web.json_response({"pages": [p.as_dict() for p in await repo.list_pages()]})


@_guarded
async def handle_put_page(request: web.Request, repo: PageRepository) -> web.Response:
    page = await repo.put_page(_slug(request), await request.json())
    return web.json_response({"status": "stored", "page": page.as_dict()})


async def _board_body(request: web.Request) -> Any:
    raw = await request.read()
    # JSON escapes make the sent text longer than what is stored, never four times as long.
    if len(raw) > 4 * MAX_BOARD_BYTES:
        raise PageError(f"a board is at most {MAX_BOARD_BYTES} bytes")
    try:
        return json.loads(raw)
    except RecursionError as exc:
        raise PageError("the JSON is nested too deep") from exc
    except ValueError as exc:  # bad JSON, bad UTF-8, or a number too long to read
        raise PageError("Invalid JSON") from exc


@_guarded
async def handle_put_board(request: web.Request, repo: PageRepository) -> web.Response:
    """Replace what a page of kind ``board`` shows; ``warnings`` name what will not be drawn."""
    page, warnings = await put_board(repo, _slug(request), await _board_body(request))
    return web.json_response(
        {"status": "stored", "page": page.as_dict(), "warnings": list(warnings)}
    )


@_guarded
async def handle_get_board(request: web.Request, repo: PageRepository) -> web.Response:
    return web.json_response((await get_board(repo, _slug(request))).as_dict())


@_guarded
async def handle_delete_page(request: web.Request, repo: PageRepository) -> web.Response:
    await repo.delete_page(_slug(request))
    return web.json_response({"status": "deleted"})


@_guarded
async def handle_list_items(request: web.Request, repo: PageRepository) -> web.Response:
    state = request.query.get("state", STATE_OPEN)
    target = request.query.get("target")
    group = request.query.get("group")
    items = await repo.list_items(_slug(request), state, _limit(request), target, group=group)
    return web.json_response({"items": [i.as_dict() for i in items]})


@_guarded
async def handle_list_cards(request: web.Request, repo: PageRepository) -> web.Response:
    """One card per group of items (the content they promote), with every row of the group."""
    state = request.query.get("state", STATE_OPEN)
    order = request.query.get("order")
    cards = await list_cards(repo, _slug(request), state, _limit(request), order=order)
    return web.json_response({"cards": cards})


@_guarded
async def handle_add_item(request: web.Request, repo: PageRepository) -> web.Response:
    item, created = await repo.add_item(_slug(request), await request.json())
    body: dict[str, Any] = {
        "status": "created" if created else "exists",
        "item": item.as_dict(),
    }
    return web.json_response(body, status=201 if created else 200)


@_guarded
async def handle_resolve_item(request: web.Request, repo: PageRepository) -> web.Response:
    item = await repo.resolve_item(_slug(request), request.match_info["key"], await request.json())
    return web.json_response({"status": "updated", "item": item.as_dict()})


@_guarded
async def handle_upload_file(request: web.Request, repo: PageRepository) -> web.Response:
    """Keep an image or video for this page's items; answer with the URL an item lists.

    The body is the raw file, ``Content-Type`` its type and ``X-Filename`` its percent-encoded
    name. It is streamed to disk with its own size limit: a video is far larger than the
    listener's JSON limit. Before it is kept, videos of long-resolved items are cleared, and an
    upload that would leave too little disk free is refused with 507.
    """
    slug = _slug(request)
    if await repo.get_page(slug) is None:
        raise PageNotFoundError(f"unknown page: {slug}")
    try:
        freed = await repo.prune_videos()
    except Exception:  # housekeeping must not cost the upload
        logger.exception("Could not clear old page videos")
    else:
        if freed:
            logger.info("Cleared %d bytes of videos from long-resolved page items", freed)
    stored = await repo.files.save(
        slug,
        request.content.iter_chunked(1024 * 1024),
        request.headers.get("Content-Type", ""),
        request.headers.get("X-Filename"),
        request.content_length,
    )
    return web.json_response(stored.as_dict(), status=201)


@_guarded
async def handle_actions(request: web.Request, repo: PageRepository) -> web.Response:
    from ..database import board_actions as actions

    slug = _slug(request)
    if request.method == "GET":
        if request.query.get("state", "open") != "open":
            raise PageError("state must be open")
        return web.json_response({"actions": await actions.pending(repo, slug)})
    try:
        await actions.resolve(repo, slug, request.match_info["key"], await _board_body(request))
    except actions.ConflictError:
        return web.json_response({"error": "not open"}, status=409)
    except actions.BoardError as exc:
        raise PageError(str(exc)) from exc
    return web.json_response({"ok": True})
