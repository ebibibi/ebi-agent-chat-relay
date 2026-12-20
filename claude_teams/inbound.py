"""HTTP handling shared by the inline Teams endpoint and the queue receiver."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Protocol

from aiohttp import web

from .auth import TokenError

DEFAULT_MAX_BODY_BYTES = 512 * 1024


class Verifier(Protocol):
    async def verify(
        self, authorization: str | None, *, service_url: str | None
    ) -> dict[str, Any]: ...


@dataclass(frozen=True)
class VerifiedRequest:
    payload: Any
    claims: dict[str, Any]
    body_service_url: str | None


async def verify_request(
    request: web.Request, verifier: Verifier, max_body_bytes: int, logger: logging.Logger
) -> VerifiedRequest | web.Response:
    """Bound the read and verify the token before either receiver dispatches work."""
    declared = request.content_length
    if declared is not None and declared > max_body_bytes:
        return web.json_response({"error": "payload too large"}, status=413)
    raw = await request.content.read(max_body_bytes + 1)
    if len(raw) > max_body_bytes:
        return web.json_response({"error": "payload too large"}, status=413)
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return web.json_response({"error": "invalid request"}, status=400)

    service_url = payload.get("serviceUrl") if isinstance(payload, dict) else None
    if not isinstance(service_url, str):
        service_url = None
    try:
        claims = await verifier.verify(
            request.headers.get("Authorization"), service_url=service_url
        )
    except TokenError as exc:
        # Keep the reason in the receiver's local log, out of the HTTP response.
        logger.warning("Rejected inbound Teams activity: %s", exc)
        return web.json_response({"error": "unauthorized"}, status=401)
    return VerifiedRequest(payload, claims, service_url)


def invoke_message(text: str) -> web.Response:
    return web.json_response(
        {"statusCode": 200, "type": "application/vnd.microsoft.activity.message", "value": text}
    )
