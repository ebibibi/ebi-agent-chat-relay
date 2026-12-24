"""The server keeps the social destinations, so every device starts from the same ones (#2414)."""

from __future__ import annotations

from contextlib import AsyncExitStack
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient

from claude_discord.backend_settings import BackendSettings
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.social_settings import SETTING_KEY
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.models import init_db
from claude_discord.database.settings_repo import SettingsRepository
from tests.console_http import console_api, console_http

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
URL = "/console/api/defaults/social"
LINKEDIN = {"name": "LinkedIn", "on": True, "language": "en+ja", "note": "区切り線を入れる"}
X = {"name": "X", "on": False, "language": "", "note": ""}


@pytest.fixture
async def repo(tmp_path):
    db = str(tmp_path / "sessions.db")
    await init_db(db)
    return SettingsRepository(db)


@pytest.fixture
async def connect(tmp_path):
    async with AsyncExitStack() as stack:

        async def start(settings_repo) -> TestClient:
            work = WorkItemRepository(str(tmp_path / "work.db"))
            await work.init_db()
            api = console_api()
            api.components.backend_settings = settings_repo and BackendSettings(
                settings_repo, env_backend="claude", env_model_for_claude="", env_model_for_codex=""
            )
            auth = ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN))
            console = ConsoleServer(api, work, auth, port=0)
            return await stack.enter_async_context(console_http(console))

        yield start


async def test_a_saved_choice_is_returned_to_every_browser(repo, connect):
    first = await connect(repo)
    assert await (await first.get(URL, headers=AUTH)).json() == {"networks": None}
    saved = await first.post(URL, json={"networks": [LINKEDIN, X]}, headers=WRITE)
    assert saved.status == 200
    second = await connect(repo)
    assert await (await second.get(URL, headers=AUTH)).json() == {"networks": [LINKEDIN, X]}


async def test_clearing_every_network_is_a_choice_too(repo, connect):
    client = await connect(repo)
    await client.post(URL, json={"networks": [LINKEDIN]}, headers=WRITE)
    await client.post(URL, json={"networks": []}, headers=WRITE)
    assert await (await client.get(URL, headers=AUTH)).json() == {"networks": []}


@pytest.mark.parametrize(
    "networks",
    [
        None,
        "X",
        ["X"],
        [{**X, "name": ""}],
        [{**X, "name": "n" * 41}],
        [{**X, "on": "yes"}],
        [{**X, "language": "en ja"}],
        [{**X, "note": "x" * 201}],
        [{**X, "note": None}],
        [X, X],
        [{**X, "name": f"n{i}"} for i in range(51)],
    ],
)
async def test_malformed_choices_are_refused_and_change_nothing(repo, connect, networks):
    client = await connect(repo)
    await client.post(URL, json={"networks": [LINKEDIN]}, headers=WRITE)
    refused = await client.post(URL, json={"networks": networks}, headers=WRITE)
    assert refused.status == 400
    assert (await refused.json())["error"]
    assert await (await client.get(URL, headers=AUTH)).json() == {"networks": [LINKEDIN]}


async def test_unknown_fields_are_not_stored(repo, connect):
    client = await connect(repo)
    await client.post(URL, json={"networks": [{**X, "token": "secret"}]}, headers=WRITE)
    assert "secret" not in (await repo.get(SETTING_KEY) or "")


async def test_sign_in_and_the_csrf_header_are_required(repo, connect):
    client = await connect(repo)
    assert (await client.get(URL)).status == 401
    refused = await client.post(URL, json={"networks": [X]}, headers=AUTH)
    assert refused.status == 403
    assert await repo.get(SETTING_KEY) is None


async def test_without_a_store_the_browser_is_told(connect):
    client = await connect(None)
    assert (await client.get(URL, headers=AUTH)).status == 503
    assert (await client.post(URL, json={"networks": [X]}, headers=WRITE)).status == 503


async def test_an_unreadable_value_reads_as_never_saved(repo, connect):
    await repo.set(SETTING_KEY, "{broken")
    client = await connect(repo)
    assert await (await client.get(URL, headers=AUTH)).json() == {"networks": None}


async def test_a_store_failure_is_reported_without_details(connect):
    broken = MagicMock()
    broken.get = AsyncMock(side_effect=RuntimeError("/secret/path locked"))
    client = await connect(broken)
    response = await client.get(URL, headers=AUTH)
    assert response.status == 500
    assert "/secret/path" not in await response.text()
