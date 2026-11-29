"""``/api/threads/{id}/reviews`` and ``/api/reviews``: an agent's side of review decks (ADR-0030).

A thread registers a deck of small visual checks; the person answers them in the Console
(``console/reviews.py``) and the result arrives in the thread as a message. Here the agent
registers, reads back and withdraws its decks, and uploads the images its cards show.
"""

from __future__ import annotations

import json
import logging
from urllib.parse import quote

from aiohttp import web

from ..database.page_files import TYPES, PageFileError, declared_type, parse_url
from ..database.review_repo import FILES_SLUG, ReviewDeckLimitError, ReviewDeckRepository
from ..review_deck import FILES_PREFIX, ReviewDeckError, parse_deck, refusal

logger = logging.getLogger(__name__)


def _unavailable() -> web.Response:
    return web.json_response({"error": "review decks are not available"}, status=503)


def _thread(request: web.Request) -> int | None:
    try:
        value = int(request.match_info["thread_id"])
    except ValueError:
        return None
    return value if value > 0 else None


async def handle_put_deck(request: web.Request, repo: ReviewDeckRepository | None) -> web.Response:
    """POST /api/threads/{thread_id}/reviews — register a deck; 201 with its Console link."""
    if repo is None:
        return _unavailable()
    thread_id = _thread(request)
    if thread_id is None:
        return web.json_response({"error": "Invalid thread_id"}, status=400)
    try:
        body = await request.json()
    except json.JSONDecodeError:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    try:
        spec = parse_deck(body)
    except ReviewDeckError as exc:
        return web.json_response(refusal(exc), status=400)
    try:
        deck = await repo.put(thread_id, spec)
    except ReviewDeckLimitError as exc:
        return web.json_response({"error": str(exc)}, status=409)
    return web.json_response({"deck": deck.as_dict()}, status=201)


async def handle_list_decks(
    request: web.Request, repo: ReviewDeckRepository | None
) -> web.Response:
    """GET /api/threads/{thread_id}/reviews — the thread's decks, newest first."""
    if repo is None:
        return _unavailable()
    thread_id = _thread(request)
    if thread_id is None:
        return web.json_response({"error": "Invalid thread_id"}, status=400)
    decks = await repo.list_for_thread(thread_id)
    return web.json_response({"decks": [d.as_dict() for d in decks]})


async def handle_get_deck(request: web.Request, repo: ReviewDeckRepository | None) -> web.Response:
    """GET /api/reviews/{deck_id} — one deck with its result once it was answered."""
    if repo is None:
        return _unavailable()
    deck = await repo.get(request.match_info["deck_id"])
    if deck is None:
        return web.json_response({"error": "unknown review deck"}, status=404)
    return web.json_response({"deck": deck.as_dict()})


async def handle_withdraw_deck(
    request: web.Request, repo: ReviewDeckRepository | None
) -> web.Response:
    """DELETE /api/threads/{thread_id}/reviews/{deck_id} — take back an open deck."""
    if repo is None:
        return _unavailable()
    thread_id = _thread(request)
    if thread_id is None:
        return web.json_response({"error": "Invalid thread_id"}, status=400)
    withdrawn = await repo.withdraw(thread_id, request.match_info["deck_id"])
    return web.json_response({"status": "withdrawn" if withdrawn else "not open"})


def file_url(token: str, name: str) -> str:
    return f"{FILES_PREFIX}{token}/{quote(name, safe='')}"


async def handle_upload_file(
    request: web.Request, repo: ReviewDeckRepository | None
) -> web.Response:
    """POST /api/reviews/files — keep an image a card shows; answer with the URL to list.

    The body is the raw image, ``Content-Type`` its type and ``X-Filename`` its percent-encoded
    name, exactly as for page files. Only images: a deck is looked at, not played.
    """
    if repo is None:
        return _unavailable()
    try:
        mime = declared_type(request.headers.get("Content-Type", ""))
        if TYPES[mime][0] != "image":
            raise PageFileError("only images can be attached to a review card", 415)
        stored = await repo.files.save(
            FILES_SLUG,
            request.content.iter_chunked(1024 * 1024),
            mime,
            request.headers.get("X-Filename"),
            request.content_length,
        )
    except PageFileError as exc:
        return web.json_response({"error": str(exc)}, status=exc.status)
    parts = parse_url(stored.url)
    if parts is None:  # pragma: no cover — PageFiles always answers its own URL shape
        logger.error("review file stored under an unexpected URL: %s", stored.url)
        return web.json_response({"error": "the file could not be stored"}, status=500)
    _, token, name = parts
    return web.json_response({**stored.as_dict(), "url": file_url(token, name)}, status=201)
