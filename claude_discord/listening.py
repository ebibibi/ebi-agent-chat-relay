"""Open a listening port, and say what to do when another process already has it."""

from __future__ import annotations

import errno

from aiohttp import web


class PortInUseError(OSError):
    """Another process already listens on the port. The message names the way out."""


async def start_listener(
    runner: web.AppRunner, host: str | None, port: int, *, name: str, setting: str
) -> None:
    """Serve *runner* on *host*:*port*; *setting* is the variable that chooses the port."""
    try:
        await web.TCPSite(runner, host, port, reuse_address=True).start()
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        raise PortInUseError(
            exc.errno,
            f"Port {host}:{port} for {name} is already in use. ccdb may already be running: "
            f"stop the other process, or set {setting} to a free port.",
        ) from exc
