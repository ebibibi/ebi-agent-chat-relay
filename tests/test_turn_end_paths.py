"""Every way a turn can end must settle the parent's turn-end report.

``report_turn_end`` was first wired only into the terminal return of
``_run_turn``. A turn that crashed, or that asked a question on a surface
without Discord UI (the Console), returned earlier: the parent heard nothing,
and the stale expectation made the *next* turn — possibly one the human
started — report instead. A cancelled turn must at least forget it.
"""

from __future__ import annotations

import asyncio
import contextlib
from unittest.mock import MagicMock

import pytest

from claude_code_core.memory_surface import MemorySurface
from claude_discord.claude.types import AskOption, AskQuestion, MessageType, StreamEvent
from claude_discord.cogs._run_helper import run_claude_with_config
from claude_discord.cogs.run_config import RunConfig
from claude_discord.ext import parent_notify
from claude_discord.ext.parent_notify import report_turn_end, set_turn_end_reporter


@pytest.fixture
def reports():
    calls: list[int] = []

    async def report(thread_id: int) -> str:
        calls.append(thread_id)
        return "sent"

    parent_notify._expecting.clear()
    set_turn_end_reporter(report)
    yield calls
    set_turn_end_reporter(None)
    parent_notify._expecting.clear()


def _runner(run) -> MagicMock:
    runner = MagicMock()
    runner.working_dir = "/tmp/example"
    runner.model = "test-model"
    runner.run = run
    runner.clone = MagicMock(return_value=runner)
    return runner


async def test_a_turn_that_crashes_is_reported(reports) -> None:
    async def boom(*args, **kwargs):
        raise RuntimeError("stream blew up")
        yield  # pragma: no cover

    surface = MemorySurface()
    await run_claude_with_config(RunConfig(surface=surface, runner=_runner(boom), prompt="go"))

    assert reports == [surface.thread_key]
    assert await report_turn_end(surface.thread_key) == "not_expected"


async def test_a_question_asked_on_the_console_is_reported(reports) -> None:
    ask = AskQuestion(question="Which one?", options=[AskOption(label="A")])

    async def asks(*args, **kwargs):
        yield StreamEvent(message_type=MessageType.SYSTEM, session_id="s1")
        yield StreamEvent(message_type=MessageType.ASSISTANT, ask_questions=[ask])
        yield StreamEvent(message_type=MessageType.RESULT, is_complete=True, session_id="s1")

    runner = _runner(asks)

    async def interrupt() -> None:
        return None

    runner.interrupt = interrupt
    surface = MemorySurface()
    await run_claude_with_config(RunConfig(surface=surface, runner=runner, prompt="go"))

    assert reports == [surface.thread_key]


async def test_a_cancelled_turn_forgets_the_expectation(reports) -> None:
    started = asyncio.Event()

    async def hangs(*args, **kwargs):
        started.set()
        await asyncio.sleep(3600)
        yield  # pragma: no cover

    surface = MemorySurface()
    task = asyncio.create_task(
        run_claude_with_config(RunConfig(surface=surface, runner=_runner(hangs), prompt="go"))
    )
    await started.wait()
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task

    # Nothing left over for a later turn the human starts to report by mistake.
    assert surface.thread_key not in parent_notify._expecting
    assert reports == []
