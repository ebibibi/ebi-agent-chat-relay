"""Real commands: no shell, whole process groups, private and limited logs (#2847)."""

from __future__ import annotations

import asyncio
import os
import stat
import sys
import time
from pathlib import Path

import pytest

from claude_code_core.child_env import STRIPPED_ENV_KEYS
from claude_discord.jobs import logs, process
from claude_discord.jobs.process import execute

posix = pytest.mark.skipif(os.name != "posix", reason="needs POSIX process groups")


async def run(tmp_path, *argv, timeout=20.0, cwd=None, grace=1.0):
    return await execute(
        argv,
        cwd=str(cwd or tmp_path),
        env=process.environment("test-1"),
        log_file=tmp_path / "1.log",
        timeout_seconds=timeout,
        grace=grace,
    )


def python(code: str) -> tuple[str, str, str]:
    return sys.executable, "-c", code


def alive(pid: int) -> bool:
    try:
        # A finished process that nobody has collected yet does not count.
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except FileNotFoundError:
        if Path("/proc/self").exists():
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


async def until(check, seconds=10.0):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "did not happen in time"
        await asyncio.sleep(0.05)


async def test_exit_codes_and_output(tmp_path):
    good = await run(
        tmp_path, *python("print('hello'); import sys; print('oops', file=sys.stderr)")
    )
    assert (good.status, good.exit_code, good.error) == ("success", 0, None)
    text, cut = logs.read_tail(tmp_path, 1)
    assert "hello" in text and "oops" in text and not cut
    bad = await run(tmp_path, *python("raise SystemExit(3)"))
    assert (bad.status, bad.exit_code, bad.error) == ("failed", 3, "Exit code 3.")


async def test_arguments_are_not_read_by_a_shell(tmp_path):
    await run(tmp_path, *python("import sys; print(sys.argv[1:])"), "$HOME; touch pwned", "*")
    text, _ = logs.read_tail(tmp_path, 1)
    assert text.strip() == "['$HOME; touch pwned', '*']"
    assert not (tmp_path / "pwned").exists()


async def test_what_cannot_start_fails_and_says_why(tmp_path):
    missing = await run(tmp_path, "no-such-program-here", "secret-argument")
    assert missing.status == "failed" and "not found" in missing.error
    assert "secret" not in missing.error
    nowhere = await run(tmp_path, *python("pass"), cwd=tmp_path / "gone")
    assert "working folder" in nowhere.error


async def test_the_relays_credentials_are_not_passed_on(tmp_path, monkeypatch):
    monkeypatch.setenv("CCDB_CONSOLE_TOKEN", "relay-secret")
    monkeypatch.setenv("EXAMPLE_SETTING", "kept")
    await run(tmp_path, *python("import os; print(dict(os.environ))"))
    text, _ = logs.read_tail(tmp_path, 1)
    assert "relay-secret" not in text and "kept" in text


@posix
async def test_a_timeout_ends_grandchildren_that_ignore_a_polite_request(tmp_path):
    script = "trap '' TERM; (trap '' TERM; sleep 300) & echo $! > child; wait; sleep 300"
    began = time.monotonic()
    outcome = await run(tmp_path, "bash", "-c", script, timeout=0.7)
    assert outcome.status == "timeout" and "time limit" in outcome.error
    assert time.monotonic() - began < 8
    child = int((tmp_path / "child").read_text())
    await until(lambda: not alive(child))


@posix
async def test_ending_well_after_the_timeout_is_still_a_timeout(tmp_path):
    outcome = await run(tmp_path, "bash", "-c", "trap 'exit 0' TERM; sleep 300 & wait", timeout=0.7)
    assert outcome.status == "timeout"


@posix
async def test_cancelling_ends_the_group(tmp_path):
    task = asyncio.create_task(run(tmp_path, "bash", "-c", "sleep 300 & echo $! > child; wait"))
    child = tmp_path / "child"
    await until(lambda: child.exists() and child.read_text().strip())
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await until(lambda: not alive(int(child.read_text())))


@posix
async def test_a_background_process_does_not_hold_up_the_result(tmp_path):
    began = time.monotonic()
    outcome = await run(tmp_path, "bash", "-c", "sleep 300 & echo $! > child; echo done")
    try:
        assert outcome.status == "success"
        assert time.monotonic() - began < 6
        assert "done" in logs.read_tail(tmp_path, 1)[0]
    finally:
        os.kill(int((tmp_path / "child").read_text()), 9)


@posix
async def test_leftovers_are_found_by_their_mark_only(tmp_path):
    if not Path("/proc/self/environ").exists():
        pytest.skip("needs /proc")
    env = {"PATH": os.environ["PATH"]}
    ours = await asyncio.create_subprocess_exec(
        "sleep", "300", env={**env, process.RUN_MARK: "x-7"}, start_new_session=True
    )
    other = await asyncio.create_subprocess_exec(
        "sleep", "300", env={**env, process.RUN_MARK: "x-77"}
    )
    try:
        await asyncio.sleep(0.2)
        assert await process.end_leftovers(["x-7"], 1.0) == 1
        assert await asyncio.wait_for(ours.wait(), 5) != 0
        assert other.returncode is None
    finally:
        other.kill()
        await other.wait()


async def test_a_log_is_private_and_keeps_its_end(tmp_path):
    log = logs.RunLog(tmp_path / "1.log", limit=1000)
    for number in range(500):
        log.write(f"line {number}\n".encode())
    log.write(b"x" * 5000 + b"\nthe end\n")
    log.close()
    path = tmp_path / "1.log"
    assert path.stat().st_size <= 1000 + 64
    text, cut = logs.read_tail(tmp_path, 1)
    assert cut and text.endswith("the end\n")
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_only_the_end_of_a_long_log_is_shown(tmp_path):
    lines = "".join(f"日本語 {n}\n" for n in range(20_000))
    (tmp_path / "1.log").write_text(lines, encoding="utf-8")
    text, cut = logs.read_tail(tmp_path, 1)
    assert cut and len(text.encode()) <= logs.TAIL_BYTES
    assert "\ufffd" not in text and text.endswith("19999\n")
    assert logs.read_tail(tmp_path, 2) is None


def test_old_logs_and_too_many_go_first(tmp_path, monkeypatch):
    monkeypatch.setattr(logs, "MAX_FOLDER_BYTES", 250)
    now = time.time()
    for number, age in ((1, 40), (2, 3), (3, 2), (4, 1), (5, 50)):
        path = tmp_path / f"{number}.log"
        path.write_bytes(b"x" * 100)
        os.utime(path, (now - age * 86_400,) * 2)
    (tmp_path / "notes.log").write_text("not a run's log")
    logs.prune(tmp_path, {5}, now)
    left = {path.name for path in tmp_path.iterdir()}
    assert left == {"3.log", "4.log", "5.log", "notes.log"}


async def test_a_job_gets_only_the_relay_settings_it_names(tmp_path, monkeypatch):
    monkeypatch.setenv("CCDB_API_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://example.invalid/hook")
    env = process.environment("m", ["CCDB_API_URL", "NOT_SET_ANYWHERE", process.RUN_MARK])
    assert env["CCDB_API_URL"] == "http://127.0.0.1:1"
    assert "DISCORD_WEBHOOK_URL" not in env and "NOT_SET_ANYWHERE" not in env
    assert env[process.RUN_MARK] == "m"


def test_the_guide_names_every_setting_that_is_kept_back():
    guide = (Path(__file__).parents[1] / "docs" / "private-jobs.md").read_text(encoding="utf-8")
    assert [name for name in STRIPPED_ENV_KEYS if f"`{name}`" not in guide] == []
