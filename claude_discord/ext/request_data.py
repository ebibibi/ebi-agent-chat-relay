"""Request parsing shared by the automation API handlers."""

import json
import re
from typing import Any

from aiohttp import web


async def read_json(request: web.Request) -> tuple[Any, web.Response | None]:
    """Keep JSON null distinct from malformed input. Each route validates its own shape."""
    try:
        return await request.json(), None
    except json.JSONDecodeError:
        return None, web.json_response({"error": "Invalid JSON"}, status=400)


def path_thread_id(request: web.Request) -> int | web.Response:
    """Routes that require an integer but impose no positivity check."""
    try:
        return int(request.match_info["thread_id"])
    except (ValueError, KeyError):
        return web.json_response({"error": "Invalid thread_id"}, status=400)


def positive_int(value: object) -> int | None:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


async def read_close_request(request: web.Request) -> tuple[int, dict[str, Any]] | web.Response:
    """Both close routes validate the target first, then apply their own caller rules."""
    thread_id = positive_int(request.match_info.get("thread_id"))
    if thread_id is None:
        return web.json_response({"error": "Invalid thread_id"}, status=400)
    body, error = await read_json(request)
    if error is not None:
        return error
    if not isinstance(body, dict):
        return web.json_response({"error": "Body must be a JSON object"}, status=400)
    return thread_id, body


def sanitize_log(value: object) -> str:
    """Sanitize user-provided values before writing to logs.

    Strips newline and carriage-return characters to prevent log injection
    attacks where an attacker embeds fake log entries in a single field.
    """
    return re.sub(r"[\r\n]", " ", str(value))
