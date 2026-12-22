"""The files a thread delivered, for decision cards and the family deliverables panel.

A console conversation keeps a delivered file as a message ``📎 Files:`` followed by
Markdown links into :data:`~.surface.FILES_ROUTE`. A card that says "review the draft" is only
answerable when the draft is on it, so the secretary home shows those files on
the card (#1374). Only links into the thread's own file area are taken: a message cannot point a
card at another thread's files or at an outside address.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import islice
from typing import Any
from urllib.parse import urlsplit

from .surface import FILES_ROUTE

FILES_MARKER = "📎 Files:"
#: How far back a card looks for delivered files, and how many it shows.
SCAN_MESSAGES = 40
MAX_FILES = 6
_LINK = re.compile(r"\[([^\]\n]{1,200})\]\((/console/api/files/(\d+)/[0-9a-f]{32}/[^)\s]{1,300})\)")


@dataclass(frozen=True, slots=True)
class DeliveredFile:
    """A verified link, with its source objects for the panel's extra metadata."""

    name: str
    url: str
    message: Any
    attachment: Any = None


def console_links(thread_key: int, rows: Iterable[tuple[str, Any]]) -> Iterator[DeliveredFile]:
    """Keep the newest occurrence of each URL in this thread's own file area."""
    seen: set[str] = set()
    for content, message in rows:
        if not content.startswith(FILES_MARKER):
            continue
        for name, url, owner in _LINK.findall(content):
            if owner != str(thread_key) or not url.startswith(FILES_ROUTE) or url in seen:
                continue
            seen.add(url)
            yield DeliveredFile(name, url, message)


def _card_files(files: Iterable[DeliveredFile]) -> list[dict[str, str]]:
    return [{"name": f.name, "url": f.url} for f in islice(files, MAX_FILES)]


def delivered_files(thread_key: int, contents: Iterable[str]) -> list[dict[str, str]]:
    """Links on the decision card, newest first."""
    return _card_files(console_links(thread_key, ((text, None) for text in contents)))


async def files_for(conversations: Any, thread_key: int) -> list[dict[str, str]]:
    """The files a console conversation delivered recently; [] for anything else."""
    if conversations is None or await conversations.get(thread_key) is None:
        return []
    history = await conversations.history(thread_key, SCAN_MESSAGES)
    newest_first = [m.content for m in reversed(history)]
    return delivered_files(thread_key, newest_first)


#: Discord attachments are read through the API: once per request, then reused this long.
DISCORD_CACHE_SECONDS = 300
DISCORD_SCAN = 25


#: Where Discord serves attachments. Anything else is not a file the thread delivered.
ATTACHMENT_HOSTS = frozenset({"cdn.discordapp.com", "media.discordapp.net"})


def _attachment_url(raw: Any) -> str | None:
    url = str(raw or "")
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.hostname not in ATTACHMENT_HOSTS or parsed.username:
        return None
    return url


def bot_attachments(messages: Iterable[Any], bot_id: int | None) -> Iterator[DeliveredFile]:
    """Accept only this bot's non-webhook messages on Discord attachment hosts."""
    if bot_id is None:
        return
    for message in messages:
        author = getattr(message, "author", None)
        if getattr(author, "id", None) != bot_id or getattr(message, "webhook_id", None):
            continue
        for attachment in getattr(message, "attachments", None) or []:
            url = _attachment_url(getattr(attachment, "url", ""))
            if url is not None:
                name = str(getattr(attachment, "filename", "") or "file")
                yield DeliveredFile(name, url, message, attachment)


def attachment_files(messages: Iterable[Any], *, bot_id: int | None) -> list[dict[str, str]]:
    """Discord attachments on the decision card, newest first."""
    return _card_files(bot_attachments(messages, bot_id))
