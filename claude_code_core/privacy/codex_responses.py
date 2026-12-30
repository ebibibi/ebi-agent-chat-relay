"""The Responses format as Codex speaks it, as far as anonymization needs to know it.

The request that leaves is built from the fields known here. Text is anonymized,
protocol words must look like protocol words, and anything else is refused, so a
field added by a later CLI stops the turn instead of passing through unread.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .alias_note import ALIAS_NOTE
from .anthropic_messages import WITHHELD, RequestRefusedError, split_tail, tool_strings
from .conversation import Conversation
from .rules import BUILTIN_PATTERNS, Category

__all__ = ["Events", "Responses", "forwarded_headers"]

TextFunction = Callable[[str], str]

_EMAIL = re.compile(BUILTIN_PATTERNS[Category.EMAIL])
_MODEL = re.compile(r"(?:gpt|codex|o\d)[a-z0-9.\-]{0,60}")
_WORD = re.compile(r"[a-z][a-z0-9_.]{0,40}")
_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
#: Made by the CLI or the provider: a short prefix and a random part.
_ID = re.compile(r"[a-z]{1,8}_[A-Za-z0-9_\-]{1,200}")


_WORD_FIELDS = frozenset({"tool_choice", "service_tier"})
#: Say who and where, or tune the transport. The request works without them.
_OMITTED_FIELDS = frozenset(
    {
        "client_metadata",
        "stream_options",
        "prompt_cache_options",
        "access_programs",
        "request_country",
    }
)
#: Tools that run on this computer. No other tool is offered to the model.
LOCAL_TOOLS = frozenset(
    {
        "exec",
        "wait",
        "exec_command",
        "write_stdin",
        "shell",
        "shell_command",
        "apply_patch",
        "sleep",
    }
)
_NAMESPACES = frozenset({"functions", "clock"})
#: The parts of a tool definition a person may have written. The rest is schema.
_TOOL_TEXT_KEYS = frozenset({"description", "title", "examples", "default", "enum", "const"})
_CALLS = frozenset({"function_call", "custom_tool_call"})
_OUTPUTS = frozenset({"function_call_output", "custom_tool_call_output"})
_TEXT_PARTS = frozenset({"input_text", "output_text"})
_OPAQUE_PARTS = frozenset({"input_image", "input_file", "input_audio"})
_ITEM_FIELDS = {
    "message": {"role", "content", "phase"},
    "additional_tools": {"role", "tools"},
    "reasoning": {"summary", "content"},
    "function_call": {"name", "namespace", "arguments", "call_id"},
    "custom_tool_call": {"name", "namespace", "input", "call_id"},
    "function_call_output": {"name", "namespace", "output", "call_id"},
    "custom_tool_call_output": {"name", "namespace", "output", "call_id"},
}
_COMMON_FIELDS = {
    "type",
    "id",
    "status",
    "encrypted_content",
    "internal_chat_message_metadata_passthrough",
}


def _require(ok: bool, what: str) -> None:
    if not ok:
        raise RequestRefusedError(f"it holds {what}, which the relay does not know")


def _around_the_note(fn: TextFunction) -> TextFunction:
    """The note explains the aliases by example, and a detector reads those as names."""

    def apply(text: str) -> str:
        return ALIAS_NOTE.join(fn(part) if part else part for part in text.split(ALIAS_NOTE))

    return apply


def _word(value: Any, what: str) -> str:
    _require(isinstance(value, str) and _WORD.fullmatch(value) is not None, what)
    return value


def _words(value: Any, allowed: set[str], what: str) -> dict[str, str]:
    """An object of protocol words. Unset entries are left out."""
    _require(isinstance(value, dict) and value.keys() <= allowed, what)
    return {k: _word(v, what) for k, v in value.items() if v is not None}


def _kind(value: Any) -> str:
    """A type to name in a message. Only a protocol word may be quoted."""
    return value if isinstance(value, str) and _WORD.fullmatch(value) else "something"


@dataclass
class Responses:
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

        self._body(body, collect)
        return found

    def rewrite(self, body: dict[str, Any]) -> dict[str, Any]:
        self.withheld = self.dropped_thinking = 0
        return self._body(body, self._render)

    def _render(self, text: str) -> str:
        """Render a complete address on its own.

        A reported name can reach into the start of an address. Replacing that
        overlap first would leave the rest of the address, its domain, behind.
        """
        parts: list[str] = []
        start = 0
        for match in _EMAIL.finditer(text):
            parts += (text[start : match.start()], match.group())
            start = match.end()
        parts.append(text[start:])
        return "".join(self.conversation.render(part) if part else "" for part in parts)

    # ---------------------------------------------------------------- walk

    def _body(self, body: dict[str, Any], fn: TextFunction) -> dict[str, Any]:
        _require(body.get("stream") is True, "a request without streaming")
        _require(not body.get("store"), "a request to store the conversation")
        items = body.get("input")
        _require(isinstance(items, list) and bool(items), "no list of messages")
        assert isinstance(items, list)
        fn = _around_the_note(fn)
        result: dict[str, Any] = {"store": False}
        for key, value in body.items():
            if key in _OMITTED_FIELDS or key == "store" or value is None:
                continue
            result[key] = self._field(key, value, fn)
        return result

    def _field(self, key: str, value: Any, fn: TextFunction) -> Any:
        if key == "input":
            return [new for item in value if (new := self._item(item, fn)) is not None]
        if key == "instructions":
            _require(isinstance(value, str), "instructions of an unknown form")
            return fn(value) if value else value
        if key == "tools":
            return self._tools(value, fn)
        if key == "model":
            _require(isinstance(value, str) and _MODEL.fullmatch(value) is not None, "a model name")
            return value
        if key in ("stream", "parallel_tool_calls"):
            _require(isinstance(value, bool), key)
            return value
        if key in _WORD_FIELDS:
            return _word(value, key)
        if key == "reasoning":
            return _words(value, {"effort", "summary", "context"}, "reasoning options")
        if key == "text":
            return _words(value, {"verbosity"}, "output options")
        if key == "include":
            _require(value in ([], ["reasoning.encrypted_content"]), "a request for extra output")
            return value
        if key == "prompt_cache_key":
            _require(isinstance(value, str) and _UUID.fullmatch(value) is not None, key)
            return value
        raise RequestRefusedError("it holds a field the relay does not know")

    def _item(self, item: Any, fn: TextFunction) -> dict[str, Any] | None:
        kind = item.get("type") if isinstance(item, dict) else None
        allowed = _ITEM_FIELDS.get(kind) if isinstance(kind, str) else None
        if allowed is None:
            raise RequestRefusedError(
                f"its history holds {_kind(kind)}, which cannot be checked. "
                "Start a new conversation"
            )
        _require(item.keys() <= allowed | _COMMON_FIELDS, f"an unknown field in {kind}")
        if kind == "reasoning":
            return self._reasoning(item, fn)
        result = self._common(item)
        if kind == "additional_tools":
            return {**result, "role": self._role(item), "tools": self._tools(item["tools"], fn)}
        if kind == "message":
            role = result["role"] = self._role(item)
            result["content"] = self._parts(item["content"], fn, generated=role == "assistant")
            if item.get("phase") is not None:
                result["phase"] = _word(item["phase"], "a message phase")
            return result
        _require(_ID.fullmatch(item["call_id"]) is not None, "a call id")
        result["call_id"] = item["call_id"]
        for key in ("name", "namespace"):
            if item.get(key) is not None:
                known = item[key] in LOCAL_TOOLS or item[key] in _NAMESPACES
                result[key] = item[key] if known else fn(item[key])
        if kind == "function_call":
            result["arguments"] = self._arguments(item["arguments"], fn)
        elif kind == "custom_tool_call":
            result["input"] = self._text(item["input"], fn, generated=True)
        else:
            result["output"] = self._parts(item["output"], fn)
        return result

    def _common(self, item: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {"type": item["type"]}
        if item.get("id") is not None:
            _require(_ID.fullmatch(item["id"]) is not None, "an item id")
            result["id"] = item["id"]
        if item.get("status") is not None:
            result["status"] = _word(item["status"], "an item status")
        opaque = item.get("encrypted_content")
        # Encrypted before anonymization was on: it may hold real names.
        if opaque and self.conversation.has_signature(opaque):
            result["encrypted_content"] = opaque
        return result

    def _reasoning(self, item: dict[str, Any], fn: TextFunction) -> dict[str, Any] | None:
        result = self._common(item)
        if "encrypted_content" not in result:
            self.dropped_thinking += 1
            return None
        # The readable copy in ``content`` is for the person; the encrypted one counts.
        summary = []
        for part in item.get("summary") or []:
            _require(part.keys() == {"type", "text"}, "a reasoning summary")
            text = self._text(part["text"], fn, generated=True)
            summary.append({"type": _word(part["type"], "a reasoning summary"), "text": text})
        return {**result, "summary": summary}

    @staticmethod
    def _role(item: dict[str, Any]) -> str:
        role = item.get("role")
        _require(role in ("system", "developer", "user", "assistant"), "a message role")
        return str(role)

    def _text(self, text: Any, fn: TextFunction, *, generated: bool = False) -> str:
        _require(isinstance(text, str), "text of an unknown form")
        raw = self.conversation.generated(text) if generated else None
        if isinstance(raw, str):
            return raw
        return fn(text) if text else text

    def _parts(self, content: Any, fn: TextFunction, *, generated: bool = False) -> Any:
        if isinstance(content, str):
            return self._text(content, fn, generated=generated)
        _require(isinstance(content, list), "content of an unknown form")
        return [self._part(part, fn, generated=generated) for part in content]

    def _part(self, part: Any, fn: TextFunction, *, generated: bool) -> dict[str, Any]:
        kind = part.get("type") if isinstance(part, dict) else None
        if kind in _OPAQUE_PARTS:
            self.withheld += 1
            return {"type": "input_text", "text": WITHHELD.format(kind=str(kind)[6:])}
        _require(
            kind in _TEXT_PARTS and part.keys() <= {"type", "text", "annotations", "logprobs"},
            f"{_kind(kind)} in a message",
        )
        return {"type": kind, "text": self._text(part["text"], fn, generated=generated)}

    def _arguments(self, source: Any, fn: TextFunction) -> str:
        """The arguments of a function call: JSON, inside a string."""
        _require(isinstance(source, str), "arguments of an unknown form")
        raw = self.conversation.generated(source)
        if isinstance(raw, str):
            return raw
        try:
            value = json.loads(source)
        except ValueError:
            return fn(source)  # cut short; text like any other
        return _dumps(_map_strings(value, fn))

    # --------------------------------------------------------------- tools

    def _tools(self, tools: Any, fn: TextFunction) -> list[dict[str, Any]]:
        _require(isinstance(tools, list), "a tool list of an unknown form")
        return [new for tool in tools if (new := self._tool(tool, fn)) is not None]

    def _tool(self, tool: Any, fn: TextFunction) -> dict[str, Any] | None:
        """The definition to offer, or None for a tool that is not offered."""
        _require(isinstance(tool, dict), "a tool of an unknown form")
        kind = tool.get("type")
        if kind == "namespace":
            inner = self._tools(tool.get("tools"), fn) if tool.get("name") in _NAMESPACES else []
            if not inner:
                return None
            _require(
                tool.keys() <= {"type", "name", "description", "tools"}, "an unknown tool field"
            )
            description = fn(tool["description"]) if tool.get("description") else ""
            return {**tool, "description": description, "tools": inner}
        if kind not in ("function", "custom"):
            raise RequestRefusedError(
                f"it offers {_kind(kind)}, a tool that runs outside this computer"
            )
        if tool.get("name") not in LOCAL_TOOLS:
            return None
        _require(
            tool.keys()
            <= {"type", "name", "description", "parameters", "strict", "format", "output_schema"},
            "an unknown tool field",
        )
        return _schema(tool, fn)


def _schema(value: Any, fn: TextFunction, *, text: bool = False) -> Any:
    if isinstance(value, str):
        return fn(value) if text and value else value
    if isinstance(value, list):
        return [_schema(v, fn, text=text) for v in value]
    if isinstance(value, dict):
        return {k: _schema(v, fn, text=k in _TOOL_TEXT_KEYS) for k, v in value.items()}
    return value


def _map_strings(value: Any, fn: TextFunction) -> Any:
    if isinstance(value, str):
        return fn(value) if value else value
    if isinstance(value, list):
        return [_map_strings(v, fn) for v in value]
    if isinstance(value, dict):
        return {fn(k): _map_strings(v, fn) for k, v in value.items()}
    return value


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# --------------------------------------------------------------------- headers

_HEADERS: Mapping[str, re.Pattern[str]] = {
    "Authorization": re.compile(r"Bearer [\x21-\x7e]+"),
    "ChatGPT-Account-ID": re.compile(r"[A-Za-z0-9_\-]{1,80}"),
    "X-OpenAI-Fedramp": re.compile(r"true"),
    "X-OpenAI-Internal-Codex-Responses-Lite": re.compile(r"true"),
    "originator": re.compile(r"codex_[a-z_]{1,40}"),
    "User-Agent": re.compile(r"codex_[\x20-\x7e]{1,300}"),
    # Random identifiers. The endpoint finds the prompt cache of a conversation by them.
    "session-id": _UUID,
    "thread-id": _UUID,
}


def forwarded_headers(headers: Mapping[str, str]) -> list[tuple[str, str]]:
    """The sign-in, the protocol switches and random identifiers. Metadata stays here."""
    passed = [
        (name, value)
        for name, form in _HEADERS.items()
        if (value := headers.get(name)) is not None and form.fullmatch(value)
    ]
    if not {"Authorization", "ChatGPT-Account-ID"} <= {name for name, _ in passed}:
        raise RequestRefusedError("Codex is not signed in with ChatGPT")
    return passed


# ------------------------------------------------------------------- responses

#: Not text: identifiers and protocol words stay as the provider wrote them.
_PROTOCOL_KEYS = frozenset({"type", "id", "item_id", "call_id", "status", "role", "phase", "model"})


@dataclass
class _OpenText:
    raw: str = ""
    held: str = ""


@dataclass
class Events:
    """Restores a streamed response, holding back only what may be half an alias."""

    conversation: Conversation
    _open: dict[tuple[Any, ...], _OpenText] = field(default_factory=dict)

    def frame(self, frame: bytes) -> bytes:
        data = b"\n".join(
            line[5:].strip() for line in frame.splitlines() if line.startswith(b"data:")
        )
        if not data or data == b"[DONE]":
            return frame
        event = json.loads(data)
        return b"".join(
            f"event: {e['type']}\ndata: {_dumps(e)}\n\n".encode("utf-8", "surrogatepass")
            for e in self.feed(event)
        )

    def feed(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        """The events to pass on in place of ``event``."""
        kind = str(event.get("type"))
        base, _, step = kind.rpartition(".")
        key = (
            base,
            *(event.get(k) for k in ("output_index", "item_id", "content_index", "summary_index")),
        )
        if step == "delta" and isinstance(event.get("delta"), str):
            block = self._open.setdefault(key, _OpenText())
            ready, block.held = split_tail(block.held + event["delta"])
            return [{**event, "delta": self._piece(base, ready)}] if ready else []
        before = []
        if step == "done" and (block := self._open.pop(key, None)) and block.held:
            rest = {k: v for k, v in event.items() if k not in ("text", "arguments", "input")}
            rest |= {"type": f"{base}.delta", "delta": self._piece(base, block.held)}
            before.append(rest)
        return [*before, self._any(event)]

    def _piece(self, base: str, text: str) -> str:
        names = self.conversation.names
        in_json = base == "response.function_call_arguments"
        return names.restore_in_json(text) if in_json else names.restore(text)

    def _any(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.conversation.names.restore(value)
        if isinstance(value, list):
            return [self._any(v) for v in value]
        if isinstance(value, dict):
            return {k: self._entry(value, k, v) for k, v in value.items()}
        return value

    def _entry(self, owner: dict[str, Any], key: str, value: Any) -> Any:
        if key in _PROTOCOL_KEYS or value is None:
            return value
        if key == "encrypted_content":
            if isinstance(value, str):
                self.conversation.remember_signature(value)
            return value
        if isinstance(value, str) and key == "arguments":
            return self._arguments(value)
        if isinstance(value, str) and key in ("text", "input"):
            names = self.conversation.names
            # ``exec`` takes a program: a name belongs inside one of its string literals.
            program = key == "input" and owner.get("name") == "exec"
            restored = names.restore_in_json(value) if program else names.restore(value)
            self.conversation.remember_generated(restored, value)
            return restored
        return self._any(value)

    def _arguments(self, raw: str) -> str:
        """Restore complete arguments and remember how the model wrote them."""
        restored = self.conversation.names.restore_in_json(raw)
        try:
            before, after = json.loads(raw), json.loads(restored)
        except ValueError:
            self.conversation.remember_generated(restored, raw)
            return restored
        for old, new in zip(tool_strings(before), tool_strings(after), strict=True):
            self.conversation.remember_generated(new, old)
        if _dumps(_map_strings(after, self.conversation.render)) != raw:
            self.conversation.remember_generated_value(restored, raw)
        return restored
