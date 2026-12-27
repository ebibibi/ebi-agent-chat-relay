"""A turn is started anonymized, refused, or left alone as the policy decides (ADR-0056)."""

from __future__ import annotations

import asyncio
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from aiohttp.test_utils import TestClient, TestServer

from claude_discord import anonymize_link, anonymize_policy, live_runs
from claude_discord.cogs._run_helper import run_claude_with_config
from claude_discord.cogs.claude_chat import ClaudeChatCog
from claude_discord.cogs.run_config import RunConfig
from claude_discord.cogs.scheduler import SchedulerCog
from claude_discord.concurrency import SessionRegistry
from claude_discord.console.surface import _notice_text
from claude_discord.database.task_repo import TaskRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.turn_context import TurnContextTracker, build_turn_context
from tests.anonymize_helpers import FakeRelay
from tests.anonymize_helpers import no_relay as no_relay
from tests.anonymize_helpers import policy as policy
from tests.anonymize_helpers import relay as relay
from tests.test_run_helper import _completion_events, _config_runner, _thread
from tests.test_scheduler import _capture_run, _make_bot, _make_runner, _stub_new_thread


def turn(thread_id: int = 7, session_id: str | None = None, **extra):
    runner = _config_runner()
    launched: list[str] = []

    async def run(prompt, session_id=None):
        launched.append(prompt)
        for event in _completion_events("s-new"):
            yield event

    runner.run = run
    runner.clone.return_value = runner
    config = RunConfig(
        thread=_thread(thread_id, editable=True),
        runner=runner,
        prompt="Hello",
        session_id=session_id,
        **extra,
    )
    return config, launched


async def test_off_runs_as_before(policy, relay: FakeRelay) -> None:
    config, launched = turn()
    assert await run_claude_with_config(config) == "s-new"
    assert len(launched) == 1
    assert config.runner.anonymize is False
    assert await policy.repo.session("s-new") is None


async def test_on_is_passed_to_the_runner_and_remembered(policy, relay: FakeRelay) -> None:
    await policy.set_scope("Acme", True, "me")
    config, launched = turn()
    await run_claude_with_config(config)
    assert len(launched) == 1
    assert config.runner.anonymize is True
    assert config.runner.anonymize_namespace == "t7"
    # The next turn, a fork of the session, and a later change of the context stay on.
    await policy.set_scope("Acme", None, "me")
    assert (await policy.for_thread(7)).on
    assert (await policy.for_thread(8, session_id="s-new")).on


async def test_on_without_a_working_relay_sends_nothing_and_says_why(policy, relay) -> None:
    relay.working = False
    await policy.choose("t7", True, "me")
    sink = AsyncMock()
    config, launched = turn(result_sink=sink)
    assert await run_claude_with_config(config) is None
    assert launched == []
    assert "Stopped. Start it." in str(sink.await_args)
    assert config.thread.send.await_count == 1


async def test_on_without_an_installed_relay_sends_nothing(policy, no_relay) -> None:
    await policy.choose("t7", True, "me")
    config, launched = turn()
    await run_claude_with_config(config)
    assert launched == []


async def test_a_policy_that_cannot_be_read_sends_nothing(policy, relay, monkeypatch) -> None:
    monkeypatch.setattr(policy, "start_turn", AsyncMock(side_effect=OSError("disk")))
    config, launched = turn()
    await run_claude_with_config(config)
    assert launched == []


async def test_a_resumed_protected_session_is_on_in_a_new_conversation(policy, relay) -> None:
    await policy.note_session("s-old", "Acme")
    config, _launched = turn(thread_id=9, session_id="s-old")
    await run_claude_with_config(config)
    assert config.runner.anonymize is True
    assert config.runner.anonymize_namespace == "Acme"


async def test_the_same_conversation_on_another_backend_is_refused_if_it_cannot(
    policy, relay, monkeypatch
) -> None:
    await policy.choose("t7", True, "me")
    monkeypatch.setattr(
        "claude_discord.cogs._run_helper._backend_name_from_runner", lambda r: "codex"
    )
    config, launched = turn()
    await run_claude_with_config(config)
    assert launched == []


async def test_a_message_is_not_injected_into_a_turn_started_before_it_was_on(policy) -> None:
    runner = SimpleNamespace(inject_user_message=AsyncMock(return_value=True))
    for anonymized, delivered in ((False, False), (True, True)):
        run = live_runs.LiveRun(runner=runner, anonymized=anonymized)
        live_runs.register(7, run)
        try:
            await policy.choose("t7", True, "me")
            assert await live_runs.try_inject(7, "more") is delivered
        finally:
            live_runs.unregister(7, run)


async def test_other_conversations_do_not_see_a_protected_ones_text(policy) -> None:
    await policy.choose("t1", True, "me")
    registry = SessionRegistry()
    registry.register(1, "Contract of Hanako Sample", "/w/acme")
    registry.register(2, "Weekend plan", "/w/home")
    config = SimpleNamespace(
        surface=SimpleNamespace(thread_key=3),
        registry=registry,
        session_id=None,
        prompt="Hi",
        post_compact_rerun=False,
        runner=SimpleNamespace(working_dir=None),
        lounge_repo=SimpleNamespace(
            get_recent=AsyncMock(
                return_value=[
                    SimpleNamespace(
                        id=i, thread_id=i, label="x", message=text, posted_at="2026-01-01 10:00:00"
                    )
                    for i, text in ((1, "Working for Hanako Sample"), (2, "Tidying up"))
                ]
            )
        ),
    )
    text = await build_turn_context(config, tracker=TurnContextTracker())
    assert "Hanako" not in text
    assert "Weekend plan" in text and "Tidying up" in text
    assert "(anonymized session)" in text


async def test_the_link_reports_a_broken_check_as_unavailable(policy, relay, monkeypatch) -> None:
    monkeypatch.setattr(
        anonymize_link.privacy, "anonymization_availability", MagicMock(side_effect=OSError)
    )
    found = await anonymize_link.availability("claude")
    assert not found.ok and found.code == anonymize_link.CHECK_FAILED


async def test_without_a_policy_nothing_changes(tmp_path) -> None:
    assert anonymize_policy.current() is None
    config, launched = turn()
    await run_claude_with_config(config)
    assert len(launched) == 1
    await add_nothing()


async def add_nothing() -> None:
    await anonymize_policy.carry(1, 2)
    assert await anonymize_policy.hidden_from(1) == frozenset()
    assert not await anonymize_policy.item_on("t1")


async def test_a_scheduled_task_with_the_setting_starts_anonymized(policy, tmp_path) -> None:
    tasks = TaskRepository(str(tmp_path / "tasks.db"))
    await tasks.init_db()
    for name in ("protected", "plain"):
        await tasks.create(name=name, prompt="p", interval_seconds=60, channel_id=42)
    await policy.set_task("protected", True)
    for thread_id, name, on in ((900, "protected", True), (901, "plain", False)):
        bot = _make_bot()
        _stub_new_thread(bot, thread_id=thread_id)
        cog = SchedulerCog(bot, _make_runner(), repo=tasks)
        task = next(t for t in await tasks.get_all() if t["name"] == name)
        run = await _capture_run(cog._run_task(task))
        assert run.await_count == 1
        assert (await policy.for_thread(thread_id)).on is on


async def test_turned_on_while_waiting_for_a_slot(policy, relay, monkeypatch) -> None:
    slot, slots, after = MagicMock(pause_requested=False), MagicMock(), {}

    async def wait(config, _slots):
        await policy.choose("t7", True, "me")
        relay.working = after["working"]
        return slot

    monkeypatch.setattr("claude_discord.cogs._run_helper.get_session_slots", lambda: slots)
    monkeypatch.setattr("claude_discord.cogs._run_helper._acquire_slot", wait)
    for working, sent in ((True, 1), (False, 0)):
        relay.working, after["working"] = True, working
        slots.release.reset_mock()
        await policy.choose("t7", False, "me")
        config, launched = turn()
        await run_claude_with_config(config)
        assert len(launched) == sent
        slots.release.assert_called_once_with(slot)
        if sent:
            assert config.runner.anonymize is True


async def test_the_task_api_stores_the_setting_before_the_task_can_run(policy, tmp_path) -> None:
    tasks = TaskRepository(str(tmp_path / "tasks.db"))
    await tasks.init_db()
    seen: list[bool] = []
    create = tasks.create

    async def watching(**fields):
        seen.append(await policy.task_on(fields["name"]))
        return await create(**fields)

    tasks.create = watching  # type: ignore[method-assign]
    api = ApiServer(
        repo=MagicMock(),
        bot=MagicMock(),
        default_channel_id=1,
        host="127.0.0.1",
        port=0,
        task_repo=tasks,
    )
    body = {"name": "n", "prompt": "p", "interval_seconds": 60, "channel_id": 42}
    async with TestClient(TestServer(api.app)) as client:
        assert (await client.post("/api/tasks", json={**body, "anonymize": "yes"})).status == 400
        assert (await client.post("/api/tasks", json={**body, "anonymize": True})).status == 201
        assert seen == [True]
        # The name is taken: the existing task keeps its setting, a failed one leaves none.
        assert (await client.post("/api/tasks", json=body)).status == 409
        assert await policy.task_on("n")
        await create(**{**body, "name": "m"})
        response = await client.post("/api/tasks", json={**body, "name": "m", "anonymize": True})
        assert response.status == 409
        assert not await policy.task_on("m")
        # Two at once with one name: whichever is refused, the one created keeps its setting.
        same = {**body, "name": "t", "anonymize": True}
        both = [client.post("/api/tasks", json=same) for _ in range(2)]
        assert sorted(r.status for r in await asyncio.gather(*both)) == [201, 409]
        assert await policy.task_on("t")


async def test_another_conversation_turned_on_while_waiting_is_not_named(
    policy, relay, monkeypatch
) -> None:
    registry = SessionRegistry()
    registry.register(8, "Reply to Hanako Sato", "/w/other")
    slots = MagicMock()

    async def wait(config, _slots):
        assert registry.list_others(8), "a queued turn is already visible to the others"
        await policy.choose("t8", True, "me")
        return MagicMock(pause_requested=False)

    monkeypatch.setattr("claude_discord.cogs._run_helper.get_session_slots", lambda: slots)
    monkeypatch.setattr("claude_discord.cogs._run_helper._acquire_slot", wait)
    await policy.choose("t7", False, "me")
    config, launched = turn(registry=registry)
    await run_claude_with_config(config)
    assert len(launched) == 1
    assert "Hanako" not in launched[0]


async def test_a_new_title_is_decided_by_the_folder_the_conversation_runs_in() -> None:
    cog = MagicMock()
    cog.runner.working_dir = "/w/home"
    cog.repo.get = AsyncMock(return_value=SimpleNamespace(working_dir="/w/acme"))
    assert await ClaudeChatCog._title_folder(cog, 7) == "/w/acme"
    cog.repo.get.return_value = None
    assert await ClaudeChatCog._title_folder(cog, 7) == "/w/home"


async def test_a_refusal_is_stored_in_the_form_the_console_words(policy, relay) -> None:
    # The pattern is POSTED in console/static/anonymize.js.
    form = r"\*\*Anonymization\*\*\nNot started: [^\n]*\(code: ([a-z_]+)\)"
    stored: list[str] = []

    async def refused() -> str:
        config, launched = turn()
        config.surface.send_notice = AsyncMock(
            side_effect=lambda notice: stored.append(_notice_text(notice))
        )
        await run_claude_with_config(config)
        assert launched == []
        found = re.fullmatch(form, stored[-1])
        assert found, stored[-1]
        return found[1]

    await policy.choose("t7", True, "me")
    relay.working = False
    assert await refused() == "dependency_missing"
    policy.start_turn = AsyncMock(side_effect=OSError("locked"))
    assert await refused() == "undecided"
    assert len(stored) == 2
