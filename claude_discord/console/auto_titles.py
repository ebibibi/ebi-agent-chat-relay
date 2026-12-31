"""Best-effort names for conversations owned by the Console, including headless mode."""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from claude_code_core import sqlite_pool
from claude_code_core.child_env import cli_environment

from .. import anonymize_policy, title_state
from ..discord_ui.thread_renamer import suggest_retitle, suggest_title

logger = logging.getLogger(__name__)


async def suggest(api: Any, path: str, key: int, text: str, *, first: bool) -> None:
    try:
        messages = None if first else await title_state.claim(path, key, "console", text)
        if not first and not messages:
            return
        rows = await sqlite_pool.fetch_rows(
            path, "SELECT name FROM console_conversations WHERE thread_key=?", (key,)
        )
        if not rows or not await title_state.allowed(path, key, "console", rows[0][0]):
            return
        current = title_state.body(rows[0][0])
        factory = api.components.backend_factory
        record = await api.session_repo.get(key)
        folder = getattr(record, "working_dir", None) or factory.working_dir
        async with anonymize_policy.deciding_for_thread(key, folder):
            if messages:
                title = await suggest_retitle(
                    current, messages, claude_command=factory.claude_command, env=cli_environment()
                )
            else:
                title = await suggest_title(
                    text, claude_command=factory.claude_command, env=cli_environment()
                )
        if title:
            await apply(path, key, current, title)
    except Exception:
        logger.warning("Console title unavailable for %d", key, exc_info=True)


async def apply(path: str, key: int, expected: str, title: str) -> None:
    def work(db: sqlite3.Connection) -> None:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT name FROM console_conversations JOIN conversation_titles"
            " ON item='t'||thread_key WHERE thread_key=? AND source='console' AND expected=?",
            (key, expected),
        ).fetchone()
        if not row or title_state.body(row[0]) != expected:
            return
        name = title_state.replacement(row[0], title)
        db.execute("UPDATE console_conversations SET name=? WHERE thread_key=?", (name, key))
        db.execute(
            "UPDATE conversation_titles SET expected=? WHERE item=?",
            (title_state.body(name), f"t{key}"),
        )

    await sqlite_pool.run_transaction(path, work)
