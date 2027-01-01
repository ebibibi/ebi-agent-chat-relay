"""The engine's decisions: due, missed, retried, grouped, paused and interrupted runs (#2847)."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

import pytest

from claude_discord.jobs import logs
from claude_discord.jobs.engine import JobEngine
from claude_discord.jobs.store import REQUEST_RUN, REQUEST_STOP, JobStore

QUICK = f"command = ['{sys.executable}', '-c', 'pass']\n"
FAILS = f"command = ['{sys.executable}', '-c', 'raise SystemExit(3)']\n"
LONG = f"command = ['{sys.executable}', '-c', 'import time; time.sleep(300)']\n"
pytestmark = pytest.mark.skipif(os.name != "posix", reason="paths in TOML are written for POSIX")


@pytest.fixture(autouse=True)
def own_home(tmp_path, monkeypatch):
    """Jobs start in the home folder by default, and a build machine may have none."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))


class Rig:
    def __init__(self, store: JobStore, engine: JobEngine) -> None:
        self.store, self.engine = store, engine

    async def tick(self, now: float) -> None:
        """One look at the clock, reading the files again."""
        self.engine._seen, self.engine._scan_at = None, 0
        await self.engine.tick(now)

    async def settle(self) -> None:
        await asyncio.gather(*(active.task for active in self.engine.active.values()))

    async def runs(self, job_id=None) -> list[tuple[str, str, int]]:
        found = await self.store.recent(limit=100, job_id=job_id)
        return [(run["cause"], run["status"], run["attempt"]) for run in found]

    async def due(self, job_id: str) -> float:
        return next(view["due"] for view in await self.store.views() if view["id"] == job_id)


@pytest.fixture
def folder(tmp_path):
    made = tmp_path / "jobs.d"
    made.mkdir(mode=0o700)
    return made


@pytest.fixture
def rig(tmp_path, folder):
    @asynccontextmanager
    async def opened(now: float):
        async with JobStore(tmp_path / "db.jobs").open(create=True) as store:
            engine = JobEngine(store, folder, tmp_path / "logs", settle=0, grace=1)
            await engine.start(now)
            try:
                yield Rig(store, engine)
            finally:
                await engine.close()

    return opened


def put(folder, text, name="a.toml"):
    path = folder / name
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    return path


def job(job_id, body, *schedules, extra=""):
    entries = "".join(f"[[jobs.{job_id}.schedules]]\n{text}\n" for text in schedules)
    return f"[jobs.{job_id}]\n{body}{extra}\n{entries}"


def noon() -> float:
    return datetime.now().replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def clock(moment: float, **shift) -> float:
    return (datetime.fromtimestamp(moment) + timedelta(**shift)).timestamp()


async def test_runs_once_at_its_time(rig, folder):
    put(folder, job("a", QUICK, "time = '13:00'"))
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
        await r.tick(clock(now, minutes=59))
        assert await r.runs() == []
        await r.tick(clock(now, minutes=60))
        await r.settle()
        await r.tick(clock(now, minutes=61))
        assert await r.runs() == [("schedule", "success", 1)]
        assert await r.due("a") == clock(now, days=1, hours=1)
        run = (await r.store.recent(limit=1))[0]
        assert logs.log_path(r.engine.log_folder, run["id"]).exists()


async def test_missed_times_run_once_after_a_break(rig, folder):
    put(folder, job("a", QUICK, "time = '13:00'", "id = 'often'\nevery_minutes = 10"))
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
    later = clock(now, days=5, minutes=3)
    async with rig(later) as r:
        await r.tick(later)
        await r.settle()
        await r.tick(later + 1)
        assert await r.runs() == [("schedule", "success", 1)]
        assert await r.due("a") == clock(now, days=5, minutes=10)


async def test_a_missed_run_is_skipped_after_its_last_day(rig, folder):
    now = noon()
    today = datetime.fromtimestamp(now).date()
    put(folder, job("a", QUICK, f"time = '13:00'\nuntil = {today}"))
    async with rig(now) as r:
        await r.tick(now)
        assert await r.due("a") == clock(now, hours=1)
    later = clock(now, days=2)
    async with rig(later) as r:
        await r.tick(later)
        assert await r.runs() == [("schedule", "skipped", 1)] and await r.due("a") is None


async def test_a_new_or_changed_schedule_does_not_catch_up(rig, folder):
    put(folder, job("a", QUICK, "time = '13:00'"))
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
        put(folder, job("a", QUICK, "time = '11:00'"))
        await r.tick(clock(now, minutes=90))
        assert await r.runs() == []
        assert await r.due("a") == clock(now, hours=23)


async def test_a_random_delay_is_kept_across_restarts(rig, folder):
    put(folder, job("a", QUICK, "time = '13:00'\njitter_minutes = 30"))
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
        due = await r.due("a")
        assert clock(now, minutes=60) <= due <= clock(now, minutes=90)
    async with rig(now + 60) as r:
        await r.tick(now + 60)
        assert await r.due("a") == due


async def test_days_since_a_success_also_count_a_run_by_hand(rig, folder):
    put(folder, job("a", QUICK, "time = '23:59'\nevery_days = 3"))
    now = time.time()
    async with rig(now) as r:
        await r.tick(now)
        assert await r.store.request("a", REQUEST_RUN)
        await r.tick(now)
        await r.settle()
        assert await r.runs() == [("manual", "success", 1)]
        due = datetime.fromtimestamp(await r.due("a")).date()
        assert (due - datetime.fromtimestamp(now).date()).days == 3


async def test_retries_then_one_notice_until_it_works_again(rig, folder):
    put(folder, job("a", FAILS, "every_minutes = 60", extra="retries = 1\n"))
    now = clock(noon(), days=1)  # the wait before a retry follows the real clock
    async with rig(now) as r:
        for minute in (0, 61, 62, 121, 122):
            await r.tick(now + minute * 60)
            await r.settle()
        assert await r.runs() == [
            ("retry", "failed", 2),
            ("schedule", "failed", 1),
            ("retry", "failed", 2),
            ("schedule", "failed", 1),
        ]
        assert [notice["status"] for notice in await r.store.notices()] == ["failed"]
        run = (await r.store.recent(limit=1))[0]
        assert (run["exit_code"], run["error"]) == (3, "Exit code 3.")
        put(folder, job("a", QUICK, "every_minutes = 60"))
        await r.tick(now + 181 * 60)
        await r.settle()
        put(folder, job("a", FAILS, "every_minutes = 60"))
        await r.tick(now + 241 * 60)
        await r.settle()
        assert len(await r.store.notices()) == 2


async def test_notify_always(rig, folder):
    put(folder, job("a", QUICK, extra="notify_on = 'all'\n") + job("b", QUICK))
    now = time.time()
    async with rig(now) as r:
        for job_id in ("a", "b"):
            await r.store.request(job_id, REQUEST_RUN)
        await r.tick(now)
        await r.settle()
        assert [notice["job_id"] for notice in await r.store.notices()] == ["a"]


async def test_one_at_a_time_in_a_group_and_nobody_is_forgotten(rig, folder):
    group = "concurrency_group = 'g'\n"
    put(
        folder,
        job("a", LONG, "on_startup = true", extra=group)
        + job("b", QUICK, "on_startup = true", extra=group)
        + job("c", QUICK, "on_startup = true"),
    )
    now = time.time()
    async with rig(now) as r:
        await r.tick(now)
        assert set(r.engine.active) == {"a", "c"}
        await r.store.request("a", REQUEST_STOP)
        await r.tick(now + 1)
        await r.settle()
        await r.tick(now + 2)
        await r.settle()
        assert await r.runs("a") == [("startup", "cancelled", 1)]
        assert await r.runs("b") == [("startup", "success", 1)]


async def test_a_time_during_its_own_run_is_skipped(rig, folder):
    put(folder, job("a", LONG, "every_minutes = 1"))
    now = time.time()
    async with rig(now) as r:
        await r.tick(now)
        await r.tick(now + 60)
        await r.tick(now + 180)
        assert await r.runs() == [("schedule", "running", 1)]
        assert await r.due("a") > now + 180


async def test_pausing_stops_the_schedule_but_not_the_run(rig, folder):
    put(folder, job("a", LONG, "every_minutes = 1"))
    now = time.time()
    async with rig(now) as r:
        await r.tick(now)
        await r.tick(now + 60)
        await r.store.enable("a", False)
        await r.tick(now + 120)
        assert "a" in r.engine.active and await r.due("a") is None
        await r.store.request("a", REQUEST_STOP)
        await r.tick(now + 121)
        await r.settle()
        await r.tick(now + 600)
        assert len(await r.runs()) == 1
        assert await r.store.request("a", REQUEST_RUN)  # by hand also while paused
        await r.tick(now + 601)
        assert "a" in r.engine.active
        await r.store.enable("a", True)
        await r.tick(now + 602)
        assert await r.due("a") > now + 602


async def test_paused_survives_a_restart_and_a_file_that_comes_back(rig, folder):
    path = put(folder, job("a", QUICK, "every_minutes = 1"))
    now = time.time()
    async with rig(now) as r:
        await r.store.enable("a", False)
        path.unlink()
        await r.tick(now)
        assert await r.store.views() == []
    put(folder, job("a", QUICK, "every_minutes = 1"))
    async with rig(now + 600) as r:
        await r.tick(now + 600)
        assert await r.runs() == []
        assert [view["enabled"] for view in await r.store.views()] == [False]


async def test_stopping_the_engine_interrupts_and_does_not_repeat(rig, folder):
    put(folder, job("a", LONG, "time = '13:00'", extra="retries = 3\n"))
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
        await r.tick(clock(now, hours=1))
    async with rig(clock(now, hours=2)) as r:
        await r.tick(clock(now, hours=2))
        assert await r.runs() == [("schedule", "interrupted", 1)]
        assert [notice["status"] for notice in await r.store.notices()] == ["interrupted"]


async def test_a_run_nobody_saw_end_is_interrupted_at_the_last_sign_of_life(rig, folder, tmp_path):
    put(folder, job("a", QUICK, "time = '13:00'"))
    now = noon()
    async with rig(now) as r:
        await r.store.begin("a", "a", "schedule", attempt=1, now=now, plan={}, by_hand=False)
        await r.engine.beat(now + 30)
    async with rig(clock(now, days=3)) as r:
        run = (await r.store.recent(limit=1))[0]
        assert (run["status"], run["finished_at"]) == ("interrupted", now + 30)


async def test_a_request_from_before_the_engine_started_is_not_carried_out(rig, folder):
    put(folder, job("a", QUICK))
    now = time.time()
    async with rig(now) as r:
        assert await r.store.request("a", REQUEST_RUN)
        assert not await r.store.request("a", REQUEST_RUN)  # already waiting
        assert await r.store.request("a", REQUEST_STOP)  # takes the wait back
        assert not await r.store.request("a", REQUEST_STOP)
        assert await r.store.request("a", REQUEST_RUN)
    async with rig(now + 60) as r:
        await r.tick(now + 60)
        assert await r.runs() == []


async def test_a_bad_file_keeps_jobs_running_after_a_restart(rig, folder):
    put(folder, job("a", QUICK, "every_minutes = 1"))
    now = noon() + 10
    async with rig(now) as r:
        await r.tick(now)
        put(folder, "[jobs.a")
        await r.tick(now + 5)
        assert (await r.store.meta("problems"))[0]["kept"]
    async with rig(now + 60) as r:
        await r.tick(now + 60)
        await r.settle()
        assert await r.runs() == [("schedule", "success", 1)]


async def test_changes_are_noticed_and_unchanged_files_are_not_read_again(rig, folder, monkeypatch):
    path = put(folder, job("a", QUICK))
    os.utime(path, (time.time() - 100,) * 2)
    now = time.time()
    async with rig(now) as r:
        r.engine._seen = r.engine._look()
        monkeypatch.setattr(r.engine, "_load", lambda *_: pytest.fail("read again"))
        await r.engine.tick(now + 10)
        monkeypatch.undo()
        put(folder, job("a", QUICK) + job("b", QUICK))
        await r.engine.tick(now + 20)
        assert set(r.engine.specs) == {"a", "b"}


async def test_a_file_written_just_before_the_start_does_not_miss_it(folder, tmp_path):
    put(folder, job("a", QUICK, "on_startup = true"))
    now = time.time()
    async with JobStore(tmp_path / "db.jobs").open(create=True) as store:
        engine = JobEngine(store, folder, tmp_path / "logs")  # waits for files to settle
        await engine.start(now)
        await engine.tick(now)
        await asyncio.gather(*(active.task for active in engine.active.values()))
        assert [run["cause"] for run in await store.recent(limit=5)] == ["startup"]
        await engine.close()


async def test_no_view_holds_a_command(rig, folder):
    put(folder, job("a", "command = ['example-tool', '--token', 'hidden-value']\n"))
    async with rig(time.time()) as r:
        assert "hidden-value" not in str(await r.store.views())
        assert (r.store.path.stat().st_mode & 0o077) == 0


async def test_old_results_go(rig, folder, monkeypatch):
    monkeypatch.setattr("claude_discord.jobs.store.KEEP_RUNS", 2)
    put(folder, job("a", QUICK) + job("b", QUICK))
    now = time.time()
    async with rig(now) as r:
        for number in range(4):
            run_id = await r.store.begin(
                "a", "a", "manual", attempt=1, now=now + number, plan=None, by_hand=True
            )
            await r.store.finish(run_id, "success", now=now + number)
        await r.store.prune()
        assert [run["started_at"] for run in await r.store.recent(limit=9)] == [now + 3, now + 2]


async def test_a_start_that_is_too_late_is_skipped_and_recorded(rig, folder):
    put(
        folder,
        job("a", QUICK, "time = '13:00'\nmax_delay_minutes = 30")
        + job("b", QUICK, "time = '13:00'"),
    )
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
    late = clock(now, hours=1, minutes=31)
    async with rig(late) as r:
        await r.tick(late)
        await r.settle()
        await r.tick(late + 1)
        assert await r.runs("a") == [("schedule", "skipped", 1)]
        assert await r.runs("b") == [("schedule", "success", 1)]
        assert "30 minutes late" in (await r.store.recent(limit=1, job_id="a"))[0]["error"]
        assert await r.store.notices() == []
        assert await r.due("a") == clock(now, days=1, hours=1)


async def test_a_start_within_the_limit_still_happens(rig, folder):
    put(folder, job("a", QUICK, "time = '13:00'\nmax_delay_minutes = 30"))
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
    async with rig(clock(now, hours=1, minutes=29)) as r:
        await r.tick(clock(now, hours=1, minutes=29))
        await r.settle()
        assert await r.runs() == [("schedule", "success", 1)]


async def test_waiting_for_a_group_counts_as_delay(rig, folder):
    group = "concurrency_group = 'g'\n"
    put(
        folder,
        job("a", LONG, "on_startup = true", extra=group)
        + job("b", QUICK, "time = '13:00'\nmax_delay_minutes = 30", extra=group),
    )
    now = noon()
    async with rig(now) as r:
        await r.tick(now)
        await r.tick(clock(now, hours=1))
        assert await r.runs("b") == []
        await r.tick(clock(now, hours=1, minutes=31))
        assert await r.runs("b") == [("schedule", "skipped", 1)]


async def test_a_retry_after_the_limit_is_given_up_and_reported(rig, folder):
    body = job("a", FAILS, "time = '13:00'\nmax_delay_minutes = 30", extra="retries = 3\n")
    put(folder, body)
    now = clock(noon(), days=1)  # the wait before a retry follows the real clock
    async with rig(now) as r:
        await r.tick(now)
        await r.tick(clock(now, hours=1))
        await r.settle()
        assert await r.store.notices() == []
    async with rig(clock(now, hours=3)) as r:
        await r.tick(clock(now, hours=3))
        await r.tick(clock(now, hours=3, minutes=1))
        assert await r.runs() == [("retry", "skipped", 2), ("schedule", "failed", 1)]
        assert len(await r.store.notices()) == 1
        # The failure stays what the job last did; the skipped time is told apart.
        view = (await r.store.views())[0]
        assert view["last"]["status"] == "failed" and view["skipped_at"]


async def test_enabled_in_the_file_is_the_first_state_only(rig, folder):
    put(folder, job("a", QUICK, "every_minutes = 1", extra="enabled = false\n"))
    now = time.time()
    async with rig(now) as r:
        await r.tick(now)
        await r.tick(now + 120)
        assert await r.runs() == [] and not (await r.store.views())[0]["enabled"]
        await r.store.enable("a", True)
    async with rig(now + 200) as r:
        put(folder, job("a", QUICK, "every_minutes = 2", extra="enabled = false\n"))
        await r.tick(now + 200)
        assert (await r.store.views())[0]["enabled"]
        await r.store.enable("a", False)
        put(folder, job("a", QUICK, "every_minutes = 1", extra="enabled = true\n"))
        await r.tick(now + 210)
        assert not (await r.store.views())[0]["enabled"]


async def test_draining_starts_nothing_and_lets_runs_finish(rig, folder):
    slow = f"command = ['{sys.executable}', '-c', 'import time; time.sleep(1)']\n"
    put(folder, job("a", slow) + job("b", QUICK) + job("c", LONG))
    now = time.time()
    async with rig(now) as r:
        for job_id in ("a", "c"):
            await r.store.request(job_id, REQUEST_RUN)
        await r.tick(now)
        draining = asyncio.create_task(r.engine.drain(30, asyncio.Event()))
        await asyncio.sleep(0.1)
        await r.store.request("b", REQUEST_RUN)
        await r.tick(now + 1)
        await r.store.request("c", REQUEST_STOP)  # still possible
        await asyncio.wait_for(draining, 10)
        assert await r.runs("a") == [("manual", "success", 1)]
        assert await r.runs("b") == []
        assert await r.runs("c") == [("manual", "cancelled", 1)]
