"""Subprocess lifecycle for CLIs that read a single prompt and then EOF."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from dataclasses import dataclass, replace
from typing import TypedDict, cast

from .account_pool import AccountBinding
from .child_env import add_turn_context, strip_transport_credentials
from .execution import PreparedLaunch
from .types import ImageData, MessageType, StreamEvent

logger = logging.getLogger(__name__)


# None explicitly clears working_dir and effort. Omitting them inherits both.
_UNSET = object()


class _CloneOptions(TypedDict):
    command: str
    model: str | None
    permission_mode: str
    working_dir: str | None
    timeout_seconds: int
    dangerously_skip_permissions: bool
    allowed_tools: list[str] | None
    api_port: int | None
    api_secret: str | None
    thread_id: int | None
    images: list[ImageData] | None
    effort: str | None


@dataclass
class TurnUsage:
    """Accumulate per-step usage when each step re-sends the input context."""

    input_tokens: int | None = None
    output_tokens: int = 0
    cache_read_tokens: int = 0

    def add(self, event: StreamEvent) -> None:
        if event.input_tokens is not None:
            self.input_tokens = max(self.input_tokens or 0, event.input_tokens)
        self.output_tokens += event.output_tokens or 0
        self.cache_read_tokens += event.cache_read_tokens or 0

    def with_totals(self, result: StreamEvent) -> StreamEvent:
        """Only input distinguishes a reported zero from a missing count."""
        return replace(
            result,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens or None,
            cache_read_tokens=self.cache_read_tokens or None,
        )


class SinglePromptProcess:
    """Own the pipes and shutdown sequence, leaving launch policy and events to each CLI."""

    execution_mode: str | None = None
    execution_served: str | None = None
    #: Anonymize the whole session (:mod:`.privacy.session`). A backend that cannot
    #: refuses the turn. The namespace keeps one customer's names apart from another's.
    anonymize: bool = False
    anonymize_namespace: str | None = None

    command: str
    model: str | None
    permission_mode: str
    working_dir: str | None
    timeout_seconds: int
    dangerously_skip_permissions: bool
    allowed_tools: list[str] | None
    api_port: int | None
    api_secret: str | None
    thread_id: int | None
    images: list[ImageData] | None
    effort: str | None

    _log: logging.Logger
    _drain_warning: str
    _exit_warning: str

    def __init__(self) -> None:
        self._process: asyncio.subprocess.Process | None = None
        self._interrupt_requested = False

    @property
    def interrupt_requested(self) -> bool:
        """True once somebody stopped this run; its process may then end without a result."""
        return self._interrupt_requested

    def _clone_options(
        self, model: str | None, working_dir: object, thread_id: int | None, effort: object
    ) -> _CloneOptions:
        """Copy configuration only. Each backend owns its extra settings and bindings."""
        return _CloneOptions(
            command=self.command,
            model=self.model if model is None else model,
            permission_mode=self.permission_mode,
            working_dir=self.working_dir
            if working_dir is _UNSET
            else cast(str | None, working_dir),
            timeout_seconds=self.timeout_seconds,
            dangerously_skip_permissions=self.dangerously_skip_permissions,
            allowed_tools=self.allowed_tools,
            api_port=self.api_port,
            api_secret=self.api_secret,
            thread_id=self.thread_id if thread_id is None else thread_id,
            images=self.images,
            effort=self.effort if effort is _UNSET else cast(str | None, effort),
        )

    def _turn_env(self, account: AccountBinding | None = None) -> dict[str, str]:
        """Strip inherited secrets before adding the profile and this turn's context."""
        env = strip_transport_credentials(os.environ)
        if account is not None:
            env.update(account.env)
        add_turn_context(
            env, api_port=self.api_port, api_secret=self.api_secret, thread_id=self.thread_id
        )
        return env

    def _timeout_event(self) -> StreamEvent:
        return StreamEvent(
            raw={},
            message_type=MessageType.RESULT,
            is_complete=True,
            error=f"Timed out after {self.timeout_seconds} seconds",
        )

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

    async def _read_line(
        self,
        completed: bool,
        *,
        drain_seconds: float,
        exit_seconds: float,
    ) -> str | None:
        """Read one line, waiting for natural exit on EOF.

        Empty text means EOF. None stops the stream after a late timeout:
        the turn has already delivered its result and cleanup will reap the CLI.
        """
        if self._process is None or self._process.stdout is None:
            raise RuntimeError("Process not started")
        timeout = drain_seconds if completed else (self.timeout_seconds or None)
        try:
            line = await asyncio.wait_for(self._process.stdout.readline(), timeout=timeout)
        except TimeoutError:
            if not completed:
                raise
            self._log.warning(self._drain_warning.format(seconds=drain_seconds))
            return None

        if not line and self._process.returncode is None:
            try:
                await asyncio.wait_for(self._process.wait(), timeout=exit_seconds)
            except TimeoutError:
                self._log.warning(self._exit_warning.format(seconds=exit_seconds))
                if completed:
                    return None
                raise
        return line.decode("utf-8", errors="replace")

    async def _exit_error(self, log_format: str, message: str) -> StreamEvent:
        """Limit stderr independently for the log and the terminal event."""
        if self._process is None:
            raise RuntimeError("Process not started")
        stderr = self._process.stderr
        text = (await stderr.read()).decode("utf-8", "replace").strip() if stderr else ""
        code = self._process.returncode
        self._log.error(log_format, code, text[:200])
        error = message.format(code=code)
        if text:
            error = f"{error}: {text[:1000]}"
        return StreamEvent(raw={}, message_type=MessageType.RESULT, is_complete=True, error=error)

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
