"""Shared responses and body validation for Console routes."""

import asyncio
import json
from typing import Any
from urllib.parse import quote

from aiohttp import web

from ..database.page_files import PageFiles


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


async def stored_file_response(
    request: web.Request, files: PageFiles, slug: str, *, images_only: bool, allow_download: bool
) -> web.StreamResponse:
    """Serve a stored upload with its detected type and the route's display policy."""
    token, name = request.match_info["token"], request.match_info["name"]
    found = await asyncio.to_thread(files.describe, slug, token, name)
    path = None if found is None else files.resolve(slug, token, found.name)
    if found is None or path is None or (images_only and found.kind != "image"):
        return error_response("unknown file", 404)
    download = allow_download and request.query.get("download") == "1"
    disposition = "attachment" if download else "inline"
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
