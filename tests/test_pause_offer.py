"""The relay asks whether to pause a recurring task that keeps failing (#2861)."""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from claude_discord.cogs.scheduler import SchedulerCog
from claude_discord.database.decision_repo import DecisionRequestRepository
from claude_discord.database.models import init_db
from claude_discord.database.task_repo import TaskRepository
from claude_discord.pause_offer import (
    KEEP,
    PAUSE,
    PAUSE_ORIGIN,
    QUIET_SECONDS,
    PauseOffers,
    failing_runs,
    pause_spec,
    task_of,
)

RUN = "claude_discord.cogs.scheduler.run_claude_with_config"


@pytest.fixture
async def tasks(tmp_path):
    repo = TaskRepository(str(tmp_path / "tasks.db"))
    await repo.init_db()
    return repo


@pytest.fixture
async def decisions(tmp_path):
    path = str(tmp_path / "sessions.db")
    await init_db(path)
    return DecisionRequestRepository(path)


@pytest.fixture
def offers(tasks, decisions):
    return PauseOffers(tasks, decisions, lang="en")


async def add(tasks, name="Digest", **fields) -> int:
    return await tasks.create(
        name=name, **{"prompt": "Sum up", "interval_seconds": 3600, "channel_id": 1, **fields}
    )


async def run(tasks, offers, task_id, status="failed", thread=77, error="no such model") -> int:
    """One finished run, as the scheduler records and reports it."""
    run_id = await tasks.runs.start(await tasks.get(task_id), "schedule")
    if thread:
        await tasks.runs.set_thread(run_id, thread)
    await tasks.runs.finish(run_id, status, error=error if status == "failed" else None)
    await offers.after_run(task_id, status)
    return run_id


async def fail(tasks, offers, task_id, times=3, **kw) -> None:
    for _ in range(times):
        await run(tasks, offers, task_id, **kw)


async def test_the_third_failure_in_a_row_asks_once(tasks, decisions, offers):
    task_id = await add(tasks)
    await fail(tasks, offers, task_id, 2)
    assert await decisions.list_open() == []
    await run(tasks, offers, task_id, thread=78)
    [card] = await decisions.list_open()
    assert (card.origin, card.thread_id, task_of(card.key)) == (PAUSE_ORIGIN, 78, task_id)
    await fail(tasks, offers, task_id, 5)
    assert [c.id for c in await decisions.list_open()] == [card.id]
    assert (await tasks.get(task_id))["enabled"], "asking never pauses"


async def test_the_card_says_what_fails_and_why(tasks, decisions, offers):
    task_id = await add(tasks, prompt="Sum up the new issues")
    for thread, error in ((1, "first reason"), (0, None), (3, "third reason")):
        await run(tasks, offers, task_id, thread=thread, error=error)
    [card] = await decisions.list_open()
    assert "Digest" in card.title and "Sum up the new issues" in card.context
    lines = card.detail["materials"].splitlines()
    assert len(lines) == 3
    assert "third reason" in lines[0] and "/#focus/t3" in lines[0]
    assert "no reason recorded" in lines[1] and "focus" not in lines[1]
    assert "first reason" in lines[2] and "/#focus/t1" in lines[2]


@pytest.mark.parametrize("status", ["success", "waiting"])
async def test_a_run_that_works_starts_the_count_again(tasks, decisions, offers, status):
    task_id = await add(tasks)
    await fail(tasks, offers, task_id, 2)
    await run(tasks, offers, task_id, status)
    await fail(tasks, offers, task_id, 2)
    assert await decisions.list_open() == []


@pytest.mark.parametrize("status", ["interrupted", "cancelled"])
async def test_a_run_cut_off_or_stopped_says_nothing_about_the_task(
    tasks, decisions, offers, status
):
    task_id = await add(tasks)
    await fail(tasks, offers, task_id, 2)
    await run(tasks, offers, task_id, status)
    assert await decisions.list_open() == []
    await run(tasks, offers, task_id)
    assert len(await decisions.list_open()) == 1


async def test_a_task_that_recovers_takes_only_its_own_card_back(tasks, decisions, offers):
    first, second = await add(tasks), await add(tasks, "Other")
    await fail(tasks, offers, first, thread=1)
    await fail(tasks, offers, second, thread=2)
    await run(tasks, offers, first, "success")
    assert [task_of(c.key) for c in await decisions.list_open()] == [second]


@pytest.mark.parametrize("fields", [{"one_shot": True}, {"enabled": False}, {"thread": 0}])
async def test_nothing_is_asked_about_other_tasks(tasks, decisions, offers, fields):
    """One-time work, a paused task, and a task whose runs never opened a conversation."""
    task_id = await add(tasks, one_shot=fields.get("one_shot", False))
    if fields.get("enabled") is False:
        await tasks.set_enabled(task_id, enabled=False)
    await fail(tasks, offers, task_id, thread=fields.get("thread", 77))
    assert await decisions.list_open() == []


async def test_a_deleted_task_is_not_asked_about(tasks, decisions, offers):
    task_id = await add(tasks)
    await fail(tasks, offers, task_id, 2)
    await tasks.delete(task_id)
    await offers.after_run(task_id, "failed")
    assert await decisions.list_open() == []


async def test_pause_turns_the_task_off_and_a_new_start_counts_from_zero(tasks, decisions, offers):
    task_id = await add(tasks)
    await fail(tasks, offers, task_id)
    [card] = await decisions.list_open()
    await offers.answer(card, PAUSE)
    assert not (await tasks.get(task_id))["enabled"]
    await decisions.close(card.thread_id, reason="answered", request_id=card.id)
    await tasks.set_enabled(task_id, enabled=True)
    await fail(tasks, offers, task_id, 2)
    assert await decisions.list_open() == []
    await run(tasks, offers, task_id)
    assert len(await decisions.list_open()) == 1


async def test_keep_running_is_quiet_for_a_while_then_asks_again(tasks, decisions, offers):
    task_id = await add(tasks)
    await fail(tasks, offers, task_id)
    [card] = await decisions.list_open()
    await offers.answer(card, KEEP)
    await decisions.close(card.thread_id, reason="answered", request_id=card.id)
    assert (await tasks.get(task_id))["enabled"]
    await fail(tasks, offers, task_id, 4)
    assert await decisions.list_open() == []
    later = time.time() + QUIET_SECONDS + 1
    with patch("claude_discord.pause_offer.time.time", return_value=later):
        await run(tasks, offers, task_id)
    assert len(await decisions.list_open()) == 1


async def test_an_old_unanswered_card_is_replaced_not_doubled(tasks, decisions, offers):
    task_id = await add(tasks)
    await fail(tasks, offers, task_id, thread=1)
    later = time.time() + QUIET_SECONDS + 1
    with patch("claude_discord.pause_offer.time.time", return_value=later):
        await fail(tasks, offers, task_id, thread=2)
    assert [c.thread_id for c in await decisions.list_open()] == [2]


def _cog(tasks, offers) -> SchedulerCog:
    surface = MagicMock(thread_key=77, frontend="console", send_notice=AsyncMock())
    frontend = MagicMock(create_surface=AsyncMock(return_value=surface))
    runner = MagicMock()
    runner.clone.return_value = runner
    return SchedulerCog(MagicMock(), runner, repo=tasks, frontend=frontend, pause_offers=offers)


async def _run_times(cog, tasks, task_id, times) -> None:
    for _ in range(times):
        await tasks.update_next_run(task_id, interval_seconds=-10)
        await SchedulerCog._master_loop.coro(cog)
        await asyncio.gather(*cog._run_tasks, return_exceptions=True)
        await cog._marker_task


async def test_the_scheduler_asks_after_real_runs(tasks, decisions, offers):
    task_id = await add(tasks)
    with patch(RUN, side_effect=RuntimeError("backend is gone")):
        await _run_times(_cog(tasks, offers), tasks, task_id, 3)
    [card] = await decisions.list_open()
    assert "backend is gone" in card.detail["materials"]


async def test_a_question_that_cannot_be_stored_does_not_harm_the_runs(tasks, offers):
    task_id = await add(tasks)
    with (
        patch(RUN, side_effect=RuntimeError("x")),
        patch.object(offers, "after_run", side_effect=OSError("disk")),
    ):
        await _run_times(_cog(tasks, offers), tasks, task_id, 3)
    assert [r["status"] for r in await tasks.runs.recent(limit=9)] == ["failed"] * 3


@pytest.mark.parametrize("lang", ["en", "ja"])
def test_a_long_task_still_fits_the_card(lang):
    runs = [
        {"id": i, "status": "failed", "thread_id": 5, "started_at": 1.0, "error": "e" * 500}
        for i in (3, 2, 1)
    ]
    assert failing_runs(runs) == runs
    spec = pause_spec({"id": 1, "name": "長" * 300, "prompt": "文 {x}\n" * 9_000}, runs, lang)
    assert len(spec.title) <= 80 and len(spec.context) <= 180
    assert all(len(o.label) <= 24 and len(o.effect) <= 100 for o in spec.options)
    assert all(len(part) <= 4_000 for part in spec.detail.values())


def test_a_foreign_key_names_no_task():
    assert task_of("pause-task:x") is None and task_of("day") is None
