"""Cross-frontend ownership and race checks with real SQLite and fake endpoints."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord import discord_names, title_state
from claude_discord.console import auto_titles
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.thread_marker import set_outcome_thread_name
from tests.console_sessions import AUTH, WRITE, settle
from tests.console_sessions import env as env


@pytest.mark.parametrize(
    "headless,enabled,generated",
    [(True, True, "Plan"), (False, True, "Plan"), (True, False, "request"), (False, True, None)],
)
async def test_console_http(env, monkeypatch, headless, enabled, generated):
    api = env.console.api
    api.bot.auto_rename_threads = enabled
    if headless:
        api.bot.cogs = {}
    api.components = SimpleNamespace(
        backend_factory=SimpleNamespace(working_dir=None, claude_command="claude")
    )
    api.session_repo = env.host._session_repo
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "dummy")
    model = AsyncMock(return_value=generated)
    monkeypatch.setattr(auto_titles, "suggest_title", model)
    response = await env.client.post(
        "/console/api/items",
        json={
            "title": "request",
            "start": True,
            "auto_title": True,
            "note": "Read message.txt for the full user message and respond to it.",
        },
        headers=WRITE,
    )
    assert response.status == 201
    await settle(env.host)
    await asyncio.gather(*env.console._tasks)
    board = await (await env.client.get("/console/api/board", headers=AUTH)).json()
    assert board["items"][0]["title"] == (generated or "request")
    assert model.await_count == int(enabled)
    if enabled:
        assert model.await_args is not None
        assert model.await_args.args == ("request",)
        assert "DISCORD_BOT_TOKEN" not in model.await_args.kwargs["env"]
    else:
        assert (await response.json())["item"]["title"] == "request"


async def test_capture_edit_is_permanent_even_when_identical(env):
    work = env.console.work_repo
    capture = await work.create_capture({"title": "same", "auto_title": True})
    await work.update(capture.id, {"title": "same"})
    assert (await work.attach_thread(capture.id, 42)).title == "same"
    assert not await title_state.allowed(work.db_path, 42, "console", "same")


async def test_mid_generation_pin_and_marker(env):
    work = env.console.work_repo
    capture = await work.create_capture({"title": "start", "auto_title": True})
    await env.conversations.create(42, "start")
    await work.attach_thread(capture.id, 42)
    await env.conversations.mark(42, "waiting")
    await auto_titles.apply(work.db_path, 42, "start", "Next")
    assert (await env.conversations.get(42)).name == "❓ Next"
    await work.update("t42", {"title": "Next"})
    await auto_titles.apply(work.db_path, 42, "Next", "Wrong")
    assert (await env.conversations.get(42)).name == "❓ Next"
    assert (await work.get("t42")).title == "Next"


async def test_restart_and_concurrent_claim(tmp_path, monkeypatch):
    path = str(tmp_path / "state.db")
    await title_state.register(path, 42, "start")
    clock = SimpleNamespace(time=lambda: 1)
    monkeypatch.setattr(title_state, "time", clock)
    assert await title_state.claim(path, 42, "discord", "one") is None
    assert await title_state.claim(path, 42, "discord", "two") is None
    clock.time = lambda: 901
    results = await asyncio.gather(
        *(title_state.claim(path, 42, "discord", m) for m in ("three", "four"))
    )
    assert [r[:2] for r in results if r] == [("one", "two")]
    assert await title_state.claim(path, 42, "console", "other") is None


def discord_thread(path):
    fresh = SimpleNamespace(name="start", owner_id=7)

    async def apply(*, name):
        fresh.name = name
        return fresh

    fresh.edit = AsyncMock(side_effect=apply)
    bot = SimpleNamespace(
        title_database=path, user=SimpleNamespace(id=7), fetch_channel=AsyncMock(return_value=fresh)
    )
    return SimpleNamespace(id=42, _state=SimpleNamespace(_get_client=lambda: bot)), fresh


async def test_discord_manual_edit_during_generation_and_after_restart(tmp_path):
    path = str(tmp_path / "state.db")
    thread, fresh = discord_thread(path)
    await title_state.register(path, 42, "start")
    fresh.name = "hand-written"
    await discord_names.edit(thread, lambda _: "bad", automatic=True)
    fresh.edit.assert_not_awaited()
    assert not await title_state.allowed(path, 42, "discord", "start")
    await title_state.register(path, 42, "start")
    assert not await title_state.allowed(path, 42, "discord", "start")


async def test_discord_markers_share_budget(tmp_path):
    path = str(tmp_path / "state.db")
    thread, fresh = discord_thread(path)
    await title_state.register(path, 42, "start")
    await discord_names.edit(thread, lambda n: set_outcome_thread_name(n, "waiting"))
    await discord_names.edit(thread, lambda n: title_state.replacement(n, "Next"), automatic=True)
    await discord_names.edit(thread, lambda _: "too soon", automatic=True)
    assert fresh.name == "❓ Next"
    assert fresh.edit.await_count == 2
    await discord_names.observe(path, 42, "Manual")
    assert not await title_state.allowed(path, 42, "discord", "Next")


async def test_explicit_and_legacy_labels_stay_fixed(tmp_path):
    repo = WorkItemRepository(str(tmp_path / "old.db"))
    await repo.init_db()
    item = await repo.create_capture({"title": "Chosen"})
    overlay = await repo.attach_thread(item.id, 42)
    await repo.init_db()
    assert overlay.title == "Chosen"
    assert not await title_state.allowed(repo.db_path, 42, "console", "Chosen")
    assert await title_state.claim(repo.db_path, 42, "console", "another turn") is None


async def test_console_replies_retitle_only_after_both_thresholds(env, monkeypatch):
    api = env.console.api
    api.bot.auto_rename_threads = True
    api.bot.cogs = {}
    api.components = SimpleNamespace(
        backend_factory=SimpleNamespace(working_dir=None, claude_command="claude")
    )
    api.session_repo = env.host._session_repo
    monkeypatch.setattr(auto_titles, "suggest_title", AsyncMock(side_effect=FileNotFoundError))
    model = AsyncMock(return_value="New subject")
    monkeypatch.setattr(auto_titles, "suggest_retitle", model)
    clock = SimpleNamespace(time=lambda: 10)
    monkeypatch.setattr(title_state, "time", clock)
    response = await env.client.post(
        "/console/api/items",
        json={"title": "a" * 150, "auto_title": True, "start": True},
        headers=WRITE,
    )
    item = (await response.json())["item"]
    await settle(env.host)
    await asyncio.gather(*env.console._tasks)
    await env.conversations.mark(item["thread_id"], "waiting")
    for index, text in enumerate(["first", "second", "third"]):
        if index == 2:
            clock.time = lambda: 910
        reply = await env.client.post(
            f"/console/api/items/{item['id']}/reply", json={"text": text}, headers=WRITE
        )
        assert reply.status == 202
        await settle(env.host)
        await asyncio.gather(*env.console._tasks)
        assert model.await_count == int(index == 2)
    assert model.await_args is not None
    assert model.await_args.args == ("a" * 150, ("first", "second", "third"))
    assert (await env.conversations.get(item["thread_id"])).name == "New subject"


@pytest.mark.parametrize("prefix", ["✅", "❓", "🏁", "⚠️"])
def test_preserve_outcome_and_lineage(prefix):
    assert title_state.replacement(f"{prefix} 🤖K2 Old", "New") == f"{prefix} 🤖K2 New"


async def test_a_name_discord_trimmed_can_still_be_retitled(tmp_path):
    """The opening line is cut at a fixed length, and Discord trims the space left at the end."""
    from unittest.mock import MagicMock

    from claude_discord.cogs.claude_chat import ClaudeChatCog

    path = str(tmp_path / "state.db")
    cog = MagicMock(_titles=path, _suggest_name=AsyncMock())
    thread = SimpleNamespace(id=42, name="word " * 19 + "word")
    await ClaudeChatCog._background_rename_thread(cog, thread, "word " * 40)
    assert await title_state.allowed(path, 42, "discord", thread.name)


async def test_a_marker_survives_a_rate_limit_the_relay_did_not_count(tmp_path):
    """Discord can refuse an edit our own budget allowed, for example just after an upgrade."""
    path = str(tmp_path / "state.db")
    thread, fresh = discord_thread(path)
    await title_state.register(path, 42, "start")
    apply = fresh.edit.side_effect
    calls = 0

    async def flaky(*, name):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError
        return await apply(name=name)

    fresh.edit.side_effect = flaky
    await discord_names.edit(thread, lambda n: set_outcome_thread_name(n, "waiting"))
    assert fresh.name == "❓ start"


async def test_a_marker_gives_up_when_discord_never_answers(tmp_path, monkeypatch):
    path = str(tmp_path / "state.db")
    thread, fresh = discord_thread(path)
    fresh.edit.side_effect = TimeoutError
    monkeypatch.setattr(discord_names.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(discord_names, "reserve", AsyncMock(return_value=0))
    with pytest.raises(TimeoutError):
        await discord_names.edit(thread, lambda n: set_outcome_thread_name(n, "waiting"))
    assert fresh.edit.await_count == 3


async def test_a_failing_title_command_is_visible_in_the_log(caplog):
    from claude_discord.discord_ui.thread_renamer import suggest_title

    with caplog.at_level("WARNING"):
        assert await suggest_title("private words", claude_command="false") is None
        assert await suggest_title("private words", claude_command="/no/such/cli") is None
    assert len(caplog.records) == 2
    assert "private words" not in caplog.text
