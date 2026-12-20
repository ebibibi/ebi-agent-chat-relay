"""The part that faces the internet, and holds nothing worth stealing.

It does exactly three things: verify the inbound token, put the activity on a
queue, and answer. It cannot reply to Teams — it has no client secret — and it
cannot reach the session host, which has no listening port. What an attacker
gets by owning it is the traffic that flows through it from that moment on.

Why it verifies rather than forwarding blindly
----------------------------------------------
Passing unverified bodies to the queue would make the queue the trust boundary
and the session host the thing that has to check. That is worse in both
directions: the queue would carry attacker-controlled junk, and the host would
need the Bot Connector's keys to judge it. Verifying here means the queue only
ever contains activities Microsoft signed, and the host can spend its trust on
one thing — that this process did its job — which the envelope records.

The invoke compromise
---------------------
Teams reads the HTTP response body as the answer to a card press, within
seconds. This process cannot know whether the prompt is still live, so it
acknowledges every well-formed press and enqueues it. The user sees the press
succeed even when the prompt has expired; the *effect* is still refused, on the
host, by the registry that owns the prompt. Precision of feedback, traded for
keeping the host off the internet.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

from aiohttp import web

from ..activity import INVOKE
from ..auth import claimed_service_url
from ..config import DEFAULT_ENDPOINT_PATH
from ..inbound import DEFAULT_MAX_BODY_BYTES, Verifier, invoke_message, verify_request
from .envelope import Envelope, EnvelopeTooLargeError

logger = logging.getLogger(__name__)

__all__ = ["RelayReceiver"]

#: What a card press gets back. Deliberately says nothing about whether the
#: prompt was live: this process does not know, and inventing an answer would
#: be worse than a neutral one.
_INVOKE_ACK = ""


class Queue(Protocol):
    async def push(self, text: str) -> None: ...


class RelayReceiver:
    """An HTTPS endpoint that verifies, enqueues, and forgets."""

    def __init__(
        self,
        verifier: Verifier,
        queue: Queue,
        *,
        path: str = DEFAULT_ENDPOINT_PATH,
        max_body_bytes: int = DEFAULT_MAX_BODY_BYTES,
        now: Any = None,
    ) -> None:
        self._verifier = verifier
        self._queue = queue
        self.path = path
        self._max_body_bytes = max_body_bytes
        self._now = now

    def add_routes(self, app: web.Application) -> None:
        app.router.add_post(self.path, self.handle)
        app.router.add_get("/healthz", self._healthz)

    async def handle(self, request: web.Request) -> web.Response:
        result = await verify_request(request, self._verifier, self._max_body_bytes, logger)
        if isinstance(result, web.Response):
            return result
        payload = result.payload

        # Address from the *token's* claim, never the body's. Same rule the
        # inline endpoint enforces; moving machines must not lose it.
        service_url = claimed_service_url(result.claims) or result.body_service_url
        if not isinstance(service_url, str) or not service_url:
            logger.error("Verified token carried no serviceurl — refusing to enqueue")
            return web.json_response({"error": "unauthorized"}, status=401)

        is_invoke = isinstance(payload, dict) and payload.get("type") == INVOKE
        try:
            envelope = (
                Envelope.wrap(payload, service_url, now=self._now)
                if self._now
                else Envelope.wrap(payload, service_url)
            )
            await self._queue.push(envelope.encode())
        except EnvelopeTooLargeError as exc:
            # Loud and specific: the message is gone either way, and "too big"
            # is something an operator can act on.
            logger.error("Dropped an oversized Teams activity: %s", exc)
            return self._answer(is_invoke)
        except Exception:
            # The queue is down. 5xx makes Teams redeliver, which is exactly
            # what should happen — unlike a failure *after* the work is safely
            # stored, this one has lost the message.
            logger.exception("Failed to enqueue a Teams activity")
            return web.json_response({"error": "unavailable"}, status=503)

        return self._answer(is_invoke)

    def _answer(self, is_invoke: bool) -> web.Response:
        if is_invoke:
            return invoke_message(_INVOKE_ACK)
        return web.json_response({"status": "ok"})

    async def _healthz(self, _request: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})
