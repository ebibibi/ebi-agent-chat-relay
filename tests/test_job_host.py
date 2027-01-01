"""One owner, across real processes: ``ccdb jobs serve``, the Console and crashes (#2847)."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from claude_discord.jobs import host
from claude_discord.jobs.host import ConsoleJobs, HostError, JobPaths, hosting, status
from claude_discord.jobs.store import REQUEST_RUN, JobStore
from tests.test_job_process import alive, until

pytestmark = pytest.mark.skipif(os.name != "posix", reason="uses POSIX signals and shells")
REPO = Path(__file__).parents[1]


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A relay's data folder with one long private job that starts with its engine."""
    for name in ("CCDB_JOBS_DIR", "CCDB_JOBS_HOST", "CCDB_DATA_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(host, "BEAT_SECONDS", 0.4)
    (tmp_path / "data" / "jobs.d").mkdir(parents=True, mode=0o700)
    write(tmp_path, long_job(tmp_path))
    return tmp_path


def write(home, text):
    path = home / "data" / "jobs.d" / "jobs.toml"
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    os.utime(path, (time.time() - 60,) * 2)


def long_job(home, schedule="on_startup = true"):
    return (
        "[jobs.long]\n"
        'command = ["bash", "-c", "echo $$ >> starts; echo begun; sleep 300"]\n'
        f'working_dir = "{home}"\n[[jobs.long.schedules]]\n{schedule}\n'
    )


def paths(home) -> JobPaths:
    return JobPaths.beside(home / "data" / "sessions.db", {})


def starts(home) -> list[int]:
    file = home / "starts"
    return [int(line) for line in file.read_text().split()] if file.exists() else []


async def ccdb(home, *args, **env):
    return await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        "from claude_discord.cli import main; main()",
        "jobs",
        *args,
        cwd=home,
        env={**os.environ, "PYTHONPATH": str(REPO), **env},
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )


async def said(home, *args, **env) -> tuple[int, str]:
    proc = await ccdb(home, *args, **env)
    out, err = await asyncio.wait_for(proc.communicate(), 30)
    return proc.returncode, (out + err).decode()


@asynccontextmanager
async def serving(home):
    proc = await ccdb(home, "serve", "--wait", "0")
    try:
        yield proc
    finally:
        with suppress(ProcessLookupError):
            proc.terminate()
        await asyncio.wait_for(proc.communicate(), 20)


async def runs(home):
    async with JobStore(paths(home).database).open() as store:
        return [run["status"] for run in await store.recent(limit=10)]


async def test_a_long_job_survives_console_restarts(home):
    async with serving(home) as proc:
        await until(lambda: starts(home), 20)
        pid = starts(home)[0]
        for _ in range(2):  # The Console starts, looks, and stops again.
            console = ConsoleJobs(str(home / "data" / "sessions.db"), AsyncMock())
            console.start()
            await asyncio.sleep(0.6)
            async with console.store() as store:
                assert (await status(store))["host"] == "process"
            await console.stop()
        assert alive(pid) and starts(home) == [pid] and proc.returncode is None
        assert await runs(home) == ["running"]
        code, text = await said(home, "health")
        assert code == 0 and "ccdb jobs serve" in text
    # Ended with its engine, and never counted as a success.
    await until(lambda: not alive(pid))
    assert await runs(home) == ["interrupted"]
    code, text = await said(home, "health")
    assert code == 1 and "Stopped" in text


async def test_of_two_engines_only_one_runs(home):
    procs = [await ccdb(home, "serve", "--wait", "0") for _ in range(2)]
    try:
        done, waiting = await asyncio.wait(
            [asyncio.ensure_future(proc.wait()) for proc in procs],
            timeout=20,
            return_when=asyncio.FIRST_COMPLETED,
        )
        assert len(done) == 1 and done.pop().result() == 1
        loser = next(proc for proc in procs if proc.returncode is not None)
        assert b"runs the private jobs" in (await loser.communicate())[1]
        await until(lambda: starts(home), 20)
        await asyncio.sleep(0.5)
        assert len(starts(home)) == 1
    finally:
        for proc in procs:
            if proc.returncode is None:
                proc.terminate()
                await asyncio.wait_for(proc.communicate(), 20)
        for task in waiting:
            await task


async def test_a_killed_engine_leaves_no_success_and_no_second_copy(home):
    proc = await ccdb(home, "serve")
    await until(lambda: starts(home), 20)
    first = starts(home)[0]
    proc.kill()
    await proc.communicate()
    assert alive(first)  # The command outlived its engine...
    if not Path("/proc/self/environ").exists():
        os.killpg(first, signal.SIGKILL)
    async with serving(home):
        await until(lambda: len(starts(home)) == 2, 20)
        assert not alive(first)  # ...and was ended before another one began.
        assert await runs(home) == ["running", "interrupted"]


async def test_the_console_runs_the_jobs_by_itself(home):
    tell = AsyncMock()
    console = ConsoleJobs(str(home / "data" / "sessions.db"), tell)
    console.start()
    await until(lambda: starts(home))
    code, text = await said(home, "serve")
    assert code == 1 and "The Console" in text and "CCDB_JOBS_HOST=process" in text
    began = time.monotonic()
    await console.stop()
    assert time.monotonic() - began < 8
    assert not alive(starts(home)[0]) and await runs(home) == ["interrupted"]
    # The next Console says so, once.
    write(home, long_job(home, "time = '04:00'"))
    again = ConsoleJobs(str(home / "data" / "sessions.db"), tell)
    again.start()
    await asyncio.sleep(1.2)
    await again.stop()
    tell.assert_awaited_once_with("long", "long", "interrupted")


async def test_the_console_does_not_take_over_while_the_other_process_restarts(home, monkeypatch):
    write(home, long_job(home, "time = '04:00'"))
    async with hosting(paths(home), "process"):
        pass
    console = ConsoleJobs(str(home / "data" / "sessions.db"), AsyncMock())
    console.start()
    await asyncio.sleep(0.6)
    assert "ccdb jobs serve is not running" in (console.reason or "")
    async with hosting(paths(home), "process"):  # The lock was free all along.
        await asyncio.sleep(0.6)
        assert console.reason is None
    await until(lambda: console._tell.await_count)
    console._tell.assert_awaited_once_with(None, "", "stopped")
    monkeypatch.setenv("CCDB_JOBS_HOST", "console")
    await asyncio.sleep(0.6)
    async with console.store() as store:
        assert (await store.meta("owner"))["host"] == "console"
    await console.stop()


async def test_another_relay_does_not_run_the_same_folder(home, tmp_path):
    other = JobPaths.beside(
        tmp_path / "other" / "sessions.db", {"CCDB_JOBS_DIR": str(home / "data" / "jobs.d")}
    )
    async with hosting(paths(home), "process") as engine:
        await engine.tick(time.time())
        await until(lambda: starts(home))
        async with hosting(other, "process") as second:
            await second.tick(time.time())
            assert not second.specs
            found = await status(second.store)
            assert "Another engine" in found["problems"][0]["message"]
        with pytest.raises(HostError):
            async with hosting(paths(home), "console"):
                pytest.fail("two owners")
    assert len(starts(home)) == 1


async def test_whoever_looks_during_the_first_start_finds_all_or_nothing(tmp_path):
    for number in range(15):
        found = JobPaths.beside(tmp_path / f"{number}.db", {"CCDB_JOBS_DIR": str(tmp_path / "x")})
        ready = asyncio.Event()

        async def look(place: JobPaths = found, done: asyncio.Event = ready) -> None:
            while not done.is_set():
                if place.database.exists():
                    async with JobStore(place.database).open() as store:
                        await store.views()
                        await status(store)
                await asyncio.sleep(0)

        looking = [asyncio.create_task(look()) for _ in range(3)]
        async with hosting(found, "process"):
            ready.set()
            await asyncio.gather(*looking)


async def test_a_relay_without_private_jobs_creates_nothing(tmp_path):
    console = ConsoleJobs(str(tmp_path / "sessions.db"), AsyncMock())
    console.start()
    await asyncio.sleep(0.1)
    async with console.store() as store:
        assert store is None
    await console.stop()
    assert list(tmp_path.iterdir()) == []
    memory = ConsoleJobs(":memory:", AsyncMock())
    memory.start()
    await memory.stop()


async def test_health_notices_a_silent_engine(home):
    code, text = await said(home, "health")
    assert code == 1 and "No engine" in text
    write(home, long_job(home, "time = '04:00'"))
    async with hosting(paths(home), "process") as engine:
        await engine.beat(time.time() - host.STALE_SECONDS - 5)
        assert (await status(engine.store))["state"] == "stopped"
        assert (await said(home, "health"))[0] == 1


async def test_check_runs_nothing_and_lists_the_next_times(home):
    code, text = await said(home, "check", "--json")
    assert code == 0 and json.loads(text)["jobs"][0]["next_runs"] == []
    write(home, long_job(home, "time = '04:00'\nevery_days = 2") + "[[jobs.long.schedule]]\n")
    code, text = await said(home, "check")
    assert code == 1 and "unknown setting schedule" in text
    write(home, long_job(home, "time = '04:00'\nevery_days = 2"))
    code, text = await said(home, "check", "--runs", "4")
    assert code == 0 and text.count("next: ") == 4 and "sleep 300" not in text
    code, text = await said(home, "check", "--dir", str(home / "nowhere"))
    assert code == 1 and "does not exist" in text
    assert starts(home) == [] and not paths(home).database.exists()


async def test_a_wrong_setting_stops_with_an_explanation(home):
    code, text = await said(home, "serve", CCDB_JOBS_HOST="somewhere")
    assert code == 1 and "must be console or process" in text
    code, text = await said(home, "serve", CCDB_JOBS_HOST="console")
    assert code == 1 and "the Console runs" in text


async def test_run_now_reaches_the_other_process(home):
    write(home, long_job(home, "time = '04:00'"))
    async with serving(home):
        await until(lambda: paths(home).database.exists(), 20)
        await asyncio.sleep(1)
        async with JobStore(paths(home).database).open() as store:
            assert await store.request("long", REQUEST_RUN)
        await until(lambda: starts(home))


def timed_job(home, seconds):
    return (
        "[jobs.long]\n"
        f'command = ["bash", "-c", "echo $$ >> starts; sleep {seconds}; echo ok > finished"]\n'
        f'working_dir = "{home}"\n[[jobs.long.schedules]]\non_startup = true\n'
    )


async def test_asked_to_stop_it_lets_the_job_finish(home):
    write(home, timed_job(home, 4))
    proc = await ccdb(home, "serve", "--wait", "30")
    await until(lambda: starts(home), 20)
    proc.terminate()
    await asyncio.sleep(1)
    code, text = await said(home, "status", "--json")
    found = json.loads(text)
    assert code == 0 and found["engine"] == {
        "state": "running",
        "host": "process",
        "stopping": True,
    }
    assert [run["id"] for run in found["running"]] == ["long"]
    assert found["running"][0]["started_at"]
    await asyncio.wait_for(proc.communicate(), 20)
    assert proc.returncode == 0 and (home / "finished").exists()
    assert await runs(home) == ["success"]
    found = json.loads((await said(home, "status", "--json"))[1])
    assert found == {
        "engine": {"state": "stopped", "host": "process", "stopping": False},
        "running": [],
    }


@pytest.mark.parametrize("again", [False, True])
async def test_waiting_has_an_end(home, again):
    """The limit, or being asked a second time."""
    proc = await ccdb(home, "serve", "--wait", "60" if again else "1")
    await until(lambda: starts(home), 20)
    began = time.monotonic()
    proc.terminate()
    await asyncio.sleep(0.5)
    if again:
        proc.terminate()
    await asyncio.wait_for(proc.communicate(), 20)
    assert time.monotonic() - began < 12
    assert await runs(home) == ["interrupted"] and not alive(starts(home)[0])


async def test_status_without_any_job_and_after_a_crash(home):
    found = json.loads((await said(home, "status", "--json"))[1])
    assert found["engine"]["state"] == "unused" and found["running"] == []
    assert not paths(home).database.exists()
    proc = await ccdb(home, "serve")
    await until(lambda: starts(home), 20)
    proc.kill()
    await proc.communicate()
    try:
        found = json.loads((await said(home, "status", "--json"))[1])
        assert [run["id"] for run in found["running"]] == ["long"]
    finally:
        os.killpg(starts(home)[0], signal.SIGKILL)
