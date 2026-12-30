"""Thread messages as the console shows them.

A thread holds three kinds of message, and the console treats them differently:

- ``human``: what a person wrote. Replies sent from the console are posted by
  the bot and stay ``agent``: their "via Ebi AI Console" footer is plain text
  the agent could also write, so it must not decide who the author is.
- ``agent``: what the agent says to the person — answers, questions, errors.
- ``activity``: the relay's own bookkeeping — tool calls, thinking, session
  start/finish embeds, status lines, completion pings, rename notices and
  automatic continuation prompts. Hidden by default in the web client.

The classification is a set of rules over what ccdb itself posts, so it lives
next to the console rather than in the generic ``/api/threads`` serializer.
"""

from __future__ import annotations

import re
from typing import Any

from ..discord_ui.embeds import COLOR_ASK, COLOR_ERROR

KIND_HUMAN = "human"
KIND_AGENT = "agent"
KIND_ACTIVITY = "activity"

MAX_CONTENT_CHARS = 4000
MAX_EMBED_TEXT_CHARS = 1000

# Embed colours that carry something the person must read.
# The API and NotificationDispatchCog use deep sky blue for notifications.
# Include historical cards too: delivery succeeded even when the console hid them.
_AGENT_EMBED_COLORS = frozenset({COLOR_ASK, COLOR_ERROR, 0x00BFFF})
# "-# ..." is Discord subtext: ccdb uses it for every status note.
_SUBTEXT = re.compile(r"^-# ")
# "[WAIT FINISHED — automatic continuation]", "[MESSAGE FROM ANOTHER AI SESSION — …]".
_AUTOMATIC_PROMPT = re.compile(r"^\[[A-Z][A-Z0-9 _/#-]*(?:—[^\]\n]*)?\]")
# "🟡 <@123> A decision card is waiting for you: …" (the end-of-turn ping)
_PING = re.compile(r"^\S{1,2} <@!?\d+> ")
# The footer after each turn: a single code block with the API / usage lines.
_FOOTER = re.compile(r"^```\n(?:\U0001f517 API:|[^\n]*\U0001f9e0)[\s\S]*```$")
# Message types that are a message, not a system notice (rename, pin, …).
_CONVERSATION_TYPES = frozenset({"default", "reply"})
#: Names the relay starts console turns under (wait watcher, restart resume).
MACHINE_AUTHORS = frozenset({"wait", "restart", "schedule"})
#: A relay from another session (``POST /api/threads/<id>/message``).
_RELAY_AUTHOR = re.compile(r"^thread \d+$")


def is_machine_author(author: str) -> bool:
    """Whether a stored console message was written by the relay, not by a person.

    The author decides, not the text: a person may well start a message with ``[URGENT]``.
    """
    author = (author or "").strip()
    return author in MACHINE_AUTHORS or bool(_RELAY_AUTHOR.match(author))


def _message_type(message: Any) -> str:
    kind = getattr(message, "type", None)
    if kind is None:
        return "default"
    return str(getattr(kind, "name", kind))


def _embeds(message: Any) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for embed in getattr(message, "embeds", None) or []:
        title = str(getattr(embed, "title", None) or "")
        description = str(getattr(embed, "description", None) or "")
        colour = getattr(embed, "colour", None) or getattr(embed, "color", None)
        value = getattr(colour, "value", colour)
        if not title and not description:
            continue
        out.append(
            {
                "title": title[:256],
                "description": description[:MAX_EMBED_TEXT_CHARS],
                "color": value if isinstance(value, int) else None,
            }
        )
    return out


def _attachments(message: Any) -> list[dict[str, object]]:
    return [
        {
            "filename": str(getattr(a, "filename", "") or "file"),
            "url": str(getattr(a, "url", "") or ""),
            "size": getattr(a, "size", None),
            # Lets the client show images inline; None when Discord did not say.
            "content_type": getattr(a, "content_type", None),
        }
        for a in getattr(message, "attachments", None) or []
    ]


def classify(
    *,
    is_bot: bool,
    content: str,
    message_type: str = "default",
    embeds: list[dict[str, object]] | None = None,
    attachments: list[dict[str, object]] | None = None,
) -> str:
    """Return ``human``, ``agent`` or ``activity`` for one message."""
    if not is_bot:
        return KIND_HUMAN
    if message_type not in _CONVERSATION_TYPES:
        return KIND_ACTIVITY
    if attachments:
        return KIND_AGENT
    text = content.strip()
    if not text:
        if any(e.get("color") in _AGENT_EMBED_COLORS for e in embeds or []):
            return KIND_AGENT
        return KIND_ACTIVITY
    if _SUBTEXT.match(text) or _AUTOMATIC_PROMPT.match(text) or _PING.match(text):
        return KIND_ACTIVITY
    if _FOOTER.match(text):
        return KIND_ACTIVITY
    return KIND_AGENT


def serialize_message(
    message: Any, *, actions: list[dict[str, str]] | None = None
) -> dict[str, object]:
    """Reduce a discord.Message to what the console client renders.

    *actions* are the buttons the console may press on it (see
    :mod:`claude_discord.message_actions`). Discord's own components are not
    read: a bot cannot click them.
    """
    content = str(getattr(message, "content", "") or "")
    author: Any = getattr(message, "author", None)
    is_bot = bool(getattr(author, "bot", False))
    author_name = str(getattr(author, "display_name", None) or author or "unknown")
    embeds = _embeds(message)
    attachments = _attachments(message)
    kind = classify(
        is_bot=is_bot,
        content=content,
        message_type=_message_type(message),
        embeds=embeds,
        attachments=attachments,
    )
    if actions:
        # Waiting on the person: never fold it away as bookkeeping.
        kind = KIND_AGENT
    created_at: Any = getattr(message, "created_at", None)
    message_id = getattr(message, "id", None)
    return {
        # A string: Discord ids exceed 2**53, so a JSON number would reach the
        # browser rounded and button presses would name a message that does not exist.
        "id": str(message_id) if message_id is not None else None,
        "author": author_name,
        "is_bot": is_bot,
        "kind": kind,
        "content": content[:MAX_CONTENT_CHARS],
        "truncated": len(content) > MAX_CONTENT_CHARS,
        "embeds": embeds,
        "attachments": attachments,
        "actions": actions or [],
        "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else None,
        "jump_url": getattr(message, "jump_url", None),
    }


def with_kind(message: dict[str, Any]) -> dict[str, object]:
    """Add ``kind`` (and empty embeds/attachments) to a stored console message.

    Console conversations keep plain text only, so the text rules decide. A prompt the
    relay itself started a turn with is stored without the bot flag, because the agent has
    to receive it as a prompt; to the reader it is bookkeeping, not the person speaking.
    """
    kind = (
        KIND_ACTIVITY
        if not message.get("is_bot") and is_machine_author(str(message.get("author") or ""))
        else classify(is_bot=bool(message.get("is_bot")), content=str(message.get("content") or ""))
    )
    return {
        **message,
        "kind": kind,
        "embeds": [],
        "attachments": [],
        "actions": [],
    }
