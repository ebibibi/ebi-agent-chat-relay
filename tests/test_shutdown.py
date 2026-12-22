"""Stopping the real process: the servers it started are stopped too, quickly and quietly."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for(port: int, process: subprocess.Popen[bytes], log: Path) -> socket.socket:
    """An open connection to *port*, as a browser tab would hold one."""
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and process.poll() is None:
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=1)
        except OSError:
            time.sleep(0.1)
    output = log.read_text(encoding="utf-8", errors="replace")
    raise AssertionError(f"the Console did not start (exit {process.poll()}):\n{output}")


# Startup pauses once the pages answer, so the signal lands before startup has finished.
SLOW_START = """
import asyncio
from claude_discord.ext.api_server import ApiServer
from claude_discord.main import main
start = ApiServer.start
async def slow(self):
    await start(self)
    await asyncio.sleep(2)
ApiServer.start = slow
asyncio.run(main())
"""


@pytest.mark.skipif(sys.platform == "win32", reason="signal handlers are POSIX only")
@pytest.mark.parametrize(
    "launch",
    [["-m", "claude_discord.main"], ["-c", SLOW_START]],
    ids=["started", "starting"],
)
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_console_only_instance_stops_cleanly(
    tmp_path: Path, sig: signal.Signals, launch: list[str]
) -> None:
    api_port, console_port = _free_port(), _free_port()
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "PYTHONPATH": str(ROOT),
        "CCDB_FRONTENDS": "console",
        "API_PORT": str(api_port),
        "CCDB_CONSOLE_PORT": str(console_port),
    }
    # A Python built with a shared libpython (setup-python in CI) needs this to load its own.
    if "LD_LIBRARY_PATH" in os.environ:
        env["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]
    log = tmp_path / "out.log"
    with log.open("wb") as out:
        process = subprocess.Popen(
            [sys.executable, *launch],
            cwd=tmp_path,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
        try:
            with _wait_for(console_port, process, log) as tab:
                tab.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
                assert tab.recv(16).startswith(b"HTTP/1.1 200")
                process.send_signal(sig)
                assert process.wait(timeout=20) == 0
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    text = log.read_text(encoding="utf-8")
    assert "Traceback" not in text, text
    assert "[ERROR]" not in text, text
