"""Test doubles for collected and streaming subprocess output."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch


@contextmanager
def mock_subprocess(stdout: bytes = b"ok", *, returncode: int = 0) -> Iterator[AsyncMock]:
    """Replace process creation only, so wait_for still awaits communicate()."""
    proc = MagicMock(spec=asyncio.subprocess.Process)
    proc.returncode = returncode
    proc.communicate.return_value = (stdout, b"")
    with patch("asyncio.create_subprocess_exec", return_value=proc) as spawn:
        yield spawn


def running_process(*, pid: int = 42) -> MagicMock:
    """Mirror synchronous writes/signals and asynchronous reads/drains."""
    proc = MagicMock(spec=asyncio.subprocess.Process)
    proc.pid = pid
    proc.returncode = None
    proc.stdin = MagicMock(spec=asyncio.StreamWriter)
    proc.stdout = MagicMock(spec=asyncio.StreamReader)
    proc.stderr = MagicMock(spec=asyncio.StreamReader)
    proc.stdout.readline.return_value = b""
    proc.stderr.read.return_value = b""
    proc.wait.return_value = 0
    return proc


class _FakeStream:
    def __init__(self, lines: list[bytes] | None = None, read_data: bytes = b"") -> None:
        self._lines = list(lines or [])
        self._read_data = read_data

    async def readline(self) -> bytes:
        if self._lines:
            return self._lines.pop(0)
        return b""

    async def read(self) -> bytes:
        return self._read_data


class StreamingProcess:
    """Serve stdout one line at a time and capture the prompt written to stdin."""

    def __init__(
        self,
        *,
        stdout_lines: list[bytes] | None = None,
        stderr: bytes = b"",
        returncode: int = 0,
        pid: int = 4242,
    ) -> None:
        self.stdout = _FakeStream(stdout_lines)
        self.stderr = _FakeStream(stderr.splitlines(keepends=True), read_data=stderr)
        self.stdin = MagicMock()
        self.stdin.drain = AsyncMock()
        self.stdin.wait_closed = AsyncMock()
        self.returncode = returncode
        self.pid = pid

    async def wait(self) -> int:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9
