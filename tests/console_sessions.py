"""Shared Console conversation fixtures for tests using the real HTTP routes."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import quote

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.conversations import ConversationRepository
from claude_discord.console.host import ConsoleSessionHost
from claude_discord.console.server import CSRF_HEADER, ConsoleServer
from claude_discord.console.surface import ConsoleFrontend
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.frontend_thread_repo import FrontendThreadRepository
from claude_discord.database.models import init_db

TOKEN = "k" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, CSRF_HEADER: "1"}


class FakeSessions:
    """What the session table would say: the last session id per key."""

    def __init__(self) -> None:
        self.records: dict[int, SimpleNamespace] = {}

    async def get(self, key: int) -> SimpleNamespace | None:
        return self.records.get(key)

    async def delete(self, key: int) -> bool:
        return self.records.pop(key, None) is not None

    async def update_context_stats(self, thread_id, context_window, context_used):
        self.records[thread_id].context_window = context_window
        self.records[thread_id].context_used = context_used


def backend_settings(backend: str = "claude", model: str | None = None) -> MagicMock:
    settings = MagicMock()
    settings.current_backend = AsyncMock(return_value=backend)
    settings.current_model = AsyncMock(return_value=model)
    settings.current_effort = AsyncMock(return_value=None)
    settings.repo = None
    return settings


async def console_storage(tmp_path):
    db = str(tmp_path / "sessions.db")
    await init_db(db)
    work = WorkItemRepository(db)
    await work.init_db()
    conversations = ConversationRepository(db)
    await conversations.init_db()
    frontend = ConsoleFrontend(
        conversations, FrontendThreadRepository(db), files_dir=tmp_path / "console_files"
    )
    return db, work, conversations, frontend


@pytest.fixture
async def env(tmp_path):
    _, work, conversations, frontend = await console_storage(tmp_path)

    runs: list = []
    sessions = FakeSessions()

    async def run_session(config) -> str | None:
        runs.append(config)
        await config.surface.send_text(f"answer to: {config.prompt}")
        sessions.records[config.surface.thread_key] = SimpleNamespace(
            session_id=f"s{len(runs)}", backend="claude", working_dir=None
        )
        return f"s{len(runs)}"

    settings = backend_settings()
    factory = MagicMock()
    factory.codex_command = "codex"
    host = ConsoleSessionHost(
        frontend=frontend,
        session_repo=sessions,
        backend_factory=factory,
        backend_settings=settings,
        run_session=run_session,
    )

    api = MagicMock()
    api.default_channel_id = None
    api.lineage_repo = None
    api.session_repo = None
    api.bot.get_channel.return_value = None
    chat_cog = MagicMock()
    chat_cog.spawn_session = AsyncMock()
    api.bot.cogs = {"ClaudeChatCog": chat_cog}
    api._running_thread_ids.return_value = set()
    console = ConsoleServer(
        api,
        work,
        ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)),
        port=0,
        conversations=conversations,
        host_session=host,
    )
    async with TestClient(TestServer(console.app)) as client:
        try:
            yield SimpleNamespace(
                client=client,
                host=host,
                runs=runs,
                conversations=conversations,
                chat_cog=chat_cog,
                console=console,
            )
        finally:
            # A 202 can arrive while the simulated turn is still writing its transcript.
            async with asyncio.timeout(10):
                await settle(host)


async def settle(host: ConsoleSessionHost, *, return_exceptions: bool = False) -> None:
    while host._tasks:
        await asyncio.gather(*host._tasks, return_exceptions=return_exceptions)


async def start_conversation(env, title: str = "Plan Sunday") -> str:
    created = await env.client.post("/console/api/items", json={"title": title}, headers=WRITE)
    capture_id = (await created.json())["item"]["id"]
    started = await env.client.post(
        f"/console/api/items/{capture_id}/start", json={}, headers=WRITE
    )
    assert started.status == 201
    await settle(env.host)
    return (await started.json())["item"]["id"]


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def upload_file(
    env, data: bytes = PNG, content_type: str = "image/png", name: str | None = None
):
    headers = {**WRITE, "Content-Type": content_type}
    if name is not None:
        headers["X-Filename"] = quote(name)
    return await env.client.post("/console/api/uploads", data=data, headers=headers)
