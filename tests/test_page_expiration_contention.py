"""Optional expiration must not hide committed pages during write contention."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import aiosqlite
import pytest

from claude_discord.database.models import init_db
from claude_discord.database.pages_repo import PageRepository


async def test_pages_remain_visible_under_write_lock_then_expire(tmp_path, caplog) -> None:
    path = str(tmp_path / "sessions.db")
    await init_db(path)
    repo = PageRepository(path)
    await repo.init_db()
    await repo.put_page("queue", {"title": "Queue", "expire_days": 1})
    await repo.add_item(
        "queue", {"key": "old", "body": "Old item", "created_at": "2026-01-01T00:00:00Z"}
    )
    now = datetime(2026, 1, 3, tzinfo=UTC)

    async with aiosqlite.connect(path) as writer:
        await writer.execute("BEGIN IMMEDIATE")
        try:
            pages = await repo.list_pages(now)
            assert [page.slug for page in pages] == ["queue"]
            assert "expiration deferred" in caplog.text
            # Polls in the same maintenance interval do not attempt another blocked write.
            with patch.object(repo, "expire_stale", new_callable=AsyncMock) as expire:
                assert [page.slug for page in await repo.list_pages()] == ["queue"]
                expire.assert_not_awaited()
            async with aiosqlite.connect(path) as reader:
                assert await reader.execute_fetchall("SELECT state FROM console_page_items") == [
                    ("open",)
                ]
        finally:
            await writer.rollback()

    # The next maintenance interval is due; the deferred work is not lost.
    with patch("claude_discord.database.pages_repo._EXPIRE_EVERY_SECONDS", 0):
        assert [page.slug for page in await repo.list_pages()] == ["queue"]
    async with aiosqlite.connect(path) as reader:
        assert await reader.execute_fetchall("SELECT state FROM console_page_items") == [
            ("skipped",)
        ]


@pytest.mark.parametrize("code", [sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_BUSY_SNAPSHOT])
async def test_lock_codes_allow_page_reads(tmp_path, code) -> None:
    repo = PageRepository(str(tmp_path / "pages.db"))
    await repo.init_db()
    await repo.put_page("queue", {"title": "Queue"})
    error = sqlite3.OperationalError("contention")
    error.sqlite_errorcode = code
    with patch.object(repo, "expire_stale", side_effect=error):
        assert [page.slug for page in await repo.list_pages()] == ["queue"]


async def test_other_database_errors_are_not_suppressed(tmp_path) -> None:
    repo = PageRepository(str(tmp_path / "pages.db"))
    await repo.init_db()
    with (
        patch.object(repo, "expire_stale", side_effect=sqlite3.OperationalError("no such table")),
        pytest.raises(sqlite3.OperationalError, match="no such table"),
    ):
        await repo.list_pages()
