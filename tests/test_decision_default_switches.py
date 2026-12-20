"""Decision defaults switched from the Console, beside or instead of the scope file (#1759).

The owner turns the safe scopes on and off on a screen: no file, no restart. The Console offers
a fixed catalog of reversible work only, a broken scope file still turns everything off, and a
Console switch wins over the file for its own key.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord import decision_default as dd
from claude_discord.backend_settings import BackendSettings
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.models import init_db
from claude_discord.database.settings_repo import SettingsRepository
from tests.console_http import console_http

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
URL = "/console/api/defaults/decision-defaults"


@pytest.fixture
async def repo(tmp_path, monkeypatch):
    monkeypatch.delenv(dd.ENV_FILE, raising=False)
    db = str(tmp_path / "sessions.db")
    await init_db(db)
    return SettingsRepository(db)


def _file(tmp_path, monkeypatch, data) -> None:
    path = tmp_path / "defaults.json"
    path.write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")
    monkeypatch.setenv(dd.ENV_FILE, str(path))


# -- the effective policy -----------------------------------------------------------------


def test_catalog_holds_only_reversible_scopes():
    assert set(dd.CATALOG) == {"drafts", "readonly_checks"}
    for key in dd.CATALOG:
        assert dd.forbidden_word(key) is None


async def test_new_install_is_off(repo):
    assert await dd.resolve_policy(repo) is None
    assert await dd.resolve_policy(None) is None
    state = await dd.status(repo)
    assert state["enabled"] is False
    assert [(s["key"], s["enabled"], s["source"]) for s in state["scopes"]] == [
        ("drafts", False, "default"),
        ("readonly_checks", False, "default"),
    ]


async def test_console_switch_turns_a_scope_on_without_a_file(repo):
    await dd.set_switch(repo, "drafts", True)
    policy = await dd.resolve_policy(repo)
    assert policy is not None
    assert policy.scopes == {"drafts": dd.CATALOG["drafts"]}


async def test_console_cannot_switch_a_scope_outside_the_catalog(repo):
    for key in ("send_mail", "publish", "repo_pr", "anything"):
        with pytest.raises(ValueError):
            await dd.set_switch(repo, key, True)
    # Even a value written straight into the table is not read for an unknown key.
    await repo.set(dd.SETTING_PREFIX + "publish", "on")
    assert await dd.resolve_policy(repo) is None


async def test_file_scopes_keep_working(repo, tmp_path, monkeypatch):
    _file(
        tmp_path,
        monkeypatch,
        {"scopes": {"drafts": {"label": "下書きだけ"}, "repo_pr": {"label": "PRまで"}}},
    )
    policy = await dd.resolve_policy(repo)
    assert policy is not None
    assert policy.scopes == {"drafts": "下書きだけ", "repo_pr": "PRまで"}
    rows = {s["key"]: s for s in (await dd.status(repo))["scopes"]}
    assert rows["drafts"]["source"] == "file" and rows["drafts"]["label"] == "下書きだけ"
    assert rows["repo_pr"]["switchable"] is False and rows["repo_pr"]["enabled"] is True
    assert rows["readonly_checks"]["enabled"] is False


async def test_console_switch_wins_over_the_file_for_its_key(repo, tmp_path, monkeypatch):
    _file(
        tmp_path,
        monkeypatch,
        {"scopes": {"drafts": {"label": "下書きだけ"}, "repo_pr": {"label": "PRまで"}}},
    )
    await dd.set_switch(repo, "drafts", False)
    await dd.set_switch(repo, "readonly_checks", True)
    policy = await dd.resolve_policy(repo)
    assert policy is not None
    assert policy.scopes == {"repo_pr": "PRまで", "readonly_checks": dd.CATALOG["readonly_checks"]}
    # "default" hands the key back to the file.
    await dd.set_switch(repo, "drafts", None)
    policy = await dd.resolve_policy(repo)
    assert policy is not None and policy.scopes["drafts"] == "下書きだけ"


@pytest.mark.parametrize(
    "content", ["{not json", json.dumps({"scopes": {"send_mail": {"label": "x"}}})]
)
async def test_a_broken_file_turns_console_switches_off_too(repo, tmp_path, monkeypatch, content):
    await dd.set_switch(repo, "drafts", True)
    _file(tmp_path, monkeypatch, content)
    assert await dd.resolve_policy(repo) is None
    state = await dd.status(repo)
    assert state["enabled"] is False
    assert state["file"]["configured"] is True and state["file"]["error"]
    assert all(not s["enabled"] for s in state["scopes"])


async def test_an_unreadable_switch_is_off_even_over_the_file(tmp_path, monkeypatch):
    _file(tmp_path, monkeypatch, {"scopes": {"drafts": {"label": "下書き"}}})
    broken = MagicMock()
    broken.get = AsyncMock(side_effect=RuntimeError("db locked"))
    assert await dd.resolve_policy(broken) is None


# -- the Console route ------------------------------------------------------------------


@pytest.fixture
async def client(repo, tmp_path):
    work = WorkItemRepository(repo.db_path)
    await work.init_db()
    api = MagicMock()
    api.default_channel_id = None
    api.session_repo = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    api.components.backend_settings = BackendSettings(
        repo, env_backend="claude", env_model_for_claude="", env_model_for_codex=""
    )
    console = ConsoleServer(api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    async with console_http(console) as c:
        yield c


async def test_route_needs_auth_and_csrf(client):
    assert (await client.get(URL)).status == 401
    assert (await client.post(URL, json={"scope": "drafts", "mode": "on"})).status == 401
    res = await client.post(URL, json={"scope": "drafts", "mode": "on"}, headers=AUTH)
    assert res.status == 403


async def test_route_switches_a_scope(client, repo):
    data = await (await client.get(URL, headers=AUTH)).json()
    assert data["enabled"] is False and data["store"] is True
    res = await client.post(URL, json={"scope": "drafts", "mode": "on"}, headers=WRITE)
    assert res.status == 200
    data = await res.json()
    assert data["enabled"] is True
    assert {s["key"]: s["enabled"] for s in data["scopes"]} == {
        "drafts": True,
        "readonly_checks": False,
    }
    assert await repo.get(dd.SETTING_PREFIX + "drafts") == "on"
    res = await client.post(URL, json={"scope": "drafts", "mode": "off"}, headers=WRITE)
    assert (await res.json())["enabled"] is False


@pytest.mark.parametrize(
    "body",
    [
        {"scope": "send_mail", "mode": "on"},
        {"scope": "publish", "mode": "on"},
        {"scope": "repo_pr", "mode": "on"},
        {"scope": "drafts", "mode": "maybe"},
        {"scope": "drafts"},
        {"mode": "on"},
        ["drafts"],
    ],
)
async def test_route_refuses_anything_outside_the_catalog(client, repo, body):
    res = await client.post(URL, json=body, headers=WRITE)
    assert res.status == 400
    assert await dd.resolve_policy(repo) is None


# -- what agents may send follows the Console switch ------------------------------------


async def test_mark_request_follows_the_console_switch(repo):
    from aiohttp import web

    from claude_discord.ext.decision_api import read_mark_request
    from claude_discord.thread_marker import OUTCOME_WAITING
    from tests.test_decision_default import _body

    async def handler(request: web.Request) -> web.Response:
        spec = (await read_mark_request(request, OUTCOME_WAITING, repo)).spec
        assert spec is not None
        if spec.if_no_answer is None:
            return web.json_response({"if_no_answer": None})
        return web.json_response({"if_no_answer": spec.if_no_answer.as_dict()})

    app = web.Application()
    app.router.add_post("/mark", handler)
    async with TestClient(TestServer(app)) as c:
        # Off: the card is kept, without the default it may not carry (#1946).
        off = await c.post("/mark", json=_body())
        assert (await off.json())["if_no_answer"] is None
        await dd.set_switch(repo, "drafts", True)
        res = await c.post("/mark", json=_body())
        assert res.status == 200
        assert (await res.json())["if_no_answer"]["scope"] == "drafts"
