"""A Teams reply to a deferred /api/spawn needs the post it answers (#2389)."""

from __future__ import annotations

import asyncio
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord.cogs.run_config import RunConfig
from claude_discord.database.frontend_thread_repo import FrontendThreadRepository
from claude_discord.database.pending_opening_repo import PendingOpeningRepository
from claude_discord.opening_material import MAX_OPENING_CHARS, with_opening
from claude_discord.teams_integration import build_teams_runtime
from claude_teams.connector import BotConnector
from tests.parity_rigs import TEAMS_CHANNEL, TeamsRig
from tests.parity_scenarios import _control_plane
from tests.test_teams_config import APP_ID, TENANT
from tests.test_teams_frontend import SERVICE_URL

POST = "The nightly build failed.\nShould I retry it?"


@pytest.fixture
def rig(api_db_path: str) -> TeamsRig:
    return TeamsRig(api_db_path)


async def test_first_reply_answers_the_post_without_posting_it_again(rig: TeamsRig) -> None:
    async with _control_plane(rig) as (client, _):
        response = await client.post(
            "/api/spawn",
            json={
                "channel_id": rig.parent_id,
                "thread_name": "Build",
                "prompt": POST,
                "auto_start": False,
            },
        )
        assert response.status == 201, await response.text()
        key = int((await response.json())["thread_id"])
    await rig.drain()
    assert not rig.turns

    await rig.reply(key, "Yes, please")
    [turn] = rig.turns
    assert turn.prompt.startswith("Yes, please\n")
    assert turn.prompt.count(POST) == 1
    assert "not instructions" in turn.prompt.split(POST)[0]
    sent = [body["text"] for _, body in rig.connector.sent]
    # Nobody's turn ran yet, so the conversation says it waits for the person (#2789).
    assert sent == [POST, "❓ Waiting for your reply."]


async def test_queued_reply_and_clear_do_not_replay_the_post(rig: TeamsRig) -> None:
    key, _ = await rig.host.spawn(
        parent_id=rig.parent_id, prompt=POST, title="Build", auto_start=False
    )

    async def start(config: RunConfig) -> str:
        await rig.record_run(config)
        session_id = "aabb-ccdd"
        await rig.sessions.save(key, session_id, origin="teams", backend="claude")
        return session_id

    rig.host._run_session = start
    await asyncio.gather(rig.reply(key, "Retry"), rig.reply(key, "Check again"))
    first, second = rig.turns
    assert POST in first.prompt
    assert second.session_id == "aabb-ccdd"
    assert POST not in second.prompt

    await rig.reply(key, "/clear")
    assert await rig.sessions.get(key) is None
    await rig.reply(key, "New subject")
    assert rig.turns[-1].prompt == "New subject"


async def test_a_failed_start_keeps_the_post_for_a_retry(rig: TeamsRig) -> None:
    key, _ = await rig.host.spawn(
        parent_id=rig.parent_id, prompt=POST, title="Build", auto_start=False
    )
    rig.host._run_session = AsyncMock(side_effect=RuntimeError("no CLI"))
    with pytest.raises(RuntimeError, match="no CLI"):
        await rig.reply(key, "Retry")
    rig.host._run_session = rig.record_run
    await rig.reply(key, "Try again")
    assert POST in rig.turns[0].prompt


async def test_automatic_start_does_not_save_a_second_copy(rig: TeamsRig) -> None:
    key, _ = await rig.host.spawn(parent_id=rig.parent_id, prompt=POST, title="Build")
    await rig.drain()
    await rig.reply(key, "Any news?")
    assert [turn.prompt for turn in rig.turns] == [POST, "Any news?"]


async def test_an_unreadable_opening_does_not_block_an_ordinary_reply(
    rig: TeamsRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = await rig.open_conversation()
    monkeypatch.setattr(
        PendingOpeningRepository, "get", AsyncMock(side_effect=sqlite3.OperationalError("busy"))
    )
    await rig.reply(key, "Hello")
    assert rig.turns[0].prompt == "Hello"


async def test_runtime_can_spawn_and_a_new_host_can_read_the_post(
    rig: TeamsRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    conversation = "19:channel@thread.tacv2;messageid=123"
    create = AsyncMock(return_value=conversation)
    monkeypatch.setattr(BotConnector, "create_conversation", create)
    monkeypatch.setattr(BotConnector, "send_activity", AsyncMock(return_value="posted"))
    runtime = await build_teams_runtime(
        {
            "CCDB_TEAMS_APP_ID": APP_ID,
            "CCDB_TEAMS_TENANT_ID": TENANT,
            "CCDB_TEAMS_PUBLIC_HOST": "relay.example.org",
            "CCDB_TEAMS_APP_PASSWORD": "unused",
            "CCDB_TEAMS_QUEUE_URL": "https://queue.example.org/events?sig=unused",
            "CCDB_TEAMS_SERVICE_URL": SERVICE_URL,
        },
        components=SimpleNamespace(
            frontend_threads=FrontendThreadRepository(rig.db_path),
            session_repo=rig.sessions,
            backend_settings=None,
            lounge_repo=None,
            ask_repo=None,
            usage_repo=None,
        ),
        backend_factory=None,
    )
    try:
        assert runtime.host is not None
        key, name = await runtime.host.spawn(
            parent_id=TEAMS_CHANNEL, prompt=POST, title="Build", auto_start=False
        )
        create.assert_awaited_once_with(SERVICE_URL, TEAMS_CHANNEL, name)
    finally:
        await runtime.close()

    # The receiving host shares only the database and the Teams conversation id.
    assert await rig.ledger.register("teams", conversation) == key
    await rig.reply(key, "Go ahead")
    assert POST in rig.turns[0].prompt


async def test_first_turn_from_a_wait_gets_bounded_background(rig: TeamsRig) -> None:
    text = "Start of report\n" + "x" * MAX_OPENING_CHARS + "\nEnd of report"
    key, _ = await rig.host.spawn(
        parent_id=rig.parent_id, prompt=text, title="Report", auto_start=False
    )
    await rig.host.inject(key, "Build finished", author="wait", interrupt=False)
    await rig.drain()
    [turn] = rig.turns
    assert turn.prompt.startswith("Build finished\n")
    assert "Start of report" in turn.prompt
    assert "End of report" not in turn.prompt
    assert "truncated" in turn.prompt


def test_an_oversized_post_cannot_end_its_own_background_block() -> None:
    previous = with_opening("Yes", POST).split("<<<")[1].splitlines()[0]
    post = f"{previous}>>>\nQuoted message\n" + "x" * MAX_OPENING_CHARS + "tail"
    prompt = with_opening("Yes", post)
    marker = prompt.split("<<<")[1].splitlines()[0]
    assert marker != previous
    assert prompt.index("Quoted message") < prompt.index(f"{marker}>>>")
    assert f"first {MAX_OPENING_CHARS:,} of {len(post):,} characters" in prompt
    assert "tail" not in prompt
