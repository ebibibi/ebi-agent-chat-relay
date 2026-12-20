"""CLI session scanner for syncing Claude Code sessions with Discord.

Scans the Claude Code session storage directory (~/.claude/projects/)
to discover sessions that were started from the CLI and could be
synced as Discord threads.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .database.settings_repo import SettingsRepository

logger = logging.getLogger(__name__)

SETTING_SYNC_THREAD_STYLE = "sync_thread_style"
THREAD_STYLE_CHANNEL = "channel"
THREAD_STYLE_MESSAGE = "message"
VALID_THREAD_STYLES = {THREAD_STYLE_CHANNEL, THREAD_STYLE_MESSAGE}

SETTING_SYNC_SINCE_HOURS = "sync_since_hours"
SETTING_SYNC_MIN_RESULTS = "sync_min_results"


async def sync_limits(repo: SettingsRepository | None) -> tuple[int, int]:
    """Read the command defaults for (hours, minimum). Zero disables either filter."""

    async def number(key: str, default: int) -> int:
        raw = await repo.get(key) if repo is not None else None
        return int(raw) if raw is not None and raw.isdigit() else default

    return await number(SETTING_SYNC_SINCE_HOURS, 24), await number(SETTING_SYNC_MIN_RESULTS, 10)


# UUID pattern for session JSONL files
_SESSION_FILE_PATTERN = re.compile(r"^[a-f0-9\-]{36}\.jsonl$")

# Max summary length
_MAX_SUMMARY_LEN = 100


@dataclass(frozen=True)
class SessionMessage:
    """A single message from a CLI session conversation."""

    role: str  # "user" or "assistant"
    content: str  # Truncated text content
    timestamp: str | None


@dataclass(frozen=True)
class CliSession:
    """A session discovered from Claude Code CLI storage."""

    session_id: str
    working_dir: str | None
    summary: str | None
    timestamp: str | None


def scan_cli_sessions(
    base_path: str,
    *,
    limit: int = 50,
    max_lines_per_file: int = 20,
    since_days: int = 0,
    since_hours: int = 0,
    min_results: int = 0,
) -> list[CliSession]:
    """Scan a Claude Code projects directory for sessions.

    Supports two-tier filtering: first returns sessions modified within
    ``since_hours``.  If fewer than ``min_results`` are found, fills up
    to ``min_results`` from the most recently modified files regardless
    of age.  This ensures there are always enough results while
    prioritising recent activity.

    Args:
        base_path: Path to scan. Can be a project directory (containing .jsonl
                   files directly) or the parent ~/.claude/projects/ directory
                   (containing project subdirectories).
        limit: Maximum number of sessions to return. Files are sorted by
               modification time (newest first) and only the newest ``limit``
               files are parsed. Set to 0 for no limit.
        max_lines_per_file: Maximum lines to read per file when searching for
                            the first user message. Prevents reading entire
                            multi-MB session files.
        since_days: Only include files modified within the last N days.
                    Set to 0 (default) for no time filter.  Ignored when
                    ``since_hours`` is set.
        since_hours: Primary time filter — include files modified within the
                     last N hours.  When set together with ``min_results``,
                     enables two-tier filtering.  Set to 0 (default) for no
                     hour-based filter.
        min_results: Minimum number of results to return.  When the time
                     filter yields fewer files, the most recently modified
                     files are added until this minimum is reached (or all
                     files are exhausted).  Set to 0 (default) for no minimum.

    Returns:
        List of CliSession objects discovered, sorted by timestamp descending.
    """
    base = Path(base_path)
    if not base.is_dir():
        return []

    # Collect all .jsonl files — either directly in base_path or in subdirectories
    jsonl_files = list(base.glob("*.jsonl")) + list(base.glob("*/*.jsonl"))

    # Filter to session files only
    jsonl_files = [p for p in jsonl_files if _SESSION_FILE_PATTERN.match(p.name)]

    # Sort by modification time (newest first) — needed for both filter paths
    jsonl_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)

    # --- Two-tier filtering (since_hours + min_results) ---
    if since_hours > 0:
        cutoff = time.time() - (since_hours * 3600)
        recent = [p for p in jsonl_files if p.stat().st_mtime >= cutoff]
        if min_results > 0 and len(recent) < min_results:
            # Fill up to min_results from most recent (already sorted)
            seen = set(id(p) for p in recent)
            for p in jsonl_files:
                if id(p) not in seen:
                    recent.append(p)
                if len(recent) >= min_results:
                    break
        jsonl_files = recent
    # --- Legacy since_days filter (backward compat) ---
    elif since_days > 0:
        cutoff = time.time() - (since_days * 86400)
        jsonl_files = [p for p in jsonl_files if p.stat().st_mtime >= cutoff]

    # Apply limit
    if limit > 0:
        jsonl_files = jsonl_files[:limit]

    sessions: list[CliSession] = []
    for jsonl_path in jsonl_files:
        session = _parse_session_file(jsonl_path, max_lines=max_lines_per_file)
        if session:
            sessions.append(session)

    # Sort by timestamp descending (most recent first)
    sessions.sort(key=lambda s: s.timestamp or "", reverse=True)
    return sessions


def _session_records(
    lines: Iterable[str], *, max_lines: int | None = None
) -> Iterator[dict[str, Any]]:
    """Count physical lines, including blank and malformed ones, against the scan limit."""
    for number, line in enumerate(lines, start=1):
        if max_lines is not None and number > max_lines:
            break
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def _visible_text(record: dict[str, Any]) -> str:
    """Hide metadata and XML-prefixed internal commands in both summary and history."""
    if record.get("isMeta"):
        return ""
    text = _extract_content_text(record.get("message", {}).get("content", "")).strip()
    return "" if text.startswith("<") else text


def _parse_session_file(path: Path, *, max_lines: int = 20) -> CliSession | None:
    """Use the first visible user message for the summary and working directory."""
    timestamp: str | None = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for data in _session_records(f, max_lines=max_lines):
                if data.get("type") != "user":
                    continue
                # Even a hidden user message can supply the session start time.
                timestamp = timestamp or data.get("timestamp")
                content = _visible_text(data)
                if content:
                    return CliSession(
                        session_id=path.stem,
                        working_dir=data.get("cwd"),
                        summary=content[:_MAX_SUMMARY_LEN],
                        timestamp=timestamp,
                    )
    except OSError:
        logger.debug("Failed to read session file: %s", path, exc_info=True)
    return None


def _extract_content_text(content: object) -> str:
    """Extract plain text from a message content field.

    Content can be a string or a list of content blocks.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return " ".join(parts) if parts else ""
    return ""


def extract_recent_messages(
    base_path: str,
    session_id: str,
    *,
    count: int = 5,
    max_content_len: int = 300,
) -> list[SessionMessage]:
    """Extract the most recent user/assistant messages from a session file.

    Reads the JSONL file for the given session and returns the last ``count``
    conversation turns (user + assistant pairs).

    Args:
        base_path: The base path to search for session files.
        session_id: The session UUID to look up.
        count: Number of recent messages to return.
        max_content_len: Maximum character length per message content.

    Returns:
        List of SessionMessage, ordered chronologically (oldest first).
    """
    base = Path(base_path)
    # Find the session file
    candidates = list(base.glob(f"**/{session_id}.jsonl"))
    if not candidates:
        return []

    path = candidates[0]
    all_messages: list[SessionMessage] = []

    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for data in _session_records(f):
                role = data.get("type")
                if role not in ("user", "assistant"):
                    continue
                content = _visible_text(data)
                if not content:
                    continue

                truncated = content[:max_content_len]
                if len(content) > max_content_len:
                    truncated += "..."

                all_messages.append(
                    SessionMessage(
                        role=role,
                        content=truncated,
                        timestamp=data.get("timestamp"),
                    )
                )

    except OSError:
        logger.debug("Failed to read session file: %s", path, exc_info=True)
        return []

    # Return last N messages
    return all_messages[-count:]
