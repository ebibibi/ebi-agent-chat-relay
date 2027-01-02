"""Run one command to its end: no shell, a process group of its own, output to a private log."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from claude_code_core.child_env import strip_transport_credentials

from .logs import RunLog
from .store import FAILED, SUCCESS, TIMEOUT

logger = logging.getLogger(__name__)

#: In the environment of every run, so what it leaves behind can be recognised after a crash.
RUN_MARK = "CCDB_JOB_RUN"
#: Between asking a process group to end and ending it.
STOP_SECONDS = 5.0
#: How long output may still arrive after the command itself has ended.
DRAIN_SECONDS = 2.0
_POLL_SECONDS = 0.1


@dataclass(frozen=True)
class Outcome:
    status: str
    exit_code: int | None = None
    error: str | None = None


def environment(mark: str, allowed: Sequence[str] = ()) -> dict[str, str]:
    """The engine's environment without the relay's own settings, except the *allowed* ones."""
    chosen = {name: os.environ[name] for name in allowed if name in os.environ}
    return {**strip_transport_credentials(os.environ), **chosen, RUN_MARK: mark}


async def _spawn(
    argv: Sequence[str], cwd: str, env: Mapping[str, str]
) -> asyncio.subprocess.Process:
    options: dict[str, Any] = (
        {"start_new_session": True}
        if os.name == "posix"
        else {"creationflags": 0x00000200}  # CREATE_NEW_PROCESS_GROUP
    )
    spawning = asyncio.ensure_future(
        asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=dict(env),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            **options,
        )
    )
    try:
        return await asyncio.shield(spawning)
    except asyncio.CancelledError:
        # Stopped in the middle of starting: a process nobody holds would run on.
        with suppress(OSError, ValueError):
            await end_group(await spawning)
        raise


async def _ended(proc: asyncio.subprocess.Process) -> int:
    """The exit code as soon as the command itself ends.

    ``wait()`` alone may also wait for the output to close, which a background process that the
    command left behind can hold open for as long as it likes.
    """
    while proc.returncode is None:
        with suppress(TimeoutError):
            await asyncio.wait_for(proc.wait(), 0.5)
    return proc.returncode


def _signal_group(pid: int, number: int) -> bool:
    """Signal a whole group; False when nothing of it is left."""
    try:
        os.killpg(pid, number)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Something in it now runs as another user, or (macOS) only a finished process remains.
        return number == 0
    return True


async def end_group(proc: asyncio.subprocess.Process, grace: float = STOP_SECONDS) -> None:
    """End the command and everything it started: politely, then for certain."""
    if os.name == "posix":
        loop = asyncio.get_running_loop()
        # The number cannot belong to somebody else: it is reserved while the group exists.
        if _signal_group(proc.pid, signal.SIGTERM):
            deadline = loop.time() + grace
            while _signal_group(proc.pid, 0) and loop.time() < deadline:
                await asyncio.sleep(_POLL_SECONDS)
            _signal_group(proc.pid, signal.SIGKILL)
    else:
        with suppress(OSError):
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/PID",
                str(proc.pid),
                "/T",
                "/F",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await killer.wait()
        with suppress(ProcessLookupError):
            proc.kill()
    try:
        async with asyncio.timeout(grace):
            await _ended(proc)
    except TimeoutError:
        logger.error("jobs: process %d did not end after being killed", proc.pid)


async def _finish(task: asyncio.Future[None]) -> None:
    """Wait for clean-up that a second cancellation must not cut short."""
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.cancelled():
                break
            cancelled = True
    if cancelled:
        raise asyncio.CancelledError


async def _pump(stream: asyncio.StreamReader, log: RunLog) -> None:
    broken = False
    while data := await stream.read(65_536):
        if broken:
            continue  # Keep reading: a full pipe would stop the command.
        try:
            log.write(data)
        except OSError as exc:
            broken = True
            logger.error("jobs: a log could not be written: %s", exc.strerror)


def _why_not_started(exc: Exception, cwd: str) -> str:
    """Without the command: an error line is shown in lists."""
    if not os.path.isdir(cwd):
        return "Could not start: the working folder does not exist."
    if isinstance(exc, FileNotFoundError):
        return "Could not start: the program was not found."
    reason = exc.strerror if isinstance(exc, OSError) else None
    return f"Could not start: {reason or type(exc).__name__}."


async def execute(
    argv: Sequence[str],
    *,
    cwd: str,
    env: Mapping[str, str],
    log_file: Path,
    timeout_seconds: float,
    grace: float = STOP_SECONDS,
) -> Outcome:
    """Run *argv* and say how it ended. Cancelling this ends the process group first."""
    try:
        log = RunLog(log_file)
    except OSError as exc:
        return Outcome(FAILED, error=f"Could not start: no log file ({exc.strerror}).")
    try:
        try:
            proc = await _spawn(argv, cwd, env)
        except (OSError, ValueError) as exc:
            return Outcome(FAILED, error=_why_not_started(exc, cwd))
        assert proc.stdout is not None
        pump = asyncio.ensure_future(_pump(proc.stdout, log))
        try:
            async with asyncio.timeout(timeout_seconds):
                code = await _ended(proc)
        except TimeoutError:
            await _finish(asyncio.ensure_future(end_group(proc, grace)))
            return Outcome(
                TIMEOUT, proc.returncode, f"Stopped after {timeout_seconds:g} seconds (time limit)."
            )
        except asyncio.CancelledError:
            await _finish(asyncio.ensure_future(end_group(proc, grace)))
            raise
        finally:
            await asyncio.wait([pump], timeout=DRAIN_SECONDS)
            pump.cancel()
            await asyncio.gather(pump, return_exceptions=True)
        if code == 0:
            return Outcome(SUCCESS, 0)
        if code < 0:
            return Outcome(FAILED, code, f"Ended by signal {-code}.")
        return Outcome(FAILED, code, f"Exit code {code}.")
    finally:
        log.close()


# -- after a crash -----------------------------------------------------------------------------
def _marked(marks: set[bytes]) -> list[int]:
    """Processes that carry one of *marks*. Linux only: elsewhere none can be told apart."""
    found = []
    try:
        entries = os.listdir("/proc")
    except OSError:
        return []
    for entry in entries:
        if not entry.isdecimal() or int(entry) == os.getpid():
            continue
        try:
            with open(f"/proc/{entry}/environ", "rb") as handle:
                variables = handle.read().split(b"\0")
        except OSError:
            continue  # Gone, or not ours.
        if marks.intersection(variables):
            found.append(int(entry))
    return found


async def end_leftovers(marks: list[str], grace: float = STOP_SECONDS) -> int:
    """End what runs of an engine that was killed left behind; return how many were found.

    They would overlap with the next run, beyond every time limit.
    """
    wanted = {f"{RUN_MARK}={mark}".encode() for mark in marks}
    first = await asyncio.to_thread(_marked, wanted) if wanted else []
    left, number, deadline = first, signal.SIGTERM, asyncio.get_running_loop().time() + grace
    told: set[tuple[int, int]] = set()
    while left:
        for pid in left:
            if (pid, number) not in told:
                told.add((pid, number))
                with suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, number)
        if asyncio.get_running_loop().time() >= deadline:
            if number == signal.SIGKILL:
                logger.error("jobs: %d processes of interrupted runs did not end", len(left))
                break
            number = signal.SIGKILL
            deadline += grace
        await asyncio.sleep(_POLL_SECONDS)
        left = await asyncio.to_thread(_marked, wanted)
    return len(first)
