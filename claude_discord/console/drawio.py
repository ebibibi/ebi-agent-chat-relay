"""Revision-checked editing of existing Console deliveries and visible vault diagrams."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from xml.etree import ElementTree

from aiohttp import web

from .board_preview import PreviewSwitch
from .files import resolve_file
from .http_helpers import error_response, json_object
from .vault import VaultError

DRAWIO = PreviewSwitch("draw.io", "console.preview.drawio")
LIMIT = 2_000_000


def editor_origin() -> str:
    value = os.environ.get("CONSOLE_DRAWIO_ORIGIN", "").rstrip("/").lower()
    if not re.fullmatch(r"https?://[a-z0-9.-]+(?::[1-9][0-9]{0,4})?", value):
        return ""
    parsed = urlsplit(value)
    if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1"}:
        return ""
    try:
        if parsed.port == (443 if parsed.scheme == "https" else 80):
            return value.rsplit(":", 1)[0]
    except ValueError:
        return ""
    return value


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Diagram too large")
    return data


def _save(path: Path, xml: str, revision: str) -> bool:
    data = xml.encode()
    if (
        len(data) > LIMIT
        or "<!" in xml
        or ElementTree.fromstring(xml).tag not in {"mxfile", "mxGraphModel"}
    ):
        raise ValueError("Invalid diagram")
    with tempfile.NamedTemporaryFile(prefix=".console-", dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(data)
            out.close()
            temp.chmod(path.stat().st_mode & 0o777)
            if hashlib.sha256(_read(path)).hexdigest() != revision:
                return False
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    return True


class Diagrams:
    def __init__(self, server: Any, origin: str):
        self.server = server
        self.origin = origin
        self.lock = asyncio.Lock()

    def resolve(self, name: str) -> Path:
        if name.startswith("/console/api/files/"):
            parts = name.removeprefix("/console/api/files/").split("/")
            sessions = self.server.sessions
            if sessions and len(parts) == 3:
                root = sessions.frontend.files_dir
                found = resolve_file(root, *parts)
                if (
                    found
                    and found == root.resolve().joinpath(*parts)
                    and found.suffix.lower() == ".drawio"
                ):
                    return found
            raise VaultError("Unknown file")
        return self.server.vault.resolve(name, {".drawio"})[1]

    async def handle(self, request: web.Request) -> web.Response:
        if not await DRAWIO.active(self.server._settings_repo()):
            return error_response("Preview disabled", 404)
        body = {}
        if request.method == "POST":
            body, error = await json_object(request.clone(client_max_size=LIMIT * 6 + 4096))
            if error is not None:
                return error
        name = body.get("path") if request.method == "POST" else request.query.get("path")
        if not isinstance(name, str):
            return error_response("Missing diagram", 404)
        try:
            async with self.lock:
                path = await asyncio.to_thread(self.resolve, name)
                if request.method == "POST":
                    xml, rev = body.get("xml"), body.get("revision")
                    if not isinstance(xml, str) or not isinstance(rev, str):
                        return error_response("Missing XML or revision", 400)
                    if not await asyncio.to_thread(_save, path, xml, rev):
                        return error_response("Diagram changed on disk", 409)
                    data = xml.encode()
                else:
                    data = await asyncio.to_thread(_read, path)
                revision = hashlib.sha256(data).hexdigest()
                if request.query.get("since") == revision:
                    return web.json_response({"revision": revision})
                return web.json_response(
                    {
                        "revision": revision,
                        "xml": data.decode(),
                        "origin": self.origin,
                        "file": str(path),
                    },
                    headers={"Cache-Control": "no-store"},
                )
        except (OSError, VaultError):
            return error_response("Unknown diagram", 404)
        except (ValueError, ElementTree.ParseError):
            return error_response("Invalid or oversized diagram", 400)
