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


def signed_response(
    payload: dict[str, Any],
    *,
    since: str | None,
    sig: str | None = None,
    always: dict[str, Any] | None = None,
) -> web.Response:
    """*payload* with its ``sig``, or only ``unchanged`` when *since* matches it.

    The signature covers everything but the timestamp, so a poll that finds nothing
    new costs a few bytes instead of the whole body, on the wire and in the browser.

    *sig* replaces the computed signature when the caller already knows it. *always* is
    sent with ``unchanged`` too: small parts that move without the content changing.
    """
    sig = sig or signature(payload)
    generated_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    if since and since == sig:
        return web.json_response(
            {**(always or {}), "unchanged": True, "sig": sig, "generated_at": generated_at}
        )
    return web.json_response({**payload, "sig": sig, "generated_at": generated_at})


def without_slots(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*pages* for a client that holds their placements already (``?pages=<pages_sig>``).

    A board that places every item is most of the answer on a long history. ``kept`` tells
    the client to keep the ``targets`` and ``placements`` it has for that page.
    """
    heavy = ("targets", "placements")
    return [
        {**{k: v for k, v in p.items() if k not in heavy}, "kept": True}
        if any(k in p for k in heavy)
        else p
        for p in pages
    ]
