"""A taken port stops the start with the cause and the setting to change."""

from __future__ import annotations

import errno
import os
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from aiohttp import web

from claude_discord.console import server as console_server
from claude_discord.listening import PortInUseError, start_listener


@pytest.fixture
def taken() -> Iterator[int]:
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        yield other.getsockname()[1]


@pytest.fixture
async def runner():
    runner = web.AppRunner(web.Application())
    await runner.setup()
    yield runner
    await runner.cleanup()


async def test_names_the_port_the_owner_and_the_setting(runner, taken):
    with pytest.raises(PortInUseError) as raised:
        await start_listener(
            runner, "127.0.0.1", taken, name="Ebi AI Console", setting="CCDB_CONSOLE_PORT"
        )
    message = str(raised.value)
    assert f"127.0.0.1:{taken}" in message
    assert "Ebi AI Console" in message
    assert "CCDB_CONSOLE_PORT" in message
    # Callers that already handle OSError keep working.
    assert isinstance(raised.value, OSError)
    assert raised.value.errno == errno.EADDRINUSE


async def test_other_bind_errors_are_not_called_a_taken_port(runner):
    with pytest.raises(OSError) as raised:
        await start_listener(runner, "203.0.113.1", 0, name="REST API", setting="API_PORT")
    assert not isinstance(raised.value, PortInUseError)


async def test_a_free_port_listens(runner):
    await start_listener(runner, "127.0.0.1", 0, name="REST API", setting="API_PORT")
    assert runner.addresses


async def test_console_port_taken_is_one_log_line_and_the_relay_goes_on(monkeypatch, caplog, taken):
    """The Console is optional: the control plane keeps running without it."""

    async def start(api_server: object, raw_port: str) -> None:
        raise PortInUseError(errno.EADDRINUSE, "Port 8100 is already in use.")

    monkeypatch.setenv("CCDB_CONSOLE_PORT", str(taken))
    monkeypatch.setattr(console_server, "_start_console", start)
    assert await console_server.maybe_start_console(object()) is None  # type: ignore[arg-type]
    (record,) = [r for r in caplog.records if "NOT started" in r.message]
    assert record.message.endswith("Port 8100 is already in use.")
    assert record.exc_info is None


def test_starting_twice_ends_with_the_message_not_a_traceback(tmp_path: Path, taken):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "USERPROFILE": str(tmp_path),
        # What Python needs to load its own libraries; nothing that configures ccdb.
        **{k: os.environ[k] for k in ("LD_LIBRARY_PATH", "SYSTEMROOT") if k in os.environ},
        "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        "PYTHONIOENCODING": "utf-8",
        "API_PORT": str(taken),
        "CCDB_CONSOLE_PORT": str(free),
    }
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            "from claude_discord.cli import main; main()",
            "start",
            "--mode",
            "console",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert done.returncode == 1, done.stderr
    assert "set API_PORT to a free port" in done.stderr
    assert "Traceback" not in done.stderr
