"""A failing private job raises ``job.failed`` once, wherever the engine runs (ADR-0061)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord.console import job_events
from claude_discord.console.job_events import JobFailureEvents
from claude_discord.core_events import KIND_JOB_FAILED, event_bus
from claude_discord.jobs import host
from claude_discord.jobs.host import ConsoleJobs, JobPaths, hosting
from claude_discord.jobs.store import KEEP_RUNS, REQUEST_RUN, REQUEST_STOP
from tests.test_job_process import until

pytestmark = pytest.mark.skipif(os.name != "posix", reason="paths in TOML are written for POSIX")
SECRET = "swordfish"


class Place:
    """A relay's data folder, its bot, and everything that was told and raised."""

    def __init__(self, folder) -> None:
        self.db, self.folder = folder / "sessions.db", folder / "jobs.d"
        self.paths = JobPaths.beside(self.db, {})
        self.ready = asyncio.Event()
        self.ready.set()
        self.bot = SimpleNamespace(wait_until_ready=self.ready.wait)
        self.events, self.tell = [], AsyncMock()

    def listen(self, *, broken: bool = False) -> None:
        async def handler(event) -> None:
            self.events.append(event)
            if broken:
                raise RuntimeError("handler")

        event_bus(self.bot).subscribe(KIND_JOB_FAILED, handler, owner="Investigator")

    def console(self) -> ConsoleJobs:
        return ConsoleJobs(str(self.db), self.tell, JobFailureEvents(self.bot))

    def write(self, extra: str = "") -> None:
        code = f"import os, sys; print('{SECRET}'); sys.exit(0 if os.path.exists('ok') else 3)"
        text = f"""
[jobs.report]
name = "Example report"
command = ["{sys.executable}", "-c", "{code}", "{SECRET}"]
working_dir = "{self.folder.parent}"
{extra}
[[jobs.report.schedules]]
time = "04:00"
[jobs.long]
command = ["{sys.executable}", "-c", "import time; time.sleep(300)"]
working_dir = "{self.folder.parent}"
"""
        file = self.folder / "jobs.toml"
        file.write_text(text, encoding="utf-8")
        file.chmod(0o600)
        os.utime(file, (time.time() - 60,) * 2)

    def works(self, yes: bool) -> None:
        mark = self.folder.parent / "ok"
        mark.touch() if yes else mark.unlink(missing_ok=True)


@pytest.fixture
def place(tmp_path, monkeypatch):
    for name in ("CCDB_JOBS_DIR", "CCDB_JOBS_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(host, "BEAT_SECONDS", 0.1)
    (tmp_path / "jobs.d").mkdir(mode=0o700)
    made = Place(tmp_path)
    made.write()
    return made


async def run(engine, job_id="report") -> None:
    await engine.store.request(job_id, REQUEST_RUN)
    await engine.tick(time.time())
    await asyncio.gather(*(active.task for active in engine.active.values()))


async def looks() -> None:
    """Long enough for the Console to look several times."""
    await asyncio.sleep(0.4)


async def test_another_process_runs_the_jobs(place):
    place.listen()
    console = place.console()
    async with hosting(place.paths, "process") as engine:
        console.start()
        await run(engine)
        await until(lambda: place.events)
        await run(engine)
        await run(engine)
        await looks()
        assert len(place.events) == 1  # Still the same trouble.
        place.works(True)
        await run(engine)
        place.works(False)
        await run(engine)
        await until(lambda: len(place.events) == 2)
    await console.stop()
    event = place.events[0]
    assert (event.kind, event.name, event.source) == (
        "job.failed",
        "Example report",
        "private-jobs",
    )
    assert event.data == {
        "job_id": "report",
        "job_name": "Example report",
        "error": "Exit code 3.",
        "schedule": "04:00",
        "status": "failed",
        "trigger": "manual",
        "run": 1,
        "exit_code": 3,
    }
    told = json.dumps([event.text, dict(event.data)])
    assert SECRET not in told and sys.executable not in told


async def test_the_console_runs_the_jobs(place):
    place.listen()
    console = place.console()
    console.start()
    await until(lambda: place.paths.database.exists())
    async with console.store() as store:
        await until(lambda: console.reason is None)
        await asyncio.sleep(0.2)
        await store.request("report", REQUEST_RUN)
        await until(lambda: place.events, 20)
        await looks()
    await console.stop()
    assert len(place.events) == 1


async def test_success_and_stopping_raise_nothing(place):
    place.listen()
    place.works(True)
    console = place.console()
    async with hosting(place.paths, "process") as engine:
        console.start()
        await run(engine)
        await engine.store.request("long", REQUEST_RUN)
        await engine.tick(time.time())
        await asyncio.sleep(0.2)
        await engine.store.request("long", REQUEST_STOP)
        await engine.tick(time.time())
        await until(lambda: not engine.active)
        await looks()
    await console.stop()
    assert place.events == []


@pytest.mark.parametrize("notify", ["failure", "all"])
async def test_failures_while_the_console_was_off_arrive_once(place, notify):
    place.write(f'notify_on = "{notify}"')
    place.listen()
    async with hosting(place.paths, "process") as engine:
        for _ in range(3):
            await run(engine)
        for _ in range(2):  # Nobody sees it twice, not even after another restart.
            console = place.console()
            console.start()
            await until(lambda: place.events)
            await looks()
            await console.stop()
    assert [event.data["run"] for event in place.events] == [1]


async def test_a_broken_handler_stops_neither_the_engine_nor_the_push(place):
    place.listen(broken=True)
    console = place.console()
    async with hosting(place.paths, "process") as engine:
        console.start()
        await run(engine)
        await until(lambda: place.tell.await_count)
        place.tell.assert_awaited_once_with("report", "Example report", "failed")
        place.works(True)
        await run(engine)
        place.works(False)
        await run(engine)
        await until(lambda: place.tell.await_count == 2)
    await console.stop()
    assert len(place.events) == 2


async def test_a_failing_push_does_not_stop_the_event(place):
    place.listen()
    place.tell.side_effect = RuntimeError("push")
    console = place.console()
    async with hosting(place.paths, "process") as engine:
        console.start()
        await run(engine)
        await until(lambda: place.events)
    await console.stop()


async def test_it_waits_until_a_conversation_can_be_opened(place):
    place.ready.clear()
    place.listen()
    console = place.console()
    async with hosting(place.paths, "process") as engine:
        await run(engine)
        console.start()
        await until(lambda: place.tell.await_count)  # The push does not wait.
        await looks()
        assert place.events == []
        place.ready.set()
        await until(lambda: place.events)
    await console.stop()


async def test_without_a_handler_nothing_is_kept_for_later(place, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    console = place.console()
    async with hosting(place.paths, "process") as engine:
        await run(engine)
        console.start()
        await looks()
        assert await engine.store.failures()  # A handler may still be on its way.
        monkeypatch.setattr(job_events, "GRACE_SECONDS", 0)
        await looks()
        assert await engine.store.failures() == []
        place.listen()
        await looks()
    await console.stop()
    assert place.events == [] and "no handler" not in caplog.text


async def test_it_reports_for_another_process_and_says_why_once(place, monkeypatch, caplog):
    """The Console should run the jobs, but another process holds them."""
    monkeypatch.setenv("CCDB_JOBS_HOST", "console")
    caplog.set_level(logging.INFO, logger="claude_discord.jobs.host")
    place.listen()
    console = place.console()
    async with hosting(place.paths, "process") as engine:
        console.start()
        await run(engine)
        await until(lambda: place.events)
        await looks()
        said = [entry for entry in caplog.messages if console.reason and console.reason in entry]
        assert len(said) == 1
    await console.stop()


async def test_a_given_up_retry_raises_the_failure_itself(place):
    place.write("retries = 1")
    async with hosting(place.paths, "process") as engine:
        await run(engine)
        assert await engine.store.failures() == []  # It is going to be tried again.
        await engine.store.skip_retry("report", "Example report", "Too late.", time.time())
        found = await engine.store.failures()
        assert [(one["id"], one["status"], one["exit_code"]) for one in found] == [(1, "failed", 3)]


async def test_an_unreported_failure_outlives_the_limit_of_results(place):
    async with hosting(place.paths, "process") as engine:
        await run(engine)
        async with engine.store._write() as db:
            await db.executemany(
                "INSERT INTO runs(job_id, job_name, cause, attempt, status, started_at) "
                "VALUES ('report','Example report','schedule',1,'failed',?)",
                [(float(number),) for number in range(KEEP_RUNS + 5)],
            )
        await engine.store.prune()
        assert [one["id"] for one in await engine.store.failures()] == [1]
        await engine.store.raised("report", 1)
        await engine.store.prune()
        assert await engine.store.run(1) is None
