"""Exercise both HTTP boundaries of one approved snapshot."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

from aiohttp.test_utils import TestClient, TestServer

from claude_code_core.codex_runner import CodexRunner
from claude_discord.console.auth import SESSION_COOKIE, ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import CSRF_HEADER, ConsoleServer
from claude_discord.ext.api_server import ApiServer
from tests.console_http import console_http


async def test_board_share(tmp_path, monkeypatch):
    api = ApiServer(repo=MagicMock(), bot=MagicMock(), default_channel_id=1, port=0)
    auth = ConsoleAuthenticator(
        ConsoleAuthConfig(passkeys=True, token="x" * 40),
        sessions=AsyncMock(session_identity=AsyncMock(return_value="passkey:test")),
    )
    console = ConsoleServer(api, MagicMock(db_path=":memory:"), auth, port=0)
    item = {"title": "One", "thread_id": "42", "id": "t42", "summary": "private"}
    monkeypatch.setattr(
        console, "_board_payload", AsyncMock(return_value=({"items": [item]}, "sig"))
    )
    grant = "/console/api/board/share/42"
    take = "/api/threads/42/board-snapshot"
    csrf = {CSRF_HEADER: "1"}

    def key(thread):
        return {"X-Board-Key": CodexRunner(thread_id=thread)._build_env()["CCDB_BOARD_KEY"]}

    async with (
        console_http(console) as user,
        TestClient(TestServer(api.app)) as agent,
    ):
        assert (await user.post(grant, headers=csrf)).status == 401
        assert (
            await user.post(grant, headers={**csrf, "Authorization": "Bearer " + "x" * 40})
        ).status == 403
        user.session.cookie_jar.update_cookies({SESSION_COOKIE: "signed-in"})
        assert (await user.post(grant)).status == 403
        assert (await agent.post(take, headers=key(42))).status == 404
        assert (await user.post(grant, headers=csrf)).status == 200
        assert (await agent.post(take)).status == 403
        assert (await agent.post(take, headers=key(43))).status == 403
        responses = await asyncio.gather(*(agent.post(take, headers=key(42)) for _ in range(2)))
        assert sorted(r.status for r in responses) == [200, 404]
        ok = next(r for r in responses if r.status == 200)
        assert ok.headers["Cache-Control"] == "no-store"
        assert (await ok.json())["items"] == [{"title": "One", "thread_id": "42", "id": "t42"}]
        assert (await user.post(grant, headers=csrf)).status == 200
        api.board_shares._pending["42"] = (0, b"expired")
        assert (await agent.post(take, headers=key(42))).status == 404
