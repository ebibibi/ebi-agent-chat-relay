"""Test doubles for commands whose output is collected with communicate()."""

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
