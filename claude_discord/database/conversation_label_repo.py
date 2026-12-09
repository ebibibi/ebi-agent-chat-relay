"""Names for conversations whose platform gives them none (#1846).

A Discord thread and a Console conversation carry their outcome marker
(❓ 👀 📋 🏁 ✅) in their own title. A Teams reply chain has no title, so the
label ccdb shows for it — the spawn title with the marker in front — is kept
here, keyed like every other table by the conversation's ThreadKey.
"""

from __future__ import annotations

from claude_code_core.sqlite_pool import connect as pooled_connect

__all__ = ["ConversationLabelRepository"]


class ConversationLabelRepository:
    """CRUD for the ``conversation_labels`` table (created by ``init_db``)."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def get(self, thread_key: int) -> str | None:
        async with pooled_connect(self.db_path) as conn:
            cursor = await conn.execute(
                "SELECT label FROM conversation_labels WHERE thread_key = ?", (thread_key,)
            )
            row = await cursor.fetchone()
        return str(row[0]) if row is not None else None

    async def set(self, thread_key: int, label: str) -> None:
        async with pooled_connect(self.db_path) as conn:
            await conn.execute(
                "INSERT INTO conversation_labels (thread_key, label) VALUES (?, ?) "
                "ON CONFLICT(thread_key) DO UPDATE SET label = excluded.label, "
                "updated_at = datetime('now', 'localtime')",
                (thread_key, label),
            )
            await conn.commit()
