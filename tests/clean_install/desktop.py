#!/usr/bin/env python3
"""Clean-machine test for Linux, macOS and Windows: schedules, and docs/always-on.md as written.

    python tests/clean_install/desktop.py    # needs git, uv, Python 3.12+, and Node.js on Windows

It installs with the README's own commands, lets a schedule and a private job run, stops the Console
while another schedule passes, then sets up the automatic start with the commands of
``docs/always-on.md`` and checks that the missed work runs once. It registers a real service on the
machine and removes it again, so run it only on a throwaway one; it asks for ``CI=true``.
A stand-in replaces the agent CLI. ``run.sh`` covers sign-in, upgrade and rollback, on Linux.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REPO = "https://github.com/ebibibi/ebi-agent-chat-relay.git"
SYSTEM = {"linux": "linux", "darwin": "macos", "win32": "windows"}[sys.platform]
WINDOWS = SYSTEM == "windows"
API, CONSOLE = 8099, 8100
# npm's wrapper on Windows is a .cmd file around a script for Node.js; the relay starts that script.
WRAPPER_CMD = '@node "%~dp0\\claude.js" %*\r\n'
WRAPPER_JS = (
    "const r = require('child_process').spawnSync({python}, [{script}, ...process.argv.slice(2)],"
    " {{stdio: 'inherit'}});\nprocess.exit(r.status ?? 1);\n"
)


def step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def doc_block(name: str) -> str:
    """The commands of docs/always-on.md that are marked as tested, untouched."""
    text = (ROOT / "docs" / "always-on.md").read_text(encoding="utf-8")
    found = re.search(rf"<!-- tested: {name} -->\n```\w+\n(.*?)^```", text, re.S | re.M)
    if found is None:
        raise SystemExit(f"docs/always-on.md has no block marked {name!r}")
    return found.group(1)


def shell(script: str, cwd: Path, env: dict[str, str]) -> None:
    """Run a block the way a reader pastes it."""
    if script.lstrip().startswith(("$", "Stop-")):
        script = "$ErrorActionPreference = 'Stop'\n" + script
        command = ["powershell", "-NoProfile", "-Command", script]
    else:
        command = [shutil.which("bash") or "bash", "-e", "-c", script]
    subprocess.run(command, cwd=cwd, env=env, check=True, timeout=300)


def until(what: str, ready: Callable[[], Any], seconds: float = 60) -> Any:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := ready():
            print(f"  ok  {what}", flush=True)
            return result
        time.sleep(0.5)
    raise AssertionError(f"not within {seconds:.0f} s: {what}")


def listening() -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", CONSOLE)) == 0


def page() -> bool:
    try:
        with urllib.request.urlopen(f"http://localhost:{CONSOLE}/", timeout=5) as answer:
            return b"Ebi AI Console" in answer.read()
    except OSError:
        return False


def api(path: str, body: dict[str, Any] | None = None) -> Any:
    request = urllib.request.Request(
        f"http://127.0.0.1:{API}/api{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.load(answer)


def once_in(name: str, seconds: float) -> int:
    at = datetime.now(UTC) + timedelta(seconds=seconds)
    task = {"name": name, "prompt": "Say hello.", "channel_id": "console"}
    return api("/tasks", {**task, "run_at": at.isoformat(), "run_immediately": False})["id"]


def finished(task_id: int) -> list[dict[str, Any]]:
    runs = api(f"/tasks/{task_id}/runs")["runs"]
    return runs if runs and all(run["finished_at"] for run in runs) else []


def succeeded(task_id: int) -> None:
    (run,) = finished(task_id)
    assert run["status"] == "success", run
    messages = api(f"/threads/{run['thread_id']}/messages")
    assert "Stand-in reply" in json.dumps(messages), messages


def stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        raise AssertionError(f"the Console had ended by itself, with {process.returncode}")
    if WINDOWS:  # What closing its window comes to: uv and the relay both end.
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True)
    else:
        process.terminate()
    process.wait(timeout=30)
    until("the Console stopped", lambda: not listening(), 30)


def prepare(home: Path) -> dict[str, str]:
    """An agent CLI without an account, and this checkout in place of the public repository."""
    tools = home / "bin"
    tools.mkdir()
    fake = tools / "claude"
    shutil.copy(HERE / "fake_claude.py", fake)
    fake.chmod(0o755)
    if WINDOWS:
        script = json.dumps(str(fake))
        js = WRAPPER_JS.format(python=json.dumps(sys.executable), script=script)
        (tools / "claude.js").write_text(js, encoding="utf-8")
        (tools / "claude.cmd").write_text(WRAPPER_CMD, encoding="utf-8")
    origin = home / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    fetch = ["git", "-C", str(origin), "fetch", "-q", str(ROOT), "+HEAD:refs/heads/main"]
    subprocess.run(fetch, check=True)
    config = home / "gitconfig"
    config.write_text(f'[url "{origin.as_posix()}"]\n\tinsteadOf = {REPO}\n', encoding="utf-8")
    path = f"{tools}{os.pathsep}{os.environ['PATH']}"
    return {**os.environ, "PATH": path, "GIT_CONFIG_GLOBAL": str(config)}


def saved_path(value: str | None = None) -> str:
    """The PATH Windows keeps for this account, which a scheduled task gets; *value* replaces it."""
    script = "[Environment]::GetEnvironmentVariable('Path', 'User')"
    if value is not None:
        script = "[Environment]::SetEnvironmentVariable('Path', $env:NEW_PATH, 'User')"
    command = ["powershell", "-NoProfile", "-Command", script]
    env = {**os.environ, "NEW_PATH": value or ""}
    return subprocess.run(command, env=env, check=True, capture_output=True, text=True).stdout


def add_private_job(folder: Path) -> None:
    jobs = folder / "data" / "jobs.d"
    jobs.mkdir(parents=True, mode=0o700)
    command = json.dumps([sys.executable, "-c", "print('private job ran')"])
    text = f"[jobs.hello]\ncommand = {command}\n[[jobs.hello.schedules]]\non_startup = true\n"
    (jobs / "hello.toml").write_text(text, encoding="utf-8")


def job_ran(folder: Path) -> bool:
    logs = folder / "data" / "sessions.db.job-logs"
    return any("private job ran" in log.read_text(encoding="utf-8") for log in logs.glob("*.log"))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Only here, not for the relay.
    if os.environ.get("CI") != "true":
        raise SystemExit("This registers a service on the machine. Set CI=true on a throwaway one.")
    if listening():
        raise SystemExit(f"port {CONSOLE} is in use")
    # Below the home folder, like a reader's own. Its real path: macOS links its temporary folders.
    home = Path(tempfile.mkdtemp(prefix="clean-", dir=Path.home())).resolve()
    env = prepare(home)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sys.path.insert(0, str(HERE))
    from quickstart import START, install_commands

    step(f"Install on {SYSTEM} with the README's own commands")
    shell(install_commands(readme), home, env)
    folder = home / "ebi-agent-chat-relay"
    add_private_job(folder)

    step("First start, by hand")
    log = home / "first.log"
    with log.open("wb") as output:
        first = subprocess.Popen(
            START.split(), cwd=folder, env=env, stdout=output, stderr=subprocess.STDOUT
        )
    try:
        until("the Console opens", page)
        until("the private job ran", lambda: job_ran(folder))
        on_time = once_in("On time", 2)
        until("the schedule ran", lambda: finished(on_time))
        succeeded(on_time)
        missed = once_in("Missed", 3)
    finally:
        try:
            stop(first)
        finally:
            print(log.read_text(encoding="utf-8", errors="replace"), flush=True)
    time.sleep(4)

    step("Start by itself, as docs/always-on.md says")
    before = saved_path().strip() if WINDOWS else ""
    try:
        if WINDOWS:  # What the installer of an agent CLI does.
            saved_path(f"{home / 'bin'};{before}")
        shell(doc_block(f"{SYSTEM} start"), folder, env)
        until("the Console opens", page)
        until("the missed schedule ran", lambda: finished(missed))
        succeeded(missed)
        assert len(finished(on_time)) == 1, "one-time work ran twice"
        if SYSTEM != "windows":  # A crash, not a stop: the system brings it back.
            subprocess.run(["pkill", "-KILL", "-f", f"{folder}/.venv/bin/ccdb start"], check=True)
            until("the Console is gone", lambda: not listening(), 15)
            until("it came back by itself", page)
    finally:
        show_service_log()
        shell(doc_block(f"{SYSTEM} stop"), folder, env)
        if WINDOWS:
            saved_path(before)
    until("it stays stopped", lambda: not listening(), 30)
    shutil.rmtree(home, ignore_errors=True)
    step("Clean install, schedules and the automatic start passed")


def show_service_log() -> None:
    commands = {
        "linux": ["journalctl", "-u", "ebi-console", "--no-pager", "-n", "60"],
        "macos": ["tail", "-n", "60", str(Path.home() / "Library/Logs/ebi-console.log")],
        "windows": ["powershell", "-Command", "Get-ScheduledTaskInfo -TaskName 'Ebi Console'"],
    }
    subprocess.run(commands[SYSTEM], check=False)


if __name__ == "__main__":
    main()
