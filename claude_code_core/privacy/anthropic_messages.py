"""The Anthropic Messages format, as far as anonymization needs to know it.

Requests are walked by position, not by field name alone: ``name`` is a protocol
word next to a tool call and a person's name inside the tool's input. Anything
not known to be protocol is treated as text, so a field added by a later CLI is
anonymized rather than passed through.
"""

from __future__ import annotations

import contextlib
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from .conversation import Conversation, canonical
from .terms import ALIAS_PATTERN

__all__ = [
    "WITHHELD",
    "RequestRefusedError",
    "RequestRewriter",
    "StreamRestorer",
    "restore_message",
    "split_tail",
    "tool_strings",
]

TextFunction = Callable[[str], str]

WITHHELD = "[{kind} withheld: anonymization is on and cannot inspect it]"

#: Top-level fields that carry no text of the conversation.
_PROTOCOL_FIELDS = frozenset(
    {
        "model",
        "max_tokens",
        "stream",
        "temperature",
        "top_p",
        "top_k",
        "thinking",
        "metadata",
        "tool_choice",
        "context_management",
        "service_tier",
        "speed",
        "safeguards",
        "betas",
        "cache_control",
        "inference_geo",
    }
)
_PROTOCOL_KEYS = frozenset(
    {
        "type",
        "id",
        "tool_use_id",
        "signature",
        "cache_control",
        "caller",
        "role",
        "name",
        "tool_name",
        "media_type",
        "output_config",
        "is_error",
    }
)
_SIGNED = frozenset({"thinking", "redacted_thinking"})
_OPAQUE_SOURCES = frozenset({"base64", "url", "file"})
#: Tools the CLI runs itself. Any other typed tool runs at the provider.
_LOCAL_TOOL_PREFIXES = ("custom", "bash_", "text_editor_", "memory_", "computer_", "tool_search_")
#: The parts of a tool definition a person may have written. The rest is schema.
_TOOL_TEXT_KEYS = frozenset({"description", "title", "examples", "default", "enum", "const"})
#: Must reach the provider unchanged, as the first system block. Nothing but the
#: CLI's own version fields fits this form.
_ATTRIBUTION = re.compile(
    r"x-anthropic-billing-header:(?: (?:cc_version|cc_entrypoint|cch|cc_workload)"
    r"=[A-Za-z0-9._-]{1,40};){1,6}"
)


class RequestRefusedError(Exception):
    """The request holds something that must not leave, or that cannot be checked."""


def _is_attribution(system: list[Any]) -> bool:
    text = system[0].get("text") if system and isinstance(system[0], dict) else None
    return isinstance(text, str) and bool(_ATTRIBUTION.fullmatch(text))


@dataclass
class RequestRewriter:
    """Turns one request body into the one that is sent."""

    conversation: Conversation
    withheld: int = 0
    dropped_thinking: int = 0

    def texts(self, body: dict[str, Any]) -> list[str]:
        """Every text to inspect before :meth:`rewrite` may run."""
        found: list[str] = []

        def collect(text: str) -> str:
            found.append(text)
            return text

        self._walk_body(body, collect)
        return found

    def rewrite(self, body: dict[str, Any]) -> dict[str, Any]:
        self.withheld = self.dropped_thinking = 0
        return self._walk_body(body, self.conversation.render)

    # ---------------------------------------------------------------- walk

    def _walk_body(self, body: dict[str, Any], fn: TextFunction) -> dict[str, Any]:
        if body.get("mcp_servers"):
            raise RequestRefusedError("it asks the provider to call MCP servers directly")
        result: dict[str, Any] = {}
        for key, value in body.items():
            if key in _PROTOCOL_FIELDS:
                result[key] = value
            elif key == "messages":
                result[key] = [self._message(m, fn) for m in value]
            elif key == "tools":
                result[key] = [self._tool(t, fn) for t in value]
            elif key == "system" and isinstance(value, list) and _is_attribution(value):
                result[key] = [value[0], *self._content(value[1:], fn)]
            elif key == "output_config" and isinstance(value, dict):
                result[key] = self._schema(value, fn)
            else:
                result[key] = self._content(value, fn)
        return result

    def _message(self, message: dict[str, Any], fn: TextFunction) -> dict[str, Any]:
        generated = message.get("role") == "assistant"
        content = message.get("content")
        rewritten = self._content(content, fn, generated=generated)
        if isinstance(content, list) and content and not rewritten:
            rewritten = [{"type": "text", "text": "(earlier thinking omitted)"}]
        return {**self._other(message, fn, skip="content"), "content": rewritten}

    def _other(self, block: dict[str, Any], fn: TextFunction, skip: str) -> dict[str, Any]:
        return {
            k: v if k in _PROTOCOL_KEYS else self._any(v, fn) for k, v in block.items() if k != skip
        }

    def _content(self, value: Any, fn: TextFunction, *, generated: bool = False) -> Any:
        if isinstance(value, str):
            return self._text(value, fn, generated=generated)
        if isinstance(value, list):
            blocks = [self._block(b, fn, generated=generated) for b in value]
            return [b for b in blocks if b is not None]
        if isinstance(value, dict):
            return self._block(value, fn, generated=generated)
        return value

    def _text(self, text: str, fn: TextFunction, *, generated: bool = False) -> str:
        raw = self.conversation.generated(text) if generated else None
        return raw if isinstance(raw, str) else fn(text)

    def _block(self, block: Any, fn: TextFunction, *, generated: bool) -> Any:
        if isinstance(block, str):
            return self._text(block, fn, generated=generated)
        if not isinstance(block, dict):
            return block
        kind = block.get("type")
        if kind in _SIGNED:
            signature = block.get("signature") or block.get("data") or ""
            if self.conversation.has_signature(signature):
                return block
            # Produced before anonymization was on: it may hold real names, and
            # signed content can only be sent as it is or not at all.
            self.dropped_thinking += 1
            return None
        if kind == "base64":
            raise RequestRefusedError("it holds binary data in an unknown place")
        source = block.get("source")
        if isinstance(source, dict) and source.get("type") in _OPAQUE_SOURCES:
            self.withheld += 1
            rest = {k: v for k, v in block.items() if k == "cache_control"}
            return {"type": "text", "text": WITHHELD.format(kind=kind or "file"), **rest}
        result: dict[str, Any] = {}
        for key, value in block.items():
            if key == "input":
                raw = self.conversation.generated(canonical(value)) if generated else None
                result[key] = raw if raw is not None else self._any(value, fn)
            elif key in _PROTOCOL_KEYS:
                result[key] = value
            elif key in ("content", "text"):
                result[key] = self._content(value, fn, generated=generated)
            else:
                result[key] = self._any(value, fn)
        return result

    def _any(self, value: Any, fn: TextFunction) -> Any:
        """Free-form data: every string is text, the keys of an object included."""
        if isinstance(value, str):
            return fn(value)
        if isinstance(value, list):
            return [self._any(v, fn) for v in value]
        if isinstance(value, dict):
            if value.get("type") == "base64":
                raise RequestRefusedError("it holds binary data in an unknown place")
            return {fn(k): self._any(v, fn) for k, v in value.items()}
        return value

    def _tool(self, tool: dict[str, Any], fn: TextFunction) -> dict[str, Any]:
        kind = tool.get("type")
        if kind is not None and not str(kind).startswith(_LOCAL_TOOL_PREFIXES):
            raise RequestRefusedError(f"it offers {kind}, a tool that runs outside this computer")
        return self._schema(tool, fn)

    def _schema(self, value: Any, fn: TextFunction, *, text: bool = False) -> Any:
        if isinstance(value, str):
            return fn(value) if text else value
        if isinstance(value, list):
            return [self._schema(v, fn, text=text) for v in value]
        if isinstance(value, dict):
            return {k: self._schema(v, fn, text=k in _TOOL_TEXT_KEYS) for k, v in value.items()}
        return value


# ------------------------------------------------------------------- responses


def _restore_any(value: Any, restore: TextFunction) -> Any:
    if isinstance(value, str):
        return restore(value)
    if isinstance(value, list):
        return [_restore_any(v, restore) for v in value]
    if isinstance(value, dict):
        return {restore(k): _restore_any(v, restore) for k, v in value.items()}
    return value


def _finish_input(conversation: Conversation, raw: Any) -> Any:
    """Restore a complete tool input and remember how the model wrote it."""
    restored = _restore_any(raw, conversation.names.restore)
    for before, after in zip(tool_strings(raw), tool_strings(restored), strict=True):
        conversation.remember_generated(after, before)
    if _restore_any(restored, conversation.render) != raw:
        conversation.remember_generated_value(canonical(restored), raw)
    return restored


def tool_strings(value: Any) -> Iterator[str]:
    """Every string of a tool input, keys included, in a fixed order."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from tool_strings(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from tool_strings(item)


def restore_message(message: dict[str, Any], conversation: Conversation) -> dict[str, Any]:
    """Restore a complete, non-streamed response."""
    return {**message, "content": [_restore_block(b, conversation) for b in message["content"]]}


def _restore_block(block: dict[str, Any], conversation: Conversation) -> dict[str, Any]:
    kind = block.get("type")
    if kind in _SIGNED:
        conversation.remember_signature(block.get("signature") or block.get("data") or "")
        return block
    if kind == "text":
        restored = conversation.names.restore(block["text"])
        conversation.remember_generated(restored, block["text"])
        return {**block, "text": restored}
    if "input" in block:
        return {**block, "input": _finish_input(conversation, block["input"])}
    return {
        k: v if k in _PROTOCOL_KEYS else _restore_any(v, conversation.names.restore)
        for k, v in block.items()
    }


def _partial(*tokens: str) -> str:
    """A pattern for any beginning of the sequence ``tokens``, the whole included."""
    pattern = ""
    for token in reversed(tokens):
        pattern = f"(?:{token}{pattern})?"
    return pattern


def _tail_pattern() -> str:
    digits = (r"\d", r"\d", r"\d+")
    dot = r"\."
    shapes = [
        _partial(*"person-", *digits, *"@example", dot, *"invalid"),
        _partial(*"person-", *digits, *"-alt", r"\d+", *"@example", dot, *"invalid"),
        _partial(*"example-", *digits, dot, *"invalid"),
        *(_partial(*f"{word}-", *digits) for word in ("org", "host", "project", "term", "ipv4")),
        *(
            _partial(*(dot if c == "." else c for c in block), r"\d", r"\d?", r"\d?")
            for block in ("203.0.113.", "198.51.100.", "192.0.2.")
        ),
    ]
    return "(?:" + "|".join(shapes) + ")$"


_TAIL = re.compile(_tail_pattern(), re.IGNORECASE)
_LONGEST_TAIL = 48


def split_tail(text: str) -> tuple[str, str]:
    """``text`` up to, and from, an alias that may continue in the next piece."""
    start = max(0, len(text) - _LONGEST_TAIL)
    match = _TAIL.search(text, start)
    cut = match.start() if match else len(text)
    # Never cut inside an alias that began before the window.
    for alias in ALIAS_PATTERN.finditer(text, max(0, cut - _LONGEST_TAIL)):
        if alias.start() < cut < alias.end():
            cut = alias.start()
    return text[:cut], text[cut:]


@dataclass
class _OpenBlock:
    kind: str
    raw: str = ""
    held: str = ""


#: Delta type -> the field that carries text, and whether it is JSON source.
_TEXT_DELTAS = {"text_delta": ("text", False), "input_json_delta": ("partial_json", True)}


@dataclass
class StreamRestorer:
    """Restores a streamed response, holding back only what may be half an alias."""

    conversation: Conversation
    _open: dict[int, _OpenBlock] = field(default_factory=dict)

    def feed(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        """The events to pass on in place of ``event``."""
        kind = event.get("type")
        if kind == "content_block_start":
            block = event["content_block"]
            self._open[event["index"]] = _OpenBlock(block.get("type", ""))
            if block.get("type") == "redacted_thinking":
                self.conversation.remember_signature(block.get("data") or "")
        elif kind == "content_block_delta":
            return self._delta(event)
        elif kind == "content_block_stop":
            return [*self._close(event["index"]), event]
        return [event]

    def _delta(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        delta = event["delta"]
        kind = delta.get("type")
        if kind == "signature_delta":
            self.conversation.remember_signature(delta.get("signature") or "")
            return [event]
        if kind not in _TEXT_DELTAS:
            if kind == "thinking_delta":
                return [event]  # signed together with its signature; shown restored elsewhere
            restored = {
                k: v if k == "type" else _restore_any(v, self.conversation.names.restore)
                for k, v in delta.items()
            }
            return [{**event, "delta": restored}]
        name, _ = _TEXT_DELTAS[kind]
        block = self._open.setdefault(event["index"], _OpenBlock(""))
        block.raw += delta[name]
        ready, block.held = split_tail(block.held + delta[name])
        return [self._text_event(event["index"], kind, ready)] if ready else []

    def _text_event(self, index: int, kind: str, text: str) -> dict[str, Any]:
        name, is_json = _TEXT_DELTAS[kind]
        names = self.conversation.names
        restored = names.restore_in_json(text) if is_json else names.restore(text)
        delta = {"type": kind, name: restored}
        return {"type": "content_block_delta", "index": index, "delta": delta}

    def _close(self, index: int) -> list[dict[str, Any]]:
        block = self._open.pop(index, None)
        if block is None or not block.raw:
            return []
        if block.kind == "text":
            restored = self.conversation.names.restore(block.raw)
            self.conversation.remember_generated(restored, block.raw)
            kind = "text_delta"
        else:
            kind = "input_json_delta"
            # Cut short by the provider: nothing to remember, and the CLI reports it.
            with contextlib.suppress(json.JSONDecodeError):
                _finish_input(self.conversation, json.loads(block.raw))
        return [self._text_event(index, kind, block.held)] if block.held else []
