"""Tests for POST /api/teams/reply/stop — the extension's "stop and redo" button."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.database.ingest_repo import IngestResultRepository
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.ext import teams_reply, teams_sync
from claude_discord.ext.api_server import ApiServer

TOKEN = "test-ingest-token"  # noqa: S105 - test fixture, not a real credential
AUTH = {"Authorization": f"Bearer {TOKEN}"}
TEAM = "3a2b1c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
THREAD = {"team": TEAM, "root_mid": "1784110000000", "title": "対象スレッド"}
OTHER = {"team": TEAM, "root_mid": "1784110000555", "title": "別のスレッド"}


@pytest.fixture
async def api(tmp_path: Path) -> ApiServer:
    db = str(tmp_path / "t.db")
    repo = NotificationRepository(db)
    await repo.init_db()
    ingest_repo = IngestResultRepository(db)
    await ingest_repo.init_db()
    bot = MagicMock()
    bot.get_channel.return_value = MagicMock(spec=discord.TextChannel)
    server = ApiServer(
        repo=repo,
        bot=bot,
        default_channel_id=12345,
        ingest_token=TOKEN,
        ingest_repo=ingest_repo,
        teams_vault_root=str(tmp_path / "vault"),
        working_dir=str(tmp_path),
    )
    server._console = MagicMock()
    server._console.halt_item = AsyncMock(return_value=None)
    return server


@pytest.fixture
async def client(api: ApiServer) -> AsyncIterator[TestClient]:
    async with TestClient(TestServer(api.app)) as c:
        yield c


async def link_run(api: ApiServer, thread: dict, thread_id: str) -> None:
    key = teams_reply.thread_key(teams_sync.parse_thread_ref(thread))
    await api.ingest_repo.create(  # type: ignore[union-attr]
        result_id=f"r-{thread_id}", thread_id=thread_id, teams_thread_key=key
    )


async def stop(client: TestClient, thread: dict = THREAD) -> tuple[int, dict]:
    resp = await client.post(
        "/api/teams/reply/stop", json={"thread": thread, "messages": []}, headers=AUTH
    )
    return resp.status, await resp.json()


def halted(api: ApiServer) -> list[str]:
    return [c.args[0] for c in api._console.halt_item.await_args_list]


async def test_needs_the_ingest_token(client: TestClient) -> None:
    resp = await client.post("/api/teams/reply/stop", json={"thread": THREAD, "messages": []})
    assert resp.status == 401


async def test_no_reply_thread_is_404(client: TestClient) -> None:
    status, _ = await stop(client)
    assert status == 404


async def test_stops_only_running_threads_of_that_teams_thread(
    client: TestClient, api: ApiServer
) -> None:
    await link_run(api, THREAD, "111")
    await link_run(api, THREAD, "222")
    await link_run(api, OTHER, "999")
    api._running_thread_ids = lambda: {222, 999}  # type: ignore[method-assign]
    status, body = await stop(client)
    assert status == 200
    assert body["stopped"] == ["222"]
    assert halted(api) == ["t222"]


async def test_nothing_running_is_not_an_error(client: TestClient, api: ApiServer) -> None:
    await link_run(api, THREAD, "111")
    api._running_thread_ids = lambda: set()  # type: ignore[method-assign]
    status, body = await stop(client)
    assert status == 200
    assert body["stopped"] == []
    assert halted(api) == []


async def test_a_refused_stop_is_reported(client: TestClient, api: ApiServer) -> None:
    await link_run(api, THREAD, "111")
    api._running_thread_ids = lambda: {111}  # type: ignore[method-assign]
    api._console.halt_item = AsyncMock(
        return_value=web.json_response({"error": "nothing is running"}, status=409)
    )
    status, body = await stop(client)
    assert status == 502
    assert body["failed"] == [{"thread_id": "111", "error": "nothing is running"}]


async def test_status_advertises_the_capability(client: TestClient) -> None:
    resp = await client.post(
        "/api/teams/reply/status", json={"thread": THREAD, "messages": []}, headers=AUTH
    )
    assert (await resp.json())["capabilities"]["reply_stop"] is True


async def test_reachable_on_the_external_listener(api: ApiServer) -> None:
    app = api._build_external_app()
    paths = {r.resource.canonical for r in app.router.routes() if r.resource is not None}
    assert "/api/teams/reply/stop" in paths
