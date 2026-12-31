"""The local relay between an agent CLI and its model endpoint.

One relay serves one launch of the CLI. It listens on the loopback interface
only, answers only who knows the secret of this launch, and forwards the two endpoints inference
needs. Everything it cannot anonymize it answers itself, with an error the CLI
does not retry: there is no code path that forwards a body it did not rewrite.

It logs counts. Never headers, never text.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .anthropic_messages import (
    RequestRefusedError,
    RequestRewriter,
    StreamRestorer,
    restore_message,
)
from .codex_cli import KEY_HEADER
from .codex_responses import Events, Responses, forwarded_headers
from .conversation import Conversation
from .detector import DetectorError

if TYPE_CHECKING:
    from aiohttp import ClientSession, web

logger = logging.getLogger(__name__)

__all__ = ["AnonymizingRelay", "RelayStats"]

_MESSAGES = "/v1/messages"
_FORWARDED_PATHS = (_MESSAGES, "/v1/messages/count_tokens")
_RESPONSES = "/responses"
_MODELS = "/models"
#: Keeps the requests of one turn on the server that holds their prompt cache.
_TURN_STATE = "x-codex-turn-state"
_VERSION = re.compile(r"\d{1,4}(?:\.\d{1,4}){1,3}")
_HOP_HEADERS = frozenset(
    {
        "connection",
        "content-encoding",
        "content-length",
        "host",
        "keep-alive",
        "proxy-authorization",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
        "accept-encoding",
    }
)
_MAX_BODY_BYTES = 64 * 1024 * 1024
_CONNECT_SECONDS = 30
_READ_SECONDS = 600


@dataclass
class RelayStats:
    """What happened during one launch, as numbers."""

    requests: int = 0
    refused: int = 0
    chunks_inspected: int = 0
    names_learned: int = 0
    withheld: int = 0
    dropped_thinking: int = 0
    leftovers: int = 0


class _StoppedError(Exception):
    """The request may not be sent. The message is shown to the person."""


@dataclass
class AnonymizingRelay:
    """``async with`` one of these around the CLI process."""

    conversation: Conversation
    upstream: str
    thread: str | None = field(default=None, kw_only=True)
    prepared_at: float = field(default=0, init=False)
    preparing: bool = field(default=False, init=False)
    prepared: asyncio.Event = field(default_factory=asyncio.Event, init=False)
    #: Speak the Responses format of Codex instead of the Messages format.
    codex: bool = field(default=False, kw_only=True)
    on_request: Callable[[RelayStats], None] = lambda _stats: None
    stats: RelayStats = field(default_factory=RelayStats)
    #: Why the relay stopped a request, for the caller to show.
    failure: str | None = None
    _token: str = field(default_factory=lambda: secrets.token_urlsafe(24), repr=False)
    _turn_states: set[str] = field(default_factory=set, repr=False)
    _port: int = 0
    _runner: Any = None
    _client: ClientSession | None = None

    @property
    def base_url(self) -> str:
        """Where the CLI sends its requests. For Codex it is no secret: see ``key``."""
        address = f"http://127.0.0.1:{self._port}"
        return address if self.codex else f"{address}/{self._token}"

    @property
    def key(self) -> str:
        """What Codex has to send in ``KEY_HEADER``.

        Codex takes its endpoint from an argument, and every user of the computer
        can read arguments. Whoever reaches the relay can ask for the real names.
        """
        return self._token

    # ------------------------------------------------------------ lifetime

    async def __aenter__(self) -> AnonymizingRelay:
        from aiohttp import ClientSession, ClientTimeout, web

        app = web.Application(client_max_size=_MAX_BODY_BYTES)
        app.router.add_route("*", "/{path:.*}", self._handle)
        self._client = ClientSession(
            timeout=ClientTimeout(
                total=None, sock_connect=_CONNECT_SECONDS, sock_read=_READ_SECONDS
            ),
            trust_env=True,
            auto_decompress=False,
        )
        self._runner = web.AppRunner(
            app, access_log=None, handler_cancellation=True, shutdown_timeout=1.0
        )
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        await site.start()
        self._port = self._runner.addresses[0][1]
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        runner, self._runner = self._runner, None
        if runner is not None:
            await runner.cleanup()
        client, self._client = self._client, None
        if client is not None:
            await client.close()

    @property
    def running(self) -> bool:
        return self._runner is not None and bool(self._runner.sites)

    # ------------------------------------------------------------ requests

    async def _handle(self, request: web.Request) -> web.StreamResponse:
        from aiohttp import ClientError, web

        path = self._path_of(request)
        if path is None:
            return web.Response(status=404)
        if self.codex and request.method == "GET" and path == _MODELS:
            return await self._models(request)
        paths = (_RESPONSES,) if self.codex else _FORWARDED_PATHS
        target = next((known for known in paths if known == path), None)
        if request.method != "POST" or target is None:
            # Start-up probes and discovery. The CLI works without an answer.
            return web.Response(status=404)
        try:
            first = not self.preparing and not self.prepared.is_set()
            if first:
                self.preparing = True
            try:
                body = await self._anonymized(request)
            finally:
                if first:
                    self.preparing = False
                    self.prepared_at = asyncio.get_running_loop().time()
                    self.prepared.set()
        except _StoppedError as exc:
            return self._refuse(str(exc))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - whatever broke, the text must not leave
            # The type only: the message could quote the text.
            logger.error("Anonymization failed: %s", type(exc).__name__)
            return self._refuse(f"it could not be anonymized ({type(exc).__name__})")
        try:
            return await self._forward(request, target, body)
        except RequestRefusedError as exc:
            return self._refuse(str(exc))
        except (ClientError, TimeoutError) as exc:
            logger.warning("Model endpoint unreachable: %s", type(exc).__name__)
            return _error_response(502, "api_error", f"Model endpoint: {type(exc).__name__}")

    def _path_of(self, request: web.Request) -> str | None:
        """The requested path, or None from someone who does not know the secret."""
        prefix = "" if self.codex else f"/{self._token}"
        given = request.headers.get(KEY_HEADER, "") if self.codex else request.path[: len(prefix)]
        expected = self._token if self.codex else prefix
        # A header can hold bytes that are not text; they must not raise here.
        if not secrets.compare_digest(given.encode("utf-8", "surrogateescape"), expected.encode()):
            return None
        return request.path[len(prefix) :]

    async def _anonymized(self, request: web.Request) -> bytes:
        if request.headers.get("content-encoding", "identity") != "identity":
            raise _StoppedError("its body is compressed in a way the relay does not read")
        try:
            body = json.loads(await request.read())
        except ValueError as exc:
            raise _StoppedError("its body is not JSON") from exc
        if not isinstance(body, dict):
            raise _StoppedError("its body has an unknown shape")
        rewriter = (Responses if self.codex else RequestRewriter)(self.conversation)
        names = self.conversation.names
        known = names.version
        try:
            texts = rewriter.texts(body)
            chunks = await self.conversation.inspect(texts)
            sent = await asyncio.to_thread(rewriter.rewrite, body)
            if await asyncio.to_thread(names.contains_literal, sent):
                raise _StoppedError(
                    "a dictionary name remains in the request. Start a new conversation "
                    "or check the dictionary for overly broad entries"
                )
        except RequestRefusedError as exc:
            raise _StoppedError(str(exc)) from exc
        except DetectorError as exc:
            raise _StoppedError(str(exc)) from exc
        self.conversation.save()
        self.stats.requests += 1
        self.stats.chunks_inspected += chunks
        self.stats.names_learned += names.version - known
        self.stats.withheld = max(self.stats.withheld, rewriter.withheld)
        self.stats.dropped_thinking = max(self.stats.dropped_thinking, rewriter.dropped_thinking)
        if names.version != known:
            self.stats.leftovers = await asyncio.to_thread(self._leftovers, texts)
        self.on_request(self.stats)
        return json.dumps(sent, ensure_ascii=False).encode("utf-8", "surrogatepass")

    def _leftovers(self, texts: list[str]) -> int:
        return sum(self.conversation.leftovers(text) for text in dict.fromkeys(texts))

    def _refuse(self, reason: str) -> web.Response:
        self.stats.refused += 1
        self.failure = f"Anonymization stopped a request before sending: {reason}."
        # 400 is final for the CLI; a 5xx would be retried for minutes.
        return _error_response(400, "invalid_request_error", self.failure)

    async def _forward(self, request: web.Request, path: str, body: bytes) -> web.StreamResponse:
        from aiohttp import web

        assert self._client is not None
        if self.codex:
            headers = [
                *forwarded_headers(request.headers),
                ("Content-Type", "application/json"),
                ("Accept", "text/event-stream"),
            ]
            # Only what the endpoint itself handed out during this launch.
            if (state := request.headers.get(_TURN_STATE)) in self._turn_states:
                headers.append((_TURN_STATE, str(state)))
        else:
            headers = [(k, v) for k, v in request.headers.items() if k.lower() not in _HOP_HEADERS]
        headers.append(("Accept-Encoding", "identity"))
        # Built from what is known here only: neither the request's path nor an
        # unknown query parameter goes out, since nothing has inspected them.
        url = self.upstream.rstrip("/") + path
        if not self.codex and request.query.get("beta") == "true":
            url += "?beta=true"
        async with self._client.post(
            url, data=body, headers=headers, allow_redirects=False
        ) as answer:
            if self.thread and 200 <= answer.status < 300:
                from .sent import remember

                remember(self.thread, body)
            passed = [(k, v) for k, v in answer.headers.items() if k.lower() not in _HOP_HEADERS]
            is_stream = answer.content_type == "text/event-stream"
            if state := answer.headers.get(_TURN_STATE):
                self._turn_states.add(state)
            if self.codex and answer.status == 200 and "Content-Type" not in answer.headers:
                # The ChatGPT endpoint streams without saying so.
                is_stream = True
                passed.append(("Content-Type", "text/event-stream"))
            if self.codex and not is_stream and answer.status == 200:
                return self._refuse("the answer to the last one had an unknown form")
            if not is_stream:
                content = await answer.read()
                if answer.status == 200 and path == _MESSAGES:
                    message = restore_message(json.loads(content), self.conversation)
                    content = json.dumps(message, ensure_ascii=False).encode()
                    self.conversation.save()
                # Errors go back as they came: the CLI recovers by their wording.
                return web.Response(status=answer.status, body=content, headers=passed)
            response = web.StreamResponse(status=answer.status, headers=passed)
            await response.prepare(request)
            restorer = StreamRestorer(self.conversation)
            events = Events(self.conversation) if self.codex else None
            async for frame in _frames(answer.content.iter_any()):
                await response.write(
                    events.frame(frame) if events else _restored_frame(frame, restorer)
                )
            self.conversation.save()
            await response.write_eof()
            return response

    async def _models(self, request: web.Request) -> web.Response:
        """The model catalog of Codex. The question holds the CLI's version, no text."""
        from aiohttp import ClientError, web

        assert self._client is not None
        version = request.query.get("client_version", "")
        if not _VERSION.fullmatch(version):
            return web.Response(status=404)
        try:
            async with self._client.get(
                f"{self.upstream.rstrip('/')}{_MODELS}?client_version={version}",
                headers=[*forwarded_headers(request.headers), ("Accept-Encoding", "identity")],
                allow_redirects=False,
            ) as answer:
                passed = [
                    (k, v) for k, v in answer.headers.items() if k.lower() not in _HOP_HEADERS
                ]
                return web.Response(status=answer.status, body=await answer.read(), headers=passed)
        except (RequestRefusedError, ClientError, TimeoutError) as exc:
            logger.warning("Model catalog not available: %s", type(exc).__name__)
            return web.Response(status=404)


def _error_response(status: int, kind: str, message: str) -> web.Response:
    from aiohttp import web

    return web.json_response(
        {"type": "error", "error": {"type": kind, "message": message}},
        status=status,
        headers={"x-should-retry": "false"} if status == 400 else None,
    )


async def _frames(pieces: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    """Server-sent events, each with its closing blank line."""
    buffer = b""
    async for piece in pieces:
        buffer = (buffer + piece).replace(b"\r\n", b"\n")
        while (end := buffer.find(b"\n\n")) != -1:
            yield buffer[: end + 2]
            buffer = buffer[end + 2 :]
    if buffer.strip():
        yield buffer


def _restored_frame(frame: bytes, restorer: StreamRestorer) -> bytes:
    data = b"\n".join(line[5:].lstrip() for line in frame.split(b"\n") if line.startswith(b"data:"))
    if not data:
        return frame
    event = json.loads(data)
    passed = restorer.feed(event)
    if len(passed) == 1 and passed[0] is event:
        return frame
    return b"".join(
        f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n".encode()
        for e in passed
    )
