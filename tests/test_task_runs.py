"""Scheduled tasks keep a record of each run, and a one-time task runs once (#2751)."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from claude_discord.cogs.run_config import RunReport
from claude_discord.cogs.scheduler import SchedulerCog, run_status
from claude_discord.database import task_run_repo
from claude_discord.database.task_repo import TaskRepository
from claude_discord.schedule_rules import parse_rule

RUN = "claude_discord.cogs.scheduler.run_claude_with_config"


@pytest.fixture
async def repo(tmp_path):
    tasks = TaskRepository(str(tmp_path / "tasks.db"))
    await tasks.init_db()
    return tasks


@pytest.fixture
def cog(repo):
    surface = MagicMock(thread_key=77, frontend="discord", send_notice=AsyncMock())
    frontend = MagicMock()
    frontend.create_surface = AsyncMock(return_value=surface)
    frontend.resolve_surface = AsyncMock(return_value=surface)
    runner = MagicMock()
    runner.clone.return_value = runner
    return SchedulerCog(MagicMock(), runner, repo=repo, frontend=frontend)


async def add(repo, **fields) -> int:
    return await repo.create(
        **{"name": "Digest", "prompt": "go", "interval_seconds": 3600, "channel_id": 1, **fields}
    )


async def tick(cog) -> None:
    """One pass of the master loop, until the runs it started have ended."""
    await SchedulerCog._master_loop.coro(cog)
    while cog._run_tasks:
        await asyncio.gather(*cog._run_tasks, return_exceptions=True)
    await cog._marker_task


def finishing(**report):
    async def run(config):
        for field, value in {"completed": True, **report}.items():
            setattr(config.report, field, value)

    return run


@pytest.mark.parametrize(
    ("report", "status"),
    [
        (RunReport(completed=True), "success"),
        (RunReport(completed=True, error="429"), "failed"),
        (RunReport(completed=True, interrupted=True), "cancelled"),
        (RunReport(asked=True), "waiting"),
        # The runner never said how it ended: that is not a success.
        (RunReport(), "failed"),
    ],
)
def test_the_status_never_guesses_success(report, status):
    assert run_status(report)[0] == status


async def test_a_run_is_recorded_with_its_conversation_and_answer(cog, repo):
    task = await add(repo)
    with patch(RUN, finishing(text="Two  new\nitems")):
        await tick(cog)
    [run] = await repo.runs.recent(limit=5)
    assert (run["task_id"], run["task_name"], run["trigger"]) == (task, "Digest", "schedule")
    assert (run["status"], run["thread_id"], run["summary"]) == ("success", 77, "Two new items")
    assert run["finished_at"] >= run["started_at"]


@pytest.mark.parametrize("failure", ["raises", "no conversation"])
async def test_a_failed_one_time_task_does_not_run_again(cog, repo, failure):
    task = await add(repo, one_shot=True)
    if failure == "no conversation":
        cog.frontend.create_surface.side_effect = LookupError("gone")
    with patch(RUN, side_effect=RuntimeError("no such folder")) as started:
        await tick(cog)
        await repo._db_execute("UPDATE scheduled_tasks SET next_run_at = 0")
        await tick(cog)
    assert started.call_count == (1 if failure == "raises" else 0)
    row = await repo.get(task)
    assert not row["enabled"]
    assert row["last_run_at"] is not None
    [run] = await repo.runs.recent(limit=5)
    assert run["status"] == "failed"
    assert ("no such folder" if failure == "raises" else "Could not open") in run["error"]


async def test_a_recurring_task_runs_again_after_a_failure(cog, repo):
    task = await add(repo)
    with patch(RUN, side_effect=RuntimeError("offline")):
        await tick(cog)
    row = await repo.get(task)
    assert row["enabled"]
    assert row["next_run_at"] > time.time()


async def test_a_run_cut_off_by_a_restart_is_shown_as_interrupted(cog, repo):
    await add(repo, one_shot=True)
    with patch(RUN, side_effect=asyncio.CancelledError):
        await tick(cog)
    assert (await repo.runs.recent(limit=1))[0]["status"] == "interrupted"

    # A crash leaves the row "running"; the next start settles it.
    await repo.runs.start({"id": 9, "name": "Crashed"}, "schedule")
    with patch.object(SchedulerCog, "_master_loop"):
        await cog.cog_load()
    assert [r["status"] for r in await repo.runs.recent(limit=5)] == ["interrupted"] * 2


async def test_a_history_that_cannot_be_written_does_not_stop_the_work(cog, repo):
    await add(repo)
    repo.runs.start = AsyncMock(side_effect=sqlite3.OperationalError("disk full"))
    with patch(RUN, new_callable=AsyncMock) as started:
        await tick(cog)
    started.assert_awaited_once()


async def test_run_now_keeps_the_regular_time_and_works_while_paused(cog, repo):
    task = await add(repo, run_immediately=False)
    await repo.set_enabled(task, enabled=False)
    due = (await repo.get(task))["next_run_at"]
    release = asyncio.Event()

    async def slow(config):
        await release.wait()
        config.report.completed = True

    with patch(RUN, slow):
        assert await cog.run_now(task)
        assert not await cog.run_now(task), "a second start while it runs"
        assert cog.running_ids == {task}
        release.set()
        await asyncio.gather(*cog._run_tasks)
    row = await repo.get(task)
    assert (row["enabled"], row["next_run_at"]) == (False, due)
    assert (await repo.runs.recent(limit=1))[0]["trigger"] == "manual"
    with pytest.raises(LookupError):
        await cog.run_now(999)


async def test_run_now_uses_up_a_waiting_one_time_task(cog, repo):
    task = await add(repo, one_shot=True, run_immediately=False)
    with patch(RUN, finishing()):
        assert await cog.run_now(task)
        await asyncio.gather(*cog._run_tasks)
    assert not (await repo.get(task))["enabled"]


async def test_the_history_is_limited_per_task_and_in_total(repo, monkeypatch):
    monkeypatch.setattr(task_run_repo, "KEEP_PER_TASK", 2)
    monkeypatch.setattr(task_run_repo, "KEEP_TOTAL", 4)
    for number in (1, 1, 1, 2, 3, 4):
        await repo.runs.start({"id": number, "name": str(number)}, "schedule")
    assert [r["task_id"] for r in await repo.runs.recent(limit=9)] == [4, 3, 2, 1]


async def test_results_survive_the_task_and_filter_by_status_and_time(repo):
    task = await add(repo)
    row = await repo.get(task)
    first, second = [await repo.runs.start(row, "schedule") for _ in range(2)]
    await repo.runs.finish(first, "failed", error="x" * 900)
    await repo.runs.finish(second, "success")
    await repo.delete(task)
    [failed] = await repo.runs.recent(limit=9, statuses=("failed",))
    assert failed["id"] == first
    assert len(failed["error"]) == task_run_repo.MAX_ERROR_CHARS
    assert (await repo.runs.latest())[task]["id"] == second
    older = await repo.runs.recent(
        limit=9, before=(await repo.runs.recent(limit=1))[0]["started_at"]
    )
    assert [r["id"] for r in older] == [first]
    with pytest.raises(ValueError, match="unknown run status"):
        await repo.runs.finish(second, "great")


async def test_a_database_from_before_the_history_keeps_its_tasks(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE scheduled_tasks (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " name TEXT NOT NULL UNIQUE, prompt TEXT NOT NULL, interval_seconds INTEGER NOT NULL,"
            " channel_id INTEGER NOT NULL, working_dir TEXT, enabled INTEGER NOT NULL DEFAULT 1,"
            " next_run_at REAL NOT NULL, last_run_at REAL, created_at REAL NOT NULL)"
        )
        db.execute(
            "INSERT INTO scheduled_tasks VALUES (4, 'Old', 'go', 60, 1, NULL, 1, 50, 40, 30)"
        )
    repo = TaskRepository(str(path))
    await repo.init_db()
    await repo.init_db()
    row = await repo.get(4)
    assert (row["name"], row["next_run_at"], row["last_run_at"]) == ("Old", 50, 40)
    assert (row["weekdays"], row["one_shot"], row["enabled"]) == (None, False, True)
    assert await repo.runs.latest() == {}


async def test_weekdays_decide_the_run_after_this_one(repo):
    task = await add(repo, interval_seconds=86400, anchor_hour=9, anchor_minute=0, weekdays="mon")
    await repo.update_next_run(task, interval_seconds=86400)
    assert time.localtime((await repo.get(task))["next_run_at"]).tm_wday == 0
    await repo.set_weekdays(task, "thu")
    assert time.localtime((await repo.get(task))["next_run_at"]).tm_wday == 3


async def test_resume_waits_for_the_next_regular_time(repo):
    task = await add(repo)  # due now
    await repo.set_enabled(task, enabled=False)
    await repo.resume(task)
    assert await repo.get_due() == []
    assert (await repo.get(task))["enabled"]


async def test_a_new_date_makes_one_time_work_pending_again(repo):
    task = await add(repo, one_shot=True)
    assert await repo.claim_one_shot(task)
    assert not await repo.claim_one_shot(task)
    await repo.set_timing(task, parse_rule({"type": "once", "at": "2999-01-01T09:00"}))
    assert (await repo.get(task))["last_run_at"] is None
