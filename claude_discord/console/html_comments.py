"""Read delivered HTML and route human comments to its owning conversation."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import os
import re
from array import array
from collections.abc import Callable
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from aiohttp import web

from ..database.html_comment_repo import HtmlCommentRepository
from ..html_comment import (
    HtmlCommentError,
    comment_message,
    commentable_path,
    parse_anchor,
    parse_body,
)
from .board_preview import HTML_COMMENTS
from .files import resolve_file
from .http_helpers import error_response, json_object

logger = logging.getLogger(__name__)
LIMIT = 10 * 1024 * 1024  # A document; agents' reports with embedded data reach several MB.
_IMAGE_LIMIT = 2 * 1024 * 1024  # One inlined sibling image.
_MAX_EMBEDDED = 8 * 1024 * 1024  # Count encoded bytes per occurrence, including repeated URLs.
_TYPES = {
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".gif": "gif",
    ".webp": "webp",
    ".svg": "svg+xml",
}
_ATTR = re.compile(r"""\s([^\s=/>]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""")
_URL = re.compile(r"""\burl\(\s*(?:"([^"]*)"|'([^']*)'|([^\s()'"]+))\s*\)""", re.I)


def _html_script_hosts() -> str:
    """Accept only HTTPS host names, never paths, wildcards or CSP directives."""
    configured = os.environ.get(
        "CONSOLE_HTML_SCRIPT_HOSTS",
        "https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://unpkg.com "
        "https://fonts.googleapis.com https://fonts.gstatic.com https://code.jquery.com",
    )
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    origin = re.compile(rf"https://{label}(?:\.{label})*", re.ASCII | re.IGNORECASE)
    return " ".join(host for host in configured.split() if origin.fullmatch(host))


_HTML_SCRIPT_HOSTS = _html_script_hosts()
#: The scripted review document (GET .../html-comments/view). It is the only frame: iOS Safari
#: left a sandboxed srcdoc frame nested in another sandboxed frame blank (ADR-0057).
VIEW_HEADERS = {
    "Content-Security-Policy": (
        "sandbox allow-scripts; default-src 'none'; "
        f"script-src 'unsafe-inline' 'unsafe-eval' {_HTML_SCRIPT_HOSTS}; "
        f"style-src 'unsafe-inline' {_HTML_SCRIPT_HOSTS}; font-src data: {_HTML_SCRIPT_HOSTS}; "
        f"img-src data: blob: {_HTML_SCRIPT_HOSTS}; connect-src 'none'; frame-src 'none'; "
        "frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
    ),
    "X-Frame-Options": "SAMEORIGIN",
}

_WS = "[\t\n\f\r ]"
_TRIVIA = re.compile(_WS + "*")
_COMMENT = re.compile(r"<!--(?:-?>|.*?--!?>)", re.S)
_DOCTYPE = re.compile(rf"<!doctype{_WS}+html\b[^>]*>", re.I | re.A)
_HTML_TAG = re.compile("<html", re.I)
_HEAD_TAG = re.compile("<head", re.I)
_TAG_ATTR = re.compile(
    rf"""{_WS}+[^\s"'<>/=]+(?:{_WS}*={_WS}*(?:"[^"]*"|'[^']*'|[^\s"'<>`=]+))?""", re.A
)
_TAG_END = re.compile(_WS + "*>")


def insert_overlay(html: str, overlay: str) -> str:
    """Put the overlay before any page script: after <head>, else after the doctype."""
    if re.search(r"</script|<!--", overlay, re.I):
        raise ValueError("The overlay would end its script element early")
    # Only inspect the prologue: a fake head in a later comment or script must not count.
    pos = 1 if html.startswith("\ufeff") else 0

    def consume(pattern: re.Pattern[str]) -> bool:
        nonlocal pos
        match = pattern.match(html, pos)
        if match:
            pos = match.end()
        return match is not None

    def skip_trivia() -> None:
        consume(_TRIVIA)
        while consume(_COMMENT):
            consume(_TRIVIA)

    def start_tag(name: re.Pattern[str]) -> bool:
        # Stop at ambiguous markup and fall back to the doctype boundary.
        nonlocal pos
        start = pos
        if not consume(name):
            return False
        while consume(_TAG_ATTR):
            pass
        if consume(_TAG_END):
            return True
        pos = start
        return False

    skip_trivia()
    doctype = pos if consume(_DOCTYPE) else 0
    skip_trivia()
    start_tag(_HTML_TAG)
    skip_trivia()
    at = pos if start_tag(_HEAD_TAG) else doctype
    return html[:at] + "<script>" + overlay + "</script>" + html[at:]


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("File too large")
    return data


class _Images(HTMLParser):
    """Patch only the URL spans, preserving the original markup and scripts."""

    def __init__(self, html: str, files: dict[str, Path | None]):
        super().__init__(convert_charrefs=False)
        self.files = files
        self.lines = array("I", [0])
        self.lines.extend(m.end() for m in re.finditer("\n", html))
        self.cache: dict[str, str | None] = {}
        self.remaining = _MAX_EMBEDDED
        self.parts: list[str] = []
        self.html = html
        self.cursor = 0

    def _offset(self) -> int:
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def _replace(self, url: str, start: int) -> None:
        value = unescape(url).strip()
        if not self.remaining or re.match(r"[/\\#?]|[a-zA-Z][\w+.-]*:", value):
            return
        name = unquote(re.split("[?#]", value, maxsplit=1)[0].rsplit("/", 1)[-1])
        path = self.files.get(name)
        if not path:
            return
        if name not in self.cache:
            try:
                if path.stat().st_size > min(_IMAGE_LIMIT, self.remaining * 3 // 4):
                    self.cache[name] = None
                    return
                data = _read(path)
            except (OSError, ValueError):
                self.cache[name] = None
                return
            mime = _TYPES[path.suffix.lower()]
            encoded = f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")
            self.cache[name] = encoded if len(encoded) <= self.remaining else None
        replacement = self.cache[name]
        if replacement and len(replacement) <= self.remaining:
            self.remaining -= len(replacement)
            self.parts.extend((self.html[self.cursor : start], replacement))
            self.cursor = start + len(url)

    def _css(self, text: str, offset: int) -> None:
        for match in _URL.finditer(text):
            group = match.lastindex or 1
            self._replace(match[group], offset + match.start(group))

    def handle_data(self, data: str) -> None:
        if self.cdata_elem == "style":
            self._css(data, self._offset())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for match in _ATTR.finditer(self.get_starttag_text() or ""):
            attr = match[1].lower()
            group = match.lastindex or 2
            offset = self._offset() + match.start(group)
            if attr == "src" and tag == "img":
                self._replace(match[group], offset)
            elif attr == "style":
                self._css(match[group], offset)


def inline_images(html: str, root: Path, key: str) -> str:
    if not re.fullmatch(r"[1-9][0-9]{0,19}", key):
        return html
    root = root.resolve()
    folder = root / key
    if folder.is_symlink() or not folder.is_dir():
        return html
    files: dict[str, Path | None] = {}
    for token in folder.iterdir():
        if token.is_symlink() or not token.is_dir():
            continue
        for path in token.iterdir():
            if path.suffix.lower() not in _TYPES or path.is_symlink() or not path.is_file():
                continue
            files[path.name] = None if path.name in files else path
    if not files:
        return html
    parser = _Images(html, files)
    try:
        parser.feed(html)
        parser.close()
    except AssertionError:  # HTMLParser rejects some malformed declarations.
        return html
    return "".join([*parser.parts, html[parser.cursor :]])


def _html(file: Path, data: bytes) -> str:
    html = data.decode("utf-8", errors="replace")
    return inline_images(html, file.parents[2], file.parents[1].name)


def _document(file: Path, since: str | None) -> dict[str, str]:
    data = _read(file)
    revision = hashlib.sha256(data).hexdigest()
    result = {"revision": revision}
    if revision != since:
        result["html"] = _html(file, data)
    return result


class HtmlCommentRoutes:
    def __init__(self, server: Any, identity: Callable[[web.Request], str]):
        self.server = server
        self.identity = identity

    def register(self, router: web.UrlDispatcher, prefix: str) -> None:
        base = prefix + "/html-comments"
        router.add_get(base, self.handle)
        router.add_get(base + "/view", self.view)
        router.add_post(base, self.handle)
        router.add_post(base + "/{id}/replies", self.handle)
        router.add_post(base + "/{id}/resolve", self.handle)

    def _resolve(self, path: str) -> Path | None:
        parts = commentable_path(path)
        root = self.server._files_dir()
        if not parts or root is None:
            return None
        try:
            file = resolve_file(root, *parts)
            if file and file == root.resolve().joinpath(*parts):
                return file
        except (OSError, RuntimeError, ValueError):
            pass
        return None

    async def view(self, request: web.Request) -> web.Response:
        """The document itself, loaded by URL into the viewer's one sandboxed frame."""
        if not await HTML_COMMENTS.active(self.server._settings_repo()):
            return error_response("Preview disabled", 404)
        file = await asyncio.to_thread(self._resolve, request.query.get("path", ""))
        if file is None:
            return error_response("Unknown file", 404)
        try:
            html = await asyncio.to_thread(lambda: _html(file, _read(file)))
        except ValueError:
            return error_response("File too large", 413)
        except OSError:
            return error_response("Unknown file", 404)
        # Read per request: a static-only deploy does not restart the relay.
        static = self.server._static
        overlay = static.read(static.directory / "html_overlay.js")[0].decode()
        headers = {**VIEW_HEADERS, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        return web.Response(
            text=insert_overlay(html, overlay),
            content_type="text/html",
            charset="utf-8",
            headers=headers,
        )

    async def handle(self, request: web.Request) -> web.Response:
        if not await HTML_COMMENTS.active(self.server._settings_repo()):
            return error_response("Preview disabled", 404)
        repo: HtmlCommentRepository | None = self.server.api.html_comment_repo
        if repo is None:
            return error_response("HTML comments are not available", 503)
        comment_id = request.match_info.get("id")
        who = self.identity(request)
        if comment_id and request.path.endswith("/resolve"):
            resolved = await repo.resolve(comment_id, who)
            if resolved is None:
                return error_response("Unknown comment", 404)
            return web.json_response({"comment": resolved.to_json()})

        body = {}
        if request.method == "POST":
            body, error = await json_object(request)
            if error is not None:
                return error
        if comment_id:
            previous = await repo.get(comment_id)
            if previous is None:
                return error_response("Unknown comment", 404)
            path = previous.path
        else:
            path = body.get("path") if request.method == "POST" else request.query.get("path")
        if not isinstance(path, str):
            return error_response("Unknown file", 404)
        file = await asyncio.to_thread(self._resolve, path)
        if file is None:
            return error_response("Unknown file", 404)
        thread_id = int(file.parents[1].name)
        if request.method != "POST":
            try:
                result = await asyncio.to_thread(_document, file, request.query.get("since"))
            except ValueError:
                return error_response("File too large", 413)
            except OSError:
                return error_response("Unknown file", 404)
            comments = await repo.list_for_path(path)
            working = thread_id in set(self.server.api._running_thread_ids())
            return web.json_response(
                {
                    **result,
                    "thread": f"t{thread_id}",
                    "comments": [c.to_json() for c in comments],
                    "working": working,
                }
            )

        try:
            text = parse_body(body.get("body"))
            if comment_id:
                comment = await repo.reply(comment_id, "person", text, who)
                if comment is None:
                    return error_response("Unknown comment", 404)
            else:
                anchor = parse_anchor(body.get("anchor"))
                comment = await repo.create(thread_id, path, anchor, text, who)
        except HtmlCommentError as exc:
            return error_response(str(exc), 400, problems=exc.problems)
        response: dict[str, Any] = {"comment": comment.to_json()}
        message = comment_message(comment, file, "replied" if comment_id else "created")
        try:
            sent = await self.server._deliver(f"t{thread_id}", message, who, metered=True)
            failed = sent.status >= 400
        except Exception:
            logger.exception("Failed to deliver HTML comment %s", comment.id)
            failed = True
        if failed:
            response["delivery"] = "failed"
        return web.json_response(response, status=200 if comment_id else 201)
