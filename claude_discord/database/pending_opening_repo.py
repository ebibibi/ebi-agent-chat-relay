"""The first post of a conversation waiting for its agent to start (#2389)."""

from __future__ import annotations

from claude_code_core import sqlite_pool


class PendingOpeningRepository:
    """A session insert consumes the matching post (see consume_pending_opening)."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def save(self, thread_key: int, post: str) -> None:
        await sqlite_pool.execute_write(
            self.db_path,
            "INSERT INTO pending_openings (thread_key, post) "
            "SELECT ?, ? WHERE NOT EXISTS (SELECT 1 FROM sessions WHERE thread_id = ?)",
            (thread_key, post, thread_key),
        )

    async def get(self, thread_key: int) -> str | None:
        row = await sqlite_pool.fetch_tuple(
            self.db_path,
            "SELECT post FROM pending_openings WHERE thread_key = ?",
            (thread_key,),
        )
        return str(row[0]) if row is not None else None
