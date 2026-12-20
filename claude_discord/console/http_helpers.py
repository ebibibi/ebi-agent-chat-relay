"""Shared JSON responses and body validation for Console routes."""

import json
from typing import Any

from aiohttp import web


def error_response(message: str, status: int, **extra: Any) -> web.Response:
    return web.json_response({"error": message, **extra}, status=status)


async def json_object(
    request: web.Request,
    *,
    invalid: str = "invalid JSON",
    not_object: str = "the body must be a JSON object",
) -> tuple[dict[str, Any], web.Response | None]:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}, error_response(invalid, 400)
    if not isinstance(body, dict):
        return {}, error_response(not_object, 400)
    return body, None


async def settings_body(request: web.Request) -> tuple[dict[str, Any], web.Response | None]:
    """Keep the error wording used by the parent mode and decision settings."""
    return await json_object(
        request, invalid="body must be JSON", not_object="body must be a JSON object"
    )


async def preview_enabled(request: web.Request) -> bool | web.Response:
    """Preview switches accept only an explicit boolean and handle any decoding ValueError."""
    try:
        body = await request.json()
    except ValueError:
        return error_response("body must be JSON", 400)
    if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
        return error_response("enabled must be true or false", 400)
    return body["enabled"]
