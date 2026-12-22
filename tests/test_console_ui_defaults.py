"""What a browser that never chose starts with: the LLM controls folded or open (#1760)."""

from __future__ import annotations

import logging

import pytest

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.ui_defaults import (
    AI_DETAILS_ENV,
    ai_details_default,
    ui_defaults,
)
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.version import running_version
from tests.console_http import console_http

TOKEN = "k" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_zero_config_folds() -> None:
    assert ai_details_default({}) == "folded"
    assert ai_details_default({AI_DETAILS_ENV: "  "}) == "folded"


@pytest.mark.parametrize("raw", ["open", "OPEN", " open "])
def test_operator_can_open_by_default(raw: str) -> None:
    assert ai_details_default({AI_DETAILS_ENV: raw}) == "open"


def test_folded_is_accepted_explicitly() -> None:
    assert ai_details_default({AI_DETAILS_ENV: "folded"}) == "folded"


def test_a_typo_folds_and_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert ai_details_default({AI_DETAILS_ENV: "opne"}) == "folded"
    assert AI_DETAILS_ENV in caplog.text


def test_ui_defaults_shape() -> None:
    assert ui_defaults({AI_DETAILS_ENV: "open"}) == {"ai_details": "open"}


@pytest.fixture
async def client(tmp_path):
    from unittest.mock import MagicMock

    repo = WorkItemRepository(str(tmp_path / "sessions.db"))
    await repo.init_db()
    api = MagicMock()
    api.default_channel_id = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    console = ConsoleServer(api, repo, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    async with console_http(console) as c:
        yield c


async def test_me_carries_the_operator_default(client, monkeypatch) -> None:
    monkeypatch.delenv(AI_DETAILS_ENV, raising=False)
    body = await (await client.get("/console/api/me", headers=AUTH)).json()
    assert body["ui"] == {"ai_details": "folded"}
    monkeypatch.setenv(AI_DETAILS_ENV, "open")
    body = await (await client.get("/console/api/me", headers=AUTH)).json()
    assert body["ui"] == {"ai_details": "open"}
    assert "identity" in body


async def test_me_carries_the_version_only_after_sign_in(client) -> None:
    body = await (await client.get("/console/api/me", headers=AUTH)).json()
    assert body["version"] == running_version()
    refused = await client.get("/console/api/me")
    assert refused.status == 401
    assert "version" not in await refused.json()
