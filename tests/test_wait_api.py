"""Tests for POST/GET/DELETE /api/waits."""

from __future__ import annotations

from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.database.wait_repo import WaitRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.waits import MAX_WAITS_PER_THREAD


@pytest.fixture(autouse=True)
def _cwd_roots(monkeypatch, tmp_path_factory) -> None:
    """Allow probe working directories under pytest's temp root."""
    monkeypatch.setenv("CCDB_WAIT_CWD_ROOTS", str(tmp_path_factory.getbasetemp()))


def _client(
    api_notifications: NotificationRepository,
    *,
    waits_enabled: bool = True,
    session_repo=None,
) -> TestClient:
    bot = MagicMock()
    bot.cogs = {}
    api = ApiServer(
        repo=api_notifications, bot=bot, host="127.0.0.1", port=0, session_repo=session_repo
    )
    api.wait_repo = WaitRepository(api_notifications.db_path) if waits_enabled else None
    return TestClient(TestServer(api.app))


@pytest.fixture
async def client(api_notifications: NotificationRepository) -> AsyncIterator[TestClient]:
    async with _client(api_notifications) as c:
        yield c


def _body(**overrides: object) -> dict:
    body: dict = {
        "thread_id": 42,
        "argv": ["gh", "pr", "checks", "5"],
        "pending_exit_codes": [8],
        "label": "PR #5 checks",
    }
    body.update(overrides)
    return body


async def test_create_returns_201_with_the_wait(client: TestClient) -> None:
    resp = await client.post("/api/waits", json=_body())
    assert resp.status == 201
    data = await resp.json()
    assert data["wait"]["thread_id"] == 42
    assert data["wait"]["status"] == "active"
    assert data["wait"]["argv"] == ["gh", "pr", "checks", "5"]


@pytest.mark.parametrize(
    "body",
    [
        _body(argv="gh pr checks 5"),
        _body(pending_exit_codes=None),
        _body(thread_id=None),
        _body(done_values="completed"),
    ],
)
async def test_create_rejects_bad_specs(client: TestClient, body: dict) -> None:
    resp = await client.post("/api/waits", json=body)
    assert resp.status == 400
    assert "error" in await resp.json()


async def test_create_rejects_invalid_json(client: TestClient) -> None:
    resp = await client.post("/api/waits", data="{nope")
    assert resp.status == 400


async def test_registering_the_same_probe_again_returns_200(client: TestClient) -> None:
    first = await (await client.post("/api/waits", json=_body())).json()
    resp = await client.post("/api/waits", json=_body())
    assert resp.status == 200
    data = await resp.json()
    assert data["status"] == "already_waiting"
    assert data["wait"]["id"] == first["wait"]["id"]


async def test_create_reports_limit_with_429(client: TestClient) -> None:
    for i in range(MAX_WAITS_PER_THREAD):
        body = _body(argv=["probe", str(i)])
        assert (await client.post("/api/waits", json=body)).status == 201
    resp = await client.post("/api/waits", json=_body())
    assert resp.status == 429


async def test_cwd_defaults_to_the_sessions_working_dir(
    api_notifications: NotificationRepository, tmp_path
) -> None:
    session_repo = MagicMock()
    session_repo.get = AsyncMock(return_value=SimpleNamespace(working_dir=str(tmp_path)))
    async with _client(
        api_notifications,
        session_repo=session_repo,
    ) as c:
        resp = await c.post("/api/waits", json=_body())
        assert (await resp.json())["wait"]["cwd"] == str(tmp_path)


async def test_missing_session_dir_leaves_cwd_unset(
    api_notifications: NotificationRepository, tmp_path
) -> None:
    session_repo = MagicMock()
    session_repo.get = AsyncMock(
        return_value=SimpleNamespace(working_dir=str(tmp_path / "removed-worktree"))
    )
    async with _client(
        api_notifications,
        session_repo=session_repo,
    ) as c:
        resp = await c.post("/api/waits", json=_body())
        assert (await resp.json())["wait"]["cwd"] is None


async def test_list_filters_by_thread(client: TestClient) -> None:
    await client.post("/api/waits", json=_body(thread_id=1))
    await client.post("/api/waits", json=_body(thread_id=2))
    resp = await client.get("/api/waits?thread_id=1")
    assert resp.status == 200
    waits = (await resp.json())["waits"]
    assert [w["thread_id"] for w in waits] == [1]
    all_waits = (await (await client.get("/api/waits")).json())["waits"]
    assert len(all_waits) == 2


async def test_list_rejects_bad_thread_id(client: TestClient) -> None:
    assert (await client.get("/api/waits?thread_id=abc")).status == 400


async def test_delete_cancels_an_active_wait(client: TestClient) -> None:
    wait_id = (await (await client.post("/api/waits", json=_body())).json())["wait"]["id"]
    assert (await client.delete(f"/api/waits/{wait_id}?thread_id=999")).status == 404
    assert (await client.delete(f"/api/waits/{wait_id}?thread_id=42")).status == 200
    assert (await client.delete(f"/api/waits/{wait_id}")).status == 404
    assert (await (await client.get("/api/waits")).json())["waits"] == []


async def test_delete_rejects_bad_id(client: TestClient) -> None:
    assert (await client.delete("/api/waits/abc")).status == 400


async def test_503_when_waits_are_not_configured(api_notifications: NotificationRepository) -> None:
    async with _client(api_notifications, waits_enabled=False) as c:
        assert (await c.post("/api/waits", json=_body())).status == 503
        assert (await c.get("/api/waits")).status == 503
        assert (await c.delete("/api/waits/1")).status == 503


@pytest.mark.parametrize("thread_id", [2**63, -(2**63) - 1])
@pytest.mark.parametrize("method,path", [("get", "/api/waits"), ("delete", "/api/waits/1")])
async def test_filter_rejects_out_of_range_thread_id(
    client: TestClient, thread_id: int, method: str, path: str
) -> None:
    resp = await client.request(method, path, params={"thread_id": str(thread_id)})
    assert resp.status == 400
    assert "error" in await resp.json()


@pytest.mark.parametrize("thread_id", [-(2**63), 2**63 - 1])
async def test_filter_accepts_sqlite_integer_boundaries(client: TestClient, thread_id: int) -> None:
    resp = await client.get("/api/waits", params={"thread_id": str(thread_id)})
    assert resp.status == 200
    assert (await resp.json())["waits"] == []
