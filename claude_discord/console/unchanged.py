"""Polled JSON that answers ``unchanged`` when the client already holds the content.

The Console polls several endpoints every few seconds and most polls find nothing
new. A response carries ``sig`` (a hash of the payload); a client that sends it back as
``?since=`` gets ``{"unchanged": true, "sig": ...}`` instead of the whole body while the
content is the same. A client that never sends ``since`` sees the full body as before.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from aiohttp import web


def signature(payload: dict[str, Any]) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:32]


def signed_response(payload: dict[str, Any], *, since: str | None) -> web.Response:
    """*payload* with its ``sig``, or only ``unchanged`` when *since* matches it.

    The signature covers everything but the timestamp, so a poll that finds nothing
    new costs a few bytes instead of the whole body, on the wire and in the browser.
    """
    sig = signature(payload)
    generated_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    if since and since == sig:
        return web.json_response({"unchanged": True, "sig": sig, "generated_at": generated_at})
    return web.json_response({**payload, "sig": sig, "generated_at": generated_at})
