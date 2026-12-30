"""A narrow, text-only Responses dialect. Rebuild the wire object from known fields."""

from __future__ import annotations

import json
import re
from typing import Any

from .anthropic_messages import RequestRefusedError
from .conversation import Conversation
from .rules import BUILTIN_PATTERNS, Category

_EMAIL = re.compile(BUILTIN_PATTERNS[Category.EMAIL])

KEY = "CCDB_ANONYMIZE_CODEX_API_KEY"
UPSTREAM = "https://api.openai.com/v1"
_FIELDS = set(
    [
        "model",
        "stream",
        "input",
        "tools",
        "tool_choice",
        "parallel_tool_calls",
        "reasoning",
        "store",
        "include",
        "prompt_cache_key",
        "client_metadata",
        "instructions",
        "text",
    ]
)
_COMMANDS = {"exec_command", "write_stdin", "shell", "shell_command", "apply_patch"}


def require(ok: bool) -> None:
    if not ok:
        raise RequestRefusedError("unsupported Codex request")


def transform(value: Any, fn: Any) -> Any:
    if isinstance(value, str):
        return fn(value)
    if isinstance(value, list):
        return [transform(x, fn) for x in value]
    if isinstance(value, dict):
        return {fn(k): transform(v, fn) for k, v in value.items()}
    return value


class Responses:
    withheld = dropped_thinking = 0

    def __init__(self, conversation: Conversation):
        self.conversation = conversation

    def texts(self, body: dict[str, Any]) -> list[str]:
        texts = []

        def collect(s: str) -> str:
            texts.append(s)
            return s

        self._build(body, collect)
        return texts

    def rewrite(self, body: dict[str, Any]) -> dict[str, Any]:
        # A longer detected span can include just the start of an address.
        # Give the complete address priority over that overlapping span.
        def mask(text: str) -> str:
            render = self.conversation.names.render
            parts = []
            start = 0
            for match in _EMAIL.finditer(text):
                address = render(match.group())
                require(address.endswith("@example.invalid"))
                parts.extend((render(text[start : match.start()]), address))
                start = match.end()
            return "".join(parts) + render(text[start:])

        return self._build(body, mask)

    def _build(self, body: dict[str, Any], render: Any) -> dict[str, Any]:
        require(
            body.keys() <= _FIELDS and body["stream"] is True and body.get("store", False) is False
        )
        require(
            re.fullmatch(r"gpt-[0-9]+(?:\.[0-9]+)?(?:-codex|-mini)?", body["model"]) is not None
        )
        require(isinstance(body["input"], list) and bool(body["input"]))
        items = []
        calls: dict[str, str] = {}
        for item in body["input"]:
            kind = item["type"]
            if kind == "message":
                require(item.keys() <= {"type", "id", "role", "content", "phase", "status"})
                require(item["role"] in ("system", "developer", "user", "assistant"))
                content = item["content"]
                if isinstance(content, str):
                    content = render(content)
                else:
                    require(isinstance(content, list))
                    for part in content:
                        require(
                            part.keys() <= {"type", "text", "annotations", "logprobs"}
                            and part["type"] in ("input_text", "output_text")
                            and isinstance(part["text"], str)
                        )
                    content = [{"type": p["type"], "text": render(p["text"])} for p in content]
                items.append(dict(type=kind, role=item["role"], content=content))
            elif kind in ("function_call", "custom_tool_call"):
                require(
                    item.keys() <= {"type", "id", "name", "arguments", "input", "call_id", "status"}
                )
                require(item["name"] in _COMMANDS)
                call_id = calls[item["call_id"]] = f"call_{len(calls)}"
                if kind == "function_call":
                    args = json.loads(item["arguments"])
                    require(isinstance(args, dict))
                    payload = {"arguments": json.dumps(transform(args, render), ensure_ascii=False)}
                else:
                    payload = {"input": render(item["input"])}
                items.append(dict(type=kind, name=item["name"], call_id=call_id, **payload))
            elif kind in ("function_call_output", "custom_tool_call_output"):
                require(
                    item.keys() <= {"type", "id", "output", "call_id", "status"}
                    and isinstance(item["output"], str)
                )
                items.append(
                    dict(type=kind, call_id=calls[item["call_id"]], output=render(item["output"]))
                )
            elif kind == "reasoning":
                require(
                    item.keys()
                    <= {"type", "id", "summary", "content", "encrypted_content", "status"}
                )
                # Never replay opaque reasoning from an earlier, possibly unmasked turn.
            else:
                require(False)
        tools = []
        for tool in body.get("tools", []):
            require(tool["type"] in ("function", "custom", "namespace"))
            if tool.get("name") in _COMMANDS and tool["type"] == "function":
                tools.append(
                    dict(
                        type="function",
                        name=tool["name"],
                        description=render(tool["description"]),
                        parameters=transform(tool["parameters"], render),
                    )
                )
            elif tool.get("name") == "apply_patch" and tool["type"] == "custom":
                tools.append(
                    dict(type="custom", name="apply_patch", description=render(tool["description"]))
                )
            # Never expose namespaces, other local tools or provider-side tools.
        result = dict(model=body["model"], input=items, stream=True, store=False, tools=tools)
        if "instructions" in body:
            result["instructions"] = render(body["instructions"])
        return result


class Events:
    """Hold deltas until the matching done event so split aliases restore together."""

    def __init__(self, conversation: Conversation):
        self.restore = conversation.names.restore
        self.pending: dict[tuple[Any, ...], list[str]] = {}

    def frame(self, frame: bytes) -> bytes:
        raw = b"\n".join(
            line[5:].strip() for line in frame.splitlines() if line.startswith(b"data:")
        )
        if not raw or raw == b"[DONE]":
            return frame
        event = json.loads(raw)
        kind = event["type"]
        prefix = b""
        if kind.endswith(".delta") and isinstance(event.get("delta"), str):
            key = (kind[:-6], event.get("output_index"), event.get("content_index"))
            self.pending.setdefault(key, []).append(event["delta"])
            return b""
        if kind.endswith(".done"):
            key = (kind[:-5], event.get("output_index"), event.get("content_index"))
            pieces = self.pending.pop(key, None)
            if pieces:
                delta = {k: v for k, v in event.items() if k not in ("text", "arguments", "input")}
                delta.update(type=key[0] + ".delta", delta="".join(pieces))
                prefix = self.encode(delta)
        return prefix + self.encode(event)

    def encode(self, event: dict[str, Any]) -> bytes:
        def visit(value: Any) -> None:
            if isinstance(value, list):
                for part in value:
                    visit(part)
            if isinstance(value, dict):
                if value.get("type") in ("function_call", "custom_tool_call"):
                    require(value.get("name") in _COMMANDS)
                for k, v in value.items():
                    if isinstance(v, str) and k in ("arguments", "delta", "input", "text"):
                        if v and (
                            k == "arguments"
                            or (
                                k == "delta"
                                and event["type"] == "response.function_call_arguments.delta"
                            )
                        ):
                            value[k] = json.dumps(
                                transform(json.loads(v), self.restore), ensure_ascii=False
                            )
                        else:
                            value[k] = self.restore(v)
                    else:
                        visit(v)

        visit(event)
        return b"data: " + json.dumps(event, ensure_ascii=False).encode() + b"\n\n"
