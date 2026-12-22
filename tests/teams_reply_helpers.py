"""Shared HTTP setup for Teams reply tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import MagicMock

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.database.ingest_repo import IngestResultRepository
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.ext import teams_reply, teams_sync
from claude_discord.ext.api_server import ApiServer

TOKEN = "test-ingest-token"  # noqa: S105 - test fixture, not a real credential
AUTH = {"Authorization": f"Bearer {TOKEN}"}
TEAM = "3a2b1c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
ROOT = "1784110000000"


async def reply_server(tmp_path: Path, *, cog: MagicMock | None = None) -> ApiServer:
    db = str(tmp_path / "t.db")
    repo = NotificationRepository(db)
    await repo.init_db()
    ingest_repo = IngestResultRepository(db)
    await ingest_repo.init_db()
    bot = MagicMock()
    bot.get_channel.return_value = MagicMock(spec=discord.TextChannel)
    if cog is not None:
        bot.cogs = {"ClaudeChatCog": cog}
    return ApiServer(
        repo=repo,
        bot=bot,
        default_channel_id=12345,
        ingest_token=TOKEN,
        ingest_repo=ingest_repo,
        teams_vault_root=str(tmp_path / "vault"),
        working_dir=str(tmp_path),
    )


@pytest.fixture
async def client(api: ApiServer) -> AsyncIterator[TestClient]:
    async with TestClient(TestServer(api.app)) as c:
        yield c


async def link_run(api: ApiServer, thread: dict, thread_id: str) -> None:
    key = teams_reply.thread_key(teams_sync.parse_thread_ref(thread))
    await api.ingest_repo.create(  # type: ignore[union-attr]
        result_id=f"r-{thread_id}", thread_id=thread_id, teams_thread_key=key
    )
