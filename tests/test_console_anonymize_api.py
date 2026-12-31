"""The Console routes for anonymization, and what sending does with the choice (ADR-0056)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord import anonymize_policy
from claude_discord.commands import CONSOLE, CommandContext, default_registry
from tests.anonymize_helpers import add_session, make_policy
from tests.anonymize_helpers import no_relay as no_relay
from tests.anonymize_helpers import relay as relay
from tests.console_sessions import AUTH, WRITE, backend_settings, settle
from tests.console_sessions import env as env

API = "/console/api"


@pytest.fixture
async def on_env(env, monkeypatch):
    """The Console with a policy and a Workspace that has Acme, Acme/Site and Home."""
    env.policy = await make_policy(env.console.work_repo._db_path)
    anonymize_policy.configure(env.policy)
    env.console.api.components = SimpleNamespace(backend_settings=backend_settings())
    known = {"Acme", "Acme/Site", "Home"}

    def entry(path):
        from claude_discord.console.workspace import WorkspaceError

        if path not in known:
            raise WorkspaceError("unknown context or project")
        return {"path": path}

    monkeypatch.setattr(type(env.console.workspace), "entry", lambda self, path: entry(path))
    return env


async def send(env, method: str, path: str, body=None, status: int = 200, headers=WRITE):
    response = await env.client.request(method, API + path, json=body, headers=headers)
    assert response.status == status, await response.text()
    return await response.json()


async def test_a_deployment_without_a_policy_says_so(env) -> None:
    assert await send(env, "GET", "/anonymize", headers=AUTH) == {"available": False}
    await send(env, "GET", "/anonymize/preview", status=404, headers=AUTH)


async def test_the_choices_are_read_and_changed(on_env, relay) -> None:
    first = await send(on_env, "GET", "/anonymize", headers=AUTH)
    assert first["available"] and not first["default"] and first["scopes"] == {}
    await send(on_env, "PATCH", "/anonymize", {"path": "Acme", "value": "on"})
    changed = await send(on_env, "PATCH", "/anonymize", {"path": "Acme/Site", "value": "off"})
    assert changed["scopes"] == {"Acme": True, "Acme/Site": False}
    changed = await send(on_env, "PATCH", "/anonymize", {"path": "Acme/Site", "value": "inherit"})
    assert changed["scopes"] == {"Acme": True}
    preview = await send(on_env, "GET", "/anonymize/preview?path=Acme/Site", headers=AUTH)
    assert (preview["on"], preview["source"], preview["path"]) == (True, "scope", "Acme")
    assert preview["relay"]["ok"]
    preview = await send(on_env, "GET", "/anonymize/preview", headers=AUTH)
    assert (preview["on"], preview["source"]) == (True, "unplaced")
    assert (await send(on_env, "PATCH", "/anonymize", {"unplaced": "default"}))[
        "unplaced"
    ] == "default"
    assert (await send(on_env, "PATCH", "/anonymize", {"default": True}))["default"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"default": "yes"},
        {"unplaced": "maybe"},
        {"path": "Acme", "value": "perhaps"},
        {"path": "Nowhere", "value": "on"},
        {"path": "../x", "value": "on"},
        {"path": "Acme", "value": "on", "default": True},
        {"path": "Acme", "value": ["on"]},
    ],
)
async def test_a_bad_change_is_refused(on_env, relay, body) -> None:
    await send(on_env, "PATCH", "/anonymize", body, status=400)
    assert not await on_env.policy.in_use()


async def test_changes_need_the_csrf_header_and_a_sign_in(on_env, relay) -> None:
    body = {"default": True}
    await send(on_env, "PATCH", "/anonymize", body, status=403, headers=AUTH)
    await send(on_env, "PATCH", "/anonymize", body, status=401, headers={})
    await send(on_env, "POST", "/anonymize/items/t1", {"value": "off"}, status=403, headers=AUTH)


async def test_a_conversation_started_in_a_protected_context_is_on(on_env, relay) -> None:
    await on_env.policy.set_scope("Acme", True, "me")
    body = {"title": "Plan", "start": True}
    item = (await send(on_env, "POST", "/items", body, status=201))["item"]
    await settle(on_env.host)
    shown = await send(on_env, "GET", f"/anonymize/items/{item['id']}", headers=AUTH)
    assert (shown["on"], shown["source"]) == (True, "unplaced")
    state = await send(on_env, "GET", "/anonymize", headers=AUTH)
    assert state["threads"] == [str(item["thread_id"])]


async def test_the_choice_sent_with_a_capture_wins(on_env, relay) -> None:
    body = {"title": "Plan", "start": True, "anonymize": True}
    item = (await send(on_env, "POST", "/items", body, status=201))["item"]
    decision = await on_env.policy.for_item(item["id"])
    assert (decision.on, decision.source) == (True, "person")
    await on_env.policy.set_default(True)
    body["anonymize"] = False
    item = (await send(on_env, "POST", "/items", body, status=201))["item"]
    assert not (await on_env.policy.for_item(item["id"])).on
    await send(on_env, "POST", "/items", {"title": "x", "anonymize": "no"}, status=400)
    await settle(on_env.host)


async def test_nothing_starts_while_it_cannot_run_and_the_text_is_kept(on_env, no_relay) -> None:
    await on_env.policy.set_scope("Acme", True, "me")
    created = await send(on_env, "POST", "/items", {"title": "Plan", "start": True}, status=201)
    assert "anonymization is on" in created["start_error"]
    assert created["item"]["thread_id"] is None
    assert on_env.runs == []


async def test_a_reply_is_refused_while_it_cannot_run(on_env, relay) -> None:
    item = (await send(on_env, "POST", "/items", {"title": "Plan", "start": True}, status=201))[
        "item"
    ]
    await settle(on_env.host)
    ran = len(on_env.runs)
    await send(on_env, "POST", f"/anonymize/items/{item['id']}", {"value": "on"})
    relay.working = False
    answer = await send(on_env, "POST", f"/items/{item['id']}/reply", {"text": "And?"}, status=409)
    assert "Stopped. Start it." in answer["error"]
    assert len(on_env.runs) == ran
    await send(on_env, "POST", f"/anonymize/items/{item['id']}", {"value": "off"})
    await send(on_env, "POST", f"/items/{item['id']}/reply", {"text": "And?"}, status=202)
    await settle(on_env.host)
    assert len(on_env.runs) == ran + 1


async def test_a_bad_item_change_is_refused(on_env, relay) -> None:
    await send(on_env, "POST", "/anonymize/items/t1", {"value": "maybe"}, status=400)
    await send(on_env, "GET", "/anonymize/items/a%20b", status=400, headers=AUTH)


async def test_a_spawned_child_follows_its_parent(on_env, relay) -> None:
    await on_env.policy.choose("t41", True, "me")
    on_env.host._settings.pin_thread = AsyncMock()
    child = await on_env.host.spawn(
        prompt="Check", title="Child", parent_thread_id=41, ai=("claude", None, None)
    )
    assert (await on_env.policy.for_thread(child)).on
    await settle(on_env.host)


async def test_the_command_shows_and_changes_the_value(on_env, relay) -> None:
    registry = default_registry()
    spec = registry.get("anonymize")
    ctx = CommandContext(
        frontend=CONSOLE, thread_key=7, actor_id="1", services=SimpleNamespace(), authorized=True
    )
    assert "**off** (the global default)" in (await registry.run(spec, ctx, "")).text
    assert "**on** (chosen for this conversation)" in (await registry.run(spec, ctx, "on")).text
    assert "sent as it is" in (await registry.run(spec, ctx, "off")).text
    assert not (await registry.run(spec, ctx, "maybe")).ok
    anonymize_policy.configure(None)
    assert not (await registry.run(spec, ctx, "")).ok


async def test_the_check_looks_at_the_folder_the_conversation_runs_in(on_env, relay) -> None:
    on_env.console.api.components.backend_factory = SimpleNamespace(working_dir="/w/default")
    await send(on_env, "GET", "/anonymize/preview", headers=AUTH)
    assert relay.folders == ["/w/default"]
    await add_session(on_env.console.work_repo._db_path, 7, "s-7", "/w/acme")
    await send(on_env, "GET", "/anonymize/items/t7", headers=AUTH)
    await send(on_env, "POST", "/anonymize/items/t7", {"value": "on"})
    assert relay.folders[1:] == ["/w/acme", "/w/acme"]


async def test_title_suggestion_uses_the_captures_anonymization_choice(on_env, relay, monkeypatch):
    from claude_discord.console import auto_titles

    api = on_env.console.api
    api.bot.auto_rename_threads = True
    api.components.backend_factory = SimpleNamespace(working_dir=None, claude_command="claude")
    api.session_repo = on_env.host._session_repo
    choices = []

    async def suggestion(text, **kwargs):
        choices.append((await anonymize_policy.own_call()).on)
        return None

    monkeypatch.setattr(auto_titles, "suggest_title", suggestion)
    await send(
        on_env,
        "POST",
        "/items",
        {"title": "Plan", "start": True, "anonymize": True, "auto_title": True},
        status=201,
    )
    await settle(on_env.host)
    await asyncio.gather(*on_env.console._tasks)
    assert choices == [True]


async def test_local_dictionary_and_sent(on_env, relay, monkeypatch, tmp_path):
    from claude_code_core.privacy.rules import AnonymizationRules
    from claude_code_core.privacy.sent import remember
    from claude_code_core.privacy.session_config import SessionConfig

    monkeypatch.setenv("CCDB_ANONYMIZE_STATE_DIR", str(tmp_path))
    body = {"path": "Acme", "name": "Nightjar", "category": "org"}
    route = "/anonymize/dictionary"
    await send(
        on_env, "POST", route, body, headers={**WRITE, "X-Forwarded-For": "192.0.2.1"}, status=403
    )
    await send(on_env, "POST", route, body)
    path = SessionConfig.from_env().namespace_dir("Acme") / "rules.json"
    assert AnonymizationRules.load(path).matchers[0].literal == "Nightjar"
    await send(on_env, "POST", route, body, status=400)
    await on_env.policy.protect(123, "parent")
    remember("123", b'{"text":"org-001"}')
    url = "/anonymize/sent/t123"
    assert (await send(on_env, "GET", url, headers=AUTH))["body"] == '{"text":"org-001"}'
    await send(on_env, "GET", url, headers={**AUTH, "Forwarded": "for=proxy"}, status=403)
