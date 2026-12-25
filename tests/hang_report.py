"""Say where a test is waiting before pytest stops it.

``faulthandler_timeout`` (pyproject.toml) ends a stuck test and prints the thread stacks. That
shows the line of a busy loop. A test that awaits something that never comes only shows
``select()``, because the suspended coroutines are not on any stack. This prints those.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from typing import Any

import pytest

#: Report before faulthandler ends the process, with time left to print.
REPORT_AT = 0.8


def _waiting_at(coro: Any) -> Iterator[str]:
    """Follow the chain of awaits from the task's coroutine to the innermost one."""
    while coro is not None:
        for prefix in ("cr", "gi", "ag"):
            frame = getattr(coro, f"{prefix}_frame", None)
            if frame is not None:
                code = frame.f_code
                yield f'  File "{code.co_filename}", line {frame.f_lineno} in {code.co_name}'
                break
        else:
            return
        coro = getattr(coro, "gi_yieldfrom" if prefix == "gi" else f"{prefix}_await", None)


def describe_tasks(loop: asyncio.AbstractEventLoop) -> str:
    lines = []
    for task in asyncio.all_tasks(loop):
        lines.append(f"Task {task.get_name()} is waiting at (innermost last):")
        lines.extend(_waiting_at(task.get_coro()))
    return "\n".join(lines)


@contextmanager
def report_if_stuck(request: pytest.FixtureRequest) -> Iterator[None]:
    """Print the waiting tasks to the real stderr when the test is close to its limit."""
    limit = float(request.config.getini("faulthandler_timeout") or 0)
    if limit <= 0:
        yield
        return
    loop = asyncio.get_running_loop()

    def report() -> None:
        # The process ends without a pytest summary, so captured output would be lost.
        capture: Any = request.config.pluginmanager.getplugin("capturemanager")
        text = f"\n{request.node.nodeid} is still running.\n{describe_tasks(loop)}"
        with capture.global_and_fixture_disabled() if capture else nullcontext():
            print(text, file=sys.stderr, flush=True)

    timer = loop.call_later(limit * REPORT_AT, report)
    try:
        yield
    finally:
        timer.cancel()
