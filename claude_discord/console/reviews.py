"""``/console/api/reviews``: the signed-in person's side of review decks (ADR-0030).

The person reads a deck, swipes through its cards and sends the answers. The answers are
checked against the deck, kept with it, and delivered to the thread that registered it the
way a Console reply is (``ConsoleServer._deliver``), so its agent continues from them: no
second way of resuming a thread exists for decks. Who sent the result is the signed-in
identity, never something the browser says.

Images uploaded for decks are served here to the signed-in person only, with the type their
bytes prove, inert (``nosniff`` and a sandboxing CSP).
"""

from __future__ import annotations

import json
import logging
from typing import Any, Protocol

from aiohttp import web

from ..database.review_repo import FILES_SLUG, STATE_OPEN, ReviewDeckRepository
from ..review_deck import (
    ReviewDeckError,
    build_result,
    parse_submission,
    refusal,
    result_message,
)
from .http_helpers import error_response as _error
from .http_helpers import stored_file_response

logger = logging.getLogger(__name__)


class _Server(Protocol):
    api: Any

    async def _deliver(
        self, item_id: str, text: str, who: str, *, metered: bool
    ) -> web.Response: ...

    async def _attach_long_text(self, text: str) -> tuple[str, web.Response | None]: ...


class ReviewRoutes:
    """Reads the repository from the API server per call: setup attaches it after construction."""

    def __init__(self, server: _Server, identity_key: Any) -> None:
        self.server = server
        self._identity = identity_key

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        router.add_get(f"{prefix}/reviews/files/{{token}}/{{name}}", self.file)
        router.add_get(f"{prefix}/reviews/{{deck_id}}", self.read)
        router.add_post(f"{prefix}/reviews/{{deck_id}}/submit", self.submit)
        router.add_post(f"{prefix}/reviews/{{deck_id}}/withdraw", self.withdraw)

    def _repo(self) -> ReviewDeckRepository | None:
        repo = getattr(self.server.api, "review_repo", None)
        return repo if isinstance(repo, ReviewDeckRepository) else None

    async def open_decks(self) -> list[dict[str, Any]]:
        """The open decks for the board's menu; an unreadable table answers none."""
        repo = self._repo()
        if repo is None:
            return []
        try:
            return [d.summary() for d in await repo.list_open()]
        except Exception:
            logger.exception("console: could not read review decks")
            return []

    async def read(self, request: web.Request) -> web.Response:
        repo = self._repo()
        if repo is None:
            return _error("review decks are not available", 404)
        deck = await repo.get(request.match_info["deck_id"])
        if deck is None:
            return _error("unknown review deck", 404)
        return web.json_response({"deck": deck.as_dict()})

    async def submit(self, request: web.Request) -> web.Response:
        """Check the answers, close the deck and hand the result to its thread."""
        repo = self._repo()
        if repo is None:
            return _error("review decks are not available", 404)
        deck = await repo.get(request.match_info["deck_id"])
        if deck is None:
            return _error("unknown review deck", 404)
        if deck.state != STATE_OPEN:
            return _error(f"this deck is already {deck.state}", 409)
        try:
            body = await request.json()
        except json.JSONDecodeError:
            return _error("invalid JSON", 400)
        try:
            submission = parse_submission(body, list(deck.spec.cards))
        except ReviewDeckError as exc:
            return web.json_response(refusal(exc), status=400)
        result = build_result(deck.id, deck.spec, submission)
        who = str(request[self._identity])
        # Claim first: two phones sending at once deliver one result, not two.
        if not await repo.claim_submission(deck.id, result, who):
            return _error("this deck was answered or withdrawn meanwhile", 409)
        text, err = await self.server._attach_long_text(result_message(result))
        delivered = err or await self.server._deliver(f"t{deck.thread_id}", text, who, metered=True)
        if delivered.status >= 300:
            # The thread did not get it: keep the deck answerable rather than lose the work.
            await repo.release_submission(deck.id)
            return delivered
        logger.info("console: review deck %s answered for thread %s", deck.id, deck.thread_id)
        return web.json_response({"status": "delivered", "result": result}, status=202)

    async def withdraw(self, request: web.Request) -> web.Response:
        """The person drops an open deck without answering it; nothing goes to the thread."""
        repo = self._repo()
        if repo is None:
            return _error("review decks are not available", 404)
        deck = await repo.get(request.match_info["deck_id"])
        if deck is None:
            return _error("unknown review deck", 404)
        if not await repo.withdraw(deck.thread_id, deck.id):
            return _error("this deck was answered or withdrawn meanwhile", 409)
        logger.info("console: review deck %s withdrawn by the person", deck.id)
        return web.json_response({"withdrawn": True})

    async def file(self, request: web.Request) -> web.StreamResponse:
        repo = self._repo()
        if repo is None:
            return _error("review decks are not available", 404)
        return await stored_file_response(
            request, repo.files, FILES_SLUG, images_only=True, allow_download=False
        )
