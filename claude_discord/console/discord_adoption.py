"""Carry Discord conversations over to the Console when Discord is switched off.

A deployment that drops Discord (``CCDB_FRONTENDS=console`` or ``console,teams``)
still has every conversation that started as a Discord thread: their sessions,
waits, cards, children and situation panels are rows keyed by the thread's
snowflake. Without Discord nothing can resolve those keys any more, so the
Console stops listing them, cannot show or continue them, and waits retry
against Discord forever.

Adoption makes each of them a Console conversation under the *same* key:

- the ``frontend_threads`` row becomes ``console`` (external id ``discord:<id>``),
  so every path that resolves a key through the router finds the Console;
- a ``console_conversations`` row is created, so the Console owns it;
- the Discord thread's name and latest messages are copied in, read once
  through Discord's REST API when the bot token is still configured.

Nothing else moves: sessions, waits, lineage, cards and panels already use the
key. Adoption is recorded in ``discord_adoption`` so it is idempotent and can be
released: starting with Discord again hands the keys back to Discord (the
copied messages stay stored and reappear if Discord is switched off again).
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import aiohttp

from claude_code_core.sqlite_pool import connect as pooled_connect

from ..discord_ui.embeds import COLOR_ASK, COLOR_ERROR
from ..timestamps import now_timestamp
from .conversations import (
    CONSOLE_FRONTEND,
    MAX_MESSAGE_CHARS,
    MAX_NAME_CHARS,
    ConversationRepository,
)

logger = logging.getLogger(__name__)

#: ``external_id`` prefix of an adopted conversation in ``frontend_threads``.
EXTERNAL_PREFIX = "discord:"
#: Messages copied per conversation; ``0`` copies none (names are still read).
HISTORY_ENV = "CCDB_DISCORD_ADOPT_HISTORY"
DEFAULT_HISTORY = 100
#: Discord's own page limit for ``GET /channels/{id}/messages``.
MAX_PAGE = 100
#: Pause between REST calls; Discord's per-route limit is about 5 per second.
REQUEST_GAP_SECONDS = 0.25
#: Discord snowflakes from 2015 on are larger than this; smaller keys are not Discord's.
MIN_SNOWFLAKE = 10**15
DISCORD_EPOCH_MS = 1420070400000
API_BASE = "https://discord.com/api/v10"
#: Message types that are conversation (default, reply); others are system notices.
_CONVERSATION_TYPES = frozenset({0, 19})
#: Embed colours that carry something the person must read (as in console.messages).
_AGENT_EMBED_COLORS = frozenset({COLOR_ASK, COLOR_ERROR, 0x00BFFF})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS discord_adoption (
    thread_key INTEGER PRIMARY KEY,
    adopted_at TEXT NOT NULL,
    released_at TEXT,
    history_at TEXT,
    history_count INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    placeholder TEXT
);
"""

#: Tables whose thread keys name a conversation someone may still need, and the
#: columns holding them. ``frontend_threads`` alone is not one: it keeps every
#: thread the deployment ever saw, and adopting those floods the board with
#: threads Discord had long archived.
_KEY_SOURCES: tuple[tuple[str, str, str], ...] = (
    ("sessions", "thread_id", "1"),
    ("work_items", "thread_id", "thread_id IS NOT NULL"),
    ("thread_lineage", "thread_id", "1"),
    ("thread_lineage", "parent_thread_id", "1"),
    ("pending_waits", "thread_id", "status IN ('active', 'resuming')"),
    ("pending_resumes", "thread_id", "1"),
    ("decision_requests", "thread_id", "1"),
)


@dataclass(frozen=True)
class ThreadInfo:
    """What Discord says about one thread."""

    name: str | None
    parent_id: str | None


@dataclass(frozen=True)
class CopiedMessage:
    """One Discord message, reduced to what a Console conversation stores."""

    author: str
    is_bot: bool
    content: str
    created_at: str


@dataclass
class AdoptionReport:
    adopted: list[int] = field(default_factory=list)
    released: int = 0


def snowflake_time(key: int) -> str:
    """The creation time encoded in a Discord snowflake, in the Console's format."""
    ms = (key >> 22) + DISCORD_EPOCH_MS
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def history_limit(env: dict[str, str] | None = None) -> int:
    raw = (env if env is not None else os.environ).get(HISTORY_ENV, "").strip()
    if not raw:
        return DEFAULT_HISTORY
    try:
        return max(0, min(MAX_PAGE, int(raw)))
    except ValueError:
        logger.warning("%s=%r is not a number; using %d", HISTORY_ENV, raw, DEFAULT_HISTORY)
        return DEFAULT_HISTORY


async def _tables(conn: Any) -> set[str]:
    rows = await conn.execute_fetchall("SELECT name FROM sqlite_master WHERE type = 'table'")
    return {str(r[0]) for r in rows}


async def _candidates(conn: Any) -> list[int]:
    """Keys of Discord conversations the Console does not own yet."""
    tables = await _tables(conn)
    keys: set[int] = set()
    for table, column, where in _KEY_SOURCES:
        if table not in tables:
            continue
        try:
            rows = await conn.execute_fetchall(
                f"SELECT DISTINCT {column} FROM {table} WHERE {where}"
            )
        except Exception:  # an older schema without the column: skip that source
            logger.debug("adoption: %s.%s unreadable", table, column, exc_info=True)
            continue
        keys.update(int(r[0]) for r in rows if r[0] is not None)
    keys = {k for k in keys if k >= MIN_SNOWFLAKE}
    other = await conn.execute_fetchall(
        "SELECT thread_key FROM frontend_threads WHERE frontend != 'discord'"
    )
    owned = await conn.execute_fetchall("SELECT thread_key FROM console_conversations")
    keys -= {int(r[0]) for r in other}
    keys -= {int(r[0]) for r in owned}
    return sorted(keys)


async def _fallback_names(conn: Any, keys: Iterable[int]) -> dict[int, tuple[str, str]]:
    """``key -> (name, last activity)`` from what the database already knows."""
    tables = await _tables(conn)
    names: dict[int, tuple[str, str]] = {}
    wanted = set(keys)
    if "work_items" in tables:
        rows = await conn.execute_fetchall(
            "SELECT thread_id, title, updated_at FROM work_items WHERE thread_id IS NOT NULL"
        )
        for key, title, updated in rows:
            if key in wanted:
                names[int(key)] = (str(title or "").strip(), str(updated or ""))
    return names


async def adopt(db_path: str, conversations: ConversationRepository) -> AdoptionReport:
    """Make every Discord conversation a Console conversation under its own key.

    Fast and local: no network. Names are placeholders until :func:`copy_from_discord`
    reads the real ones. Idempotent.
    """
    report = AdoptionReport()
    async with pooled_connect(db_path) as conn:
        await conn.executescript(_SCHEMA)
        keys = await _candidates(conn)
        known = await _fallback_names(conn, keys)
        now = now_timestamp()
        for key in keys:
            title, updated = known.get(key, ("", ""))
            created = snowflake_time(key)
            placeholder = (title or f"Discord thread {key}")[:MAX_NAME_CHARS]
            await conn.execute(
                "INSERT INTO frontend_threads (thread_key, frontend, external_id) VALUES (?, ?, ?)"
                " ON CONFLICT(thread_key) DO UPDATE SET frontend = excluded.frontend,"
                " external_id = excluded.external_id",
                (key, CONSOLE_FRONTEND, f"{EXTERNAL_PREFIX}{key}"),
            )
            await conn.execute(
                "INSERT OR IGNORE INTO console_conversations"
                " (thread_key, name, created_at, last_activity_at) VALUES (?, ?, ?, ?)",
                (key, placeholder, created, updated or created),
            )
            await conn.execute(
                "INSERT INTO discord_adoption (thread_key, adopted_at, placeholder)"
                " VALUES (?, ?, ?)"
                " ON CONFLICT(thread_key) DO UPDATE SET adopted_at = excluded.adopted_at,"
                # Adopted again after Discord ran: read its name and new messages again.
                " released_at = NULL, history_at = NULL, placeholder = excluded.placeholder",
                (key, now, placeholder),
            )
            report.adopted.append(key)
        await conn.commit()
    if report.adopted:
        logger.info("Adopted %d Discord conversation(s) into the Console", len(report.adopted))
    return report


async def release(db_path: str) -> int:
    """Hand adopted conversations back to Discord (Discord is enabled again).

    The copied and Console-written messages stay in ``console_messages``; only the
    ownership moves, so the Discord thread is where the conversation continues.
    """
    async with pooled_connect(db_path) as conn:
        await conn.executescript(_SCHEMA)
        rows = await conn.execute_fetchall(
            "SELECT thread_key FROM discord_adoption WHERE released_at IS NULL"
        )
        keys = [int(r[0]) for r in rows]
        now = now_timestamp()
        for key in keys:
            await conn.execute(
                "UPDATE frontend_threads SET frontend = 'discord', external_id = ?"
                " WHERE thread_key = ? AND external_id = ?",
                (str(key), key, f"{EXTERNAL_PREFIX}{key}"),
            )
            await conn.execute("DELETE FROM console_conversations WHERE thread_key = ?", (key,))
            await conn.execute(
                "UPDATE discord_adoption SET released_at = ? WHERE thread_key = ?", (now, key)
            )
        await conn.commit()
    if keys:
        logger.info("Returned %d adopted conversation(s) to Discord", len(keys))
    return len(keys)


def reduce_message(raw: dict[str, Any]) -> CopiedMessage | None:
    """A Discord REST message as Console text, or None for a notice not worth keeping."""
    if raw.get("type", 0) not in _CONVERSATION_TYPES:
        return None
    author = raw.get("author") or {}
    is_bot = bool(author.get("bot"))
    name = str(author.get("global_name") or author.get("username") or "unknown")
    parts = [str(raw.get("content") or "").strip()]
    for embed in raw.get("embeds") or []:
        if is_bot and parts[0] == "" and embed.get("color") not in _AGENT_EMBED_COLORS:
            continue  # the relay's status embeds: bookkeeping, not conversation
        text = "\n".join(
            str(embed.get(k) or "").strip() for k in ("title", "description") if embed.get(k)
        )
        if text:
            parts.append(text)
    for attachment in raw.get("attachments") or []:
        parts.append(f"📎 {attachment.get('filename', 'file')}")
    content = "\n\n".join(p for p in parts if p)
    if not content:
        return None
    stamp = str(raw.get("timestamp") or "")
    try:
        created = datetime.fromisoformat(stamp).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        created = now_timestamp()
    return CopiedMessage(name, is_bot, content[:MAX_MESSAGE_CHARS], created)


class DiscordReader:
    """Read thread names and messages over Discord's REST API, with a bot token."""

    def __init__(self, token: str, *, session: aiohttp.ClientSession | None = None) -> None:
        self._token = token
        self._session = session

    async def _get(self, path: str) -> Any:
        session = self._session
        assert session is not None
        for _ in range(5):
            async with session.get(
                f"{API_BASE}{path}", headers={"Authorization": f"Bot {self._token}"}
            ) as response:
                if response.status == 429:
                    body = await response.json(content_type=None)
                    await asyncio.sleep(float(body.get("retry_after", 1.0)) + 0.1)
                    continue
                if response.status in (403, 404):
                    return None
                if response.status == 401:
                    raise PermissionError("Discord rejected the bot token")
                response.raise_for_status()
                return await response.json(content_type=None)
        raise RuntimeError(f"Discord kept rate-limiting {path}")

    async def thread(self, key: int) -> ThreadInfo | None:
        data = await self._get(f"/channels/{key}")
        if not isinstance(data, dict):
            return None
        return ThreadInfo(name=data.get("name"), parent_id=data.get("parent_id"))

    async def messages(self, key: int, limit: int) -> list[CopiedMessage]:
        data = await self._get(f"/channels/{key}/messages?limit={limit}")
        if not isinstance(data, list):
            return []
        copied = [reduce_message(m) for m in reversed(data)]  # Discord returns newest first
        return [m for m in copied if m is not None]


async def _pending_copies(db_path: str) -> list[int]:
    """Adopted conversations still waiting for their Discord name and history, busiest first."""
    async with pooled_connect(db_path) as conn:
        rows = await conn.execute_fetchall(
            "SELECT a.thread_key FROM discord_adoption a"
            " LEFT JOIN console_conversations c ON c.thread_key = a.thread_key"
            " LEFT JOIN work_items w ON w.thread_id = a.thread_key"
            " WHERE a.released_at IS NULL AND a.history_at IS NULL"
            " ORDER BY (COALESCE(w.state, 'done') = 'done'), c.last_activity_at DESC"
        )
    return [int(r[0]) for r in rows]


async def _store_copy(
    db_path: str, key: int, info: ThreadInfo | None, messages: list[CopiedMessage]
) -> None:
    async with pooled_connect(db_path) as conn:
        if info is not None and info.name:
            # Only over the placeholder: a marker set in the Console meanwhile stays.
            await conn.execute(
                "UPDATE console_conversations SET name = ? WHERE thread_key = ? AND name ="
                " (SELECT placeholder FROM discord_adoption WHERE thread_key = ?)",
                (info.name[:MAX_NAME_CHARS], key, key),
            )
        if info is not None and info.parent_id:
            await conn.execute(
                "UPDATE frontend_threads SET parent_external_id = ? WHERE thread_key = ?",
                (str(info.parent_id), key),
            )
        stored = 0
        for m in messages:
            # Skip what is already there, so a restart or a second adoption never doubles it.
            seen = list(
                await conn.execute_fetchall(
                    "SELECT 1 FROM console_messages"
                    " WHERE thread_key = ? AND created_at = ? AND content = ? LIMIT 1",
                    (key, m.created_at, m.content),
                )
            )
            if seen:
                continue
            await conn.execute(
                "INSERT INTO console_messages (thread_key, author, is_bot, content, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (key, m.author, int(m.is_bot), m.content, m.created_at),
            )
            stored += 1
        await conn.execute(
            "UPDATE discord_adoption SET history_at = ?, history_count = ?, error = NULL"
            " WHERE thread_key = ?",
            (now_timestamp(), stored, key),
        )
        await conn.commit()


async def _store_error(db_path: str, key: int, error: str) -> None:
    async with pooled_connect(db_path) as conn:
        await conn.execute(
            "UPDATE discord_adoption SET history_at = ?, error = ? WHERE thread_key = ?",
            (now_timestamp(), error[:500], key),
        )
        await conn.commit()


async def copy_from_discord(
    db_path: str,
    reader: DiscordReader,
    *,
    limit: int,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> int:
    """Copy the Discord name and latest messages into each adopted conversation.

    Resumable: each conversation is marked when done, so a restart continues where
    this stopped. Stops (without marking) when Discord rejects the token.
    """
    copied = 0
    for key in await _pending_copies(db_path):
        try:
            info = await reader.thread(key)
            await sleep(REQUEST_GAP_SECONDS)
            messages = await reader.messages(key, limit) if limit and info is not None else []
            await sleep(REQUEST_GAP_SECONDS)
        except PermissionError:
            logger.warning("adoption: Discord rejected the bot token; history copy stopped")
            return copied
        except Exception as exc:
            logger.warning("adoption: could not read Discord thread %s: %s", key, exc)
            await _store_error(db_path, key, str(exc))
            continue
        await _store_copy(db_path, key, info, messages)
        copied += 1
    if copied:
        logger.info("adoption: copied Discord names and history into %d conversation(s)", copied)
    return copied


async def run_copy(db_path: str, token: str, limit: int) -> int:
    """:func:`copy_from_discord` with its own HTTP session (for a background task)."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
        return await copy_from_discord(db_path, DiscordReader(token, session=session), limit=limit)


__all__ = [
    "AdoptionReport",
    "CopiedMessage",
    "DiscordReader",
    "ThreadInfo",
    "adopt",
    "copy_from_discord",
    "history_limit",
    "reduce_message",
    "release",
    "run_copy",
    "snowflake_time",
]
