"""Subprocess lifecycle for CLIs that read a single prompt and then EOF."""

from __future__ import annotations

import asyncio
import logging
import os
import signal

from .execution import PreparedLaunch

logger = logging.getLogger(__name__)


class SinglePromptProcess:
    """Own the pipes and shutdown sequence, leaving launch policy and events to each CLI."""

    execution_mode: str | None = None
    execution_served: str | None = None

    def __init__(self) -> None:
        self._process: asyncio.subprocess.Process | None = None
        self._interrupt_requested = False

    async def _start(self, launch: PreparedLaunch, prompt: str) -> None:
        self.execution_served = launch.mode
        self._process = await asyncio.create_subprocess_exec(
            *launch.argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=launch.cwd,
            env=launch.env,
            limit=10 * 1024 * 1024,
        )
        logger.info("%s started: pid=%s", type(self).__name__, self._process.pid)
        # Large prompts and attachments must stay out of argv (E2BIG).
        stdin = self._process.stdin
        if stdin is None:
            return
        try:
            stdin.write(prompt.encode())
            await stdin.drain()
            stdin.close()
            wait_closed = getattr(stdin, "wait_closed", None)
            if wait_closed is not None:
                await wait_closed()
        except (BrokenPipeError, ConnectionResetError):
            logger.debug("Child closed stdin before prompt write completed", exc_info=True)
        except Exception:
            logger.warning("Failed to write the prompt to stdin", exc_info=True)

    async def interrupt(self) -> None:
        """Interrupt with SIGINT, escalating to terminate after 10 seconds."""
        if self._process and self._process.returncode is None:
            self._interrupt_requested = True
            if os.name == "nt":
                self._process.terminate()
            else:
                self._process.send_signal(signal.SIGINT)
            try:
                await asyncio.wait_for(self._process.wait(), timeout=10)
            except TimeoutError:
                await self.kill()

    async def kill(self) -> None:
        """Terminate the subprocess."""
        if self._process and self._process.returncode is None:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except TimeoutError:
                self._process.kill()
                await self._process.wait()

    async def _cleanup(self) -> None:
        await self.kill()
        self._process = None
