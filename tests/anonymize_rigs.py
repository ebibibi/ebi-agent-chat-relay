"""A detector that knows its names, and a model endpoint that follows a script."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from aiohttp import web

from claude_code_core.privacy.conversation import Conversation, Digester, InspectionMemory
from claude_code_core.privacy.detector import DetectorError, Finding
from claude_code_core.privacy.names import NameTable
from claude_code_core.privacy.rules import AnonymizationRules


class ListDetector:
    """Reports the given names. Everything is fictional."""

    fingerprint = "list/1"

    def __init__(self, names: dict[str, str]) -> None:
        self.names = names
        self.read: list[str] = []
        self.read_as: dict[str, str] = {}
        self.broken = False

    async def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        await asyncio.sleep(0)
        if self.broken:
            raise DetectorError("the detector stopped")
        self.read += texts
        return [[Finding(n, c) for n, c in self.names.items() if n in t] for t in texts]

    async def readings(self, names: Sequence[str]) -> list[str]:
        return [self.read_as.get(name, "") for name in names]

    async def close(self) -> None:
        pass


def make_conversation(
    detector: ListDetector, folder: Path | None = None, rules: dict[str, Any] | None = None
) -> Conversation:
    return Conversation(
        names=NameTable(
            AnonymizationRules.from_dict(rules or {}), folder / "names.json" if folder else None
        ),
        detector=detector,
        digest=Digester(b"k" * 32),
        clean=InspectionMemory(folder / "clean.txt" if folder else None),
        inspected=InspectionMemory(folder / "inspected.txt" if folder else None),
        path=folder / "conversation.json" if folder else None,
    )


def sse(blocks: list[dict[str, Any]], *, piece: int = 7, number: int = 1) -> bytes:
    """A Messages stream. Text and tool input arrive ``piece`` characters at a time."""
    events: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {
                "id": f"msg_{number}",
                "type": "message",
                "role": "assistant",
                "model": "claude-sonnet-5-6",
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        }
    ]
    for index, block in enumerate(blocks):
        kind = block["type"]
        if kind == "tool_use":
            start = {**block, "input": {}}
            source = json.dumps(block["input"], ensure_ascii=False)
            deltas = [
                {"type": "input_json_delta", "partial_json": source[i : i + piece]}
                for i in range(0, len(source), piece)
            ]
        elif kind == "thinking":
            start = {"type": "thinking", "thinking": "", "signature": ""}
            deltas = [
                {"type": "thinking_delta", "thinking": block["thinking"]},
                {"type": "signature_delta", "signature": block["signature"]},
            ]
        else:
            start = {"type": "text", "text": ""}
            deltas = [
                {"type": "text_delta", "text": block["text"][i : i + piece]}
                for i in range(0, len(block["text"]), piece)
            ]
        events.append({"type": "content_block_start", "index": index, "content_block": start})
        events += [{"type": "content_block_delta", "index": index, "delta": d} for d in deltas]
        events.append({"type": "content_block_stop", "index": index})
    stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    events.append(
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 5},
        }
    )
    events.append({"type": "message_stop"})
    return b"".join(
        f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n".encode()
        for e in events
    )


Script = Callable[[dict[str, Any]], list[dict[str, Any]]]


class ScriptedModel:
    """A model endpoint on the loopback interface that records what reaches it."""

    def __init__(self, script: Script) -> None:
        self.script = script
        self.bodies: list[str] = []
        self.headers: list[dict[str, str]] = []
        self.paths: list[str] = []
        self.url = ""

    async def __aenter__(self) -> ScriptedModel:
        app = web.Application(client_max_size=2**28)
        app.router.add_route("*", "/{path:.*}", self._answer)
        self._runner = web.AppRunner(app, access_log=None, shutdown_timeout=0.1)
        await self._runner.setup()
        await web.TCPSite(self._runner, "127.0.0.1", 0).start()
        self.url = f"http://127.0.0.1:{self._runner.addresses[0][1]}"
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._runner.cleanup()

    async def _answer(self, request: web.Request) -> web.Response:
        text = await request.text()
        self.bodies.append(text)
        self.headers.append(dict(request.headers))
        self.paths.append(request.path_qs)
        body = json.loads(text)
        blocks = self.script(body)
        if not body.get("stream"):
            message = {"type": "message", "role": "assistant", "content": blocks}
            return web.json_response(message)
        return web.Response(
            body=sse(blocks, number=len(self.bodies)), content_type="text/event-stream"
        )

    @property
    def sent(self) -> str:
        """Everything that left, escapes decoded, so a name cannot hide in one."""
        return "\n".join(json.dumps(json.loads(b), ensure_ascii=False) for b in self.bodies)
