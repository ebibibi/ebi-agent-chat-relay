"""Done pressed while a turn runs also covers what that turn still says (#2140)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from itertools import count
from unittest.mock import AsyncMock

import pytest

from claude_code_core.frontend import Notice, NoticeLevel
from claude_discord.console import conversations as conversations_module
from claude_discord.console import work_repo as work_repo_module
from claude_discord.console.surface import apply_outcome
from claude_discord.thread_marker import OUTCOME_CANDIDATE, OUTCOME_ERROR, OUTCOME_WAITING
from claude_discord.timestamps import format_timestamp
from tests.console_sessions import AUTH, WRITE, settle, start_conversation
from tests.console_sessions import env as env

AfterDone = Callable[[object], Awaitable[None]]


@pytest.fixture(autouse=True)
def _ticking_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every stored timestamp is one second after the last, so order is never a tie."""
    # Recent, or the board would drop the finished item as old.
    moments = (datetime.now(UTC) - timedelta(hours=1) + timedelta(seconds=n) for n in count())

    def now() -> str:
        return format_timestamp(next(moments))

    monkeypatch.setattr(conversations_module, "now_timestamp", now)
    monkeypatch.setattr(work_repo_module, "now_timestamp", now)


async def _board_item(env, item_id: str) -> dict:
    board = await (await env.client.get("/console/api/board", headers=AUTH)).json()
    (item,) = [i for i in board["items"] if i["id"] == item_id]
    return item


async def _press_done(env, item_id: str) -> None:
    response = await env.client.post(f"/console/api/items/{item_id}/done", json={}, headers=WRITE)
    assert response.status == 200


async def _done_during_a_turn(env, after_done: AfterDone) -> str:
    """Press Done while a turn runs; *after_done* is what the turn still does."""
    item_id = await start_conversation(env)
    running, pressed = asyncio.Event(), asyncio.Event()
    original = env.host._run_session

    async def slow(config):
        env.host._run_session = original  # turns queued meanwhile run as usual
        running.set()
        await pressed.wait()
        await after_done(config.surface)
        return "s2"

    env.host._run_session = slow
    await env.client.post(
        f"/console/api/items/{item_id}/reply", json={"text": "finish it"}, headers=WRITE
    )
    async with asyncio.timeout(10):
        await running.wait()
    await _press_done(env, item_id)
    pressed.set()
    await settle(env.host)
    return item_id


async def _final_answer_and_warning(surface) -> None:
    await surface.send_text("All finished.")
    await surface.send_notice(Notice(level=NoticeLevel.WARNING, title="Vault", body="not saved"))


async def test_trailing_output_of_the_running_turn_keeps_done(env) -> None:
    item_id = await _done_during_a_turn(env, _final_answer_and_warning)

    assert (await _board_item(env, item_id))["bucket"] == "done"
    history = await env.conversations.history(int(item_id[1:]), 10)
    assert "not saved" in history[-1].content, "the warning stays readable"


async def test_the_agents_own_candidate_mark_does_not_reopen_it(env) -> None:
    async def propose(surface) -> None:
        await surface.send_text("All finished.")
        await apply_outcome(env.conversations, surface.thread_key, OUTCOME_CANDIDATE)

    item_id = await _done_during_a_turn(env, propose)
    assert (await _board_item(env, item_id))["bucket"] == "done"


@pytest.mark.parametrize("outcome", [OUTCOME_WAITING, OUTCOME_ERROR])
async def test_a_question_or_failure_after_done_still_surfaces(env, outcome: str) -> None:
    async def ask(surface) -> None:
        await surface.send_text("Delete the old copy too?")
        await apply_outcome(env.conversations, surface.thread_key, outcome)

    item_id = await _done_during_a_turn(env, ask)
    assert (await _board_item(env, item_id))["bucket"] == "me"


async def test_a_turn_that_crashes_after_done_still_surfaces(env) -> None:
    item_id = await _done_during_a_turn(env, AsyncMock(side_effect=RuntimeError("boom")))
    assert (await _board_item(env, item_id))["bucket"] == "me"


async def test_a_later_scheduled_turn_surfaces(env) -> None:
    item_id = await _done_during_a_turn(env, _final_answer_and_warning)

    await env.host.inject(int(item_id[1:]), "CI finished", author="wait", interrupt=False)
    await settle(env.host)

    assert (await _board_item(env, item_id))["bucket"] != "done"


async def test_a_later_notification_surfaces(env) -> None:
    item_id = await _done_during_a_turn(env, _final_answer_and_warning)

    await env.conversations.append(
        int(item_id[1:]), author="agent", is_bot=True, content="Morning report"
    )

    assert (await _board_item(env, item_id))["bucket"] != "done"


async def test_a_message_queued_behind_the_turn_surfaces_when_it_runs(env) -> None:
    async def relay_meanwhile(surface) -> None:
        await env.host.inject(surface.thread_key, "one more", author="wait", interrupt=False)
        await surface.send_text("All finished.")

    item_id = await _done_during_a_turn(env, relay_meanwhile)
    assert (await _board_item(env, item_id))["bucket"] != "done"


async def test_a_human_reply_during_the_turn_reopens_it(env) -> None:
    async def reply_meanwhile(surface) -> None:
        response = await env.client.post(
            f"/console/api/items/t{surface.thread_key}/reply",
            json={"text": "wait, one more thing"},
            headers=WRITE,
        )
        assert response.status == 202
        await surface.send_text("All finished.")

    item_id = await _done_during_a_turn(env, reply_meanwhile)
    assert (await _board_item(env, item_id))["bucket"] != "done"
