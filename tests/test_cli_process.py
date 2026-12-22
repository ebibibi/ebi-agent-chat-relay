"""Cross-backend contracts for the one-prompt CLIs."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from claude_code_core.antigravity_runner import AntigravityRunner
from claude_code_core.codex_runner import CodexRunner
from claude_code_core.pi_runner import PiRunner


@pytest.mark.parametrize("runner_class", [AntigravityRunner, CodexRunner, PiRunner])
async def test_interrupt_escalates_and_reaps_a_stuck_child(runner_class: type) -> None:
    runner = runner_class()
    child = Mock(returncode=None)
    child.wait = AsyncMock(side_effect=[TimeoutError, TimeoutError, 0])
    runner._process = child
    await runner.interrupt()
    assert runner._interrupt_requested
    if os.name == "nt":
        assert child.terminate.call_count == 2
    else:
        child.send_signal.assert_called_once_with(signal.SIGINT)
        child.terminate.assert_called_once_with()
    child.kill.assert_called_once_with()
    assert child.wait.await_count == 3


@pytest.mark.parametrize("runner_class", [AntigravityRunner, CodexRunner, PiRunner])
def test_non_claude_children_skip_the_claude_overlay(
    runner_class: type, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    overlay = tmp_path / "env"
    overlay.write_text("TEST_OVERLAY=claude\n")
    monkeypatch.setenv("CCDB_CLI_ENV_FILE", str(overlay))
    monkeypatch.setenv("CCDB_API_SECRET", "inherited")
    monkeypatch.delenv("TEST_OVERLAY", raising=False)
    assert "CCDB_API_SECRET" not in runner_class()._build_env()
    env = runner_class(api_port=1234, api_secret="turn", thread_id=42)._build_env()
    assert "TEST_OVERLAY" not in env
    assert env["CCDB_API_URL"] == "http://127.0.0.1:1234"
    assert env["CCDB_API_SECRET"] == "turn"
    assert env["DISCORD_THREAD_ID"] == "42"


@pytest.mark.parametrize("runner_class", [AntigravityRunner, CodexRunner, PiRunner])
def test_clone_preserves_settings_but_starts_a_fresh_turn(runner_class: type) -> None:
    settings = dict(
        command="custom",
        model="chosen",
        permission_mode="plan",
        working_dir="/work",
        timeout_seconds=31,
        allowed_tools=["Read"],
        api_port=1234,
        api_secret="turn",
        thread_id=42,
        images=[],
        effort="high",
        dangerously_skip_permissions=True,
    )
    runner = runner_class(**settings, append_system_prompt="original")
    runner.execution_mode = "bwrap"
    runner.execution_served = "bwrap"
    runner._process = Mock()
    runner._interrupt_requested = True
    clone = runner.clone()
    for key, value in settings.items():
        assert getattr(clone, key) == value
    assert clone.execution_mode == "bwrap"
    assert clone._process is None and not clone._interrupt_requested
    assert clone.execution_served is None
    reset = runner.clone(
        model="", working_dir=None, thread_id=0, effort=None, append_system_prompt=""
    )
    assert (reset.model, reset.working_dir, reset.thread_id, reset.effort) == ("", None, 0, None)
    if runner_class is AntigravityRunner:
        assert not hasattr(reset, "append_system_prompt")
    else:
        assert clone.append_system_prompt == "original"
        assert reset.append_system_prompt == ""


@pytest.mark.parametrize(
    ("runner_class", "terminal"),
    [
        (AntigravityRunner, b'{"event":"result","result":{"status":"SUCCESS"}}'),
        (CodexRunner, b'{"type":"turn.completed","usage":{}}'),
        (PiRunner, b'{"type":"agent_settled"}'),
    ],
)
@pytest.mark.parametrize("stuck_on", ["stdout", "exit"])
async def test_timeout_is_only_an_error_before_a_result(runner_class, terminal, stuck_on):
    runner = runner_class()
    child = runner._process = Mock(returncode=None)
    child.wait = AsyncMock(side_effect=TimeoutError)
    end = TimeoutError if stuck_on == "stdout" else b""
    child.stdout.readline = AsyncMock(side_effect=[end])
    with pytest.raises(TimeoutError):
        _ = [event async for event in runner._read_stream()]

    child.stdout.readline = AsyncMock(side_effect=[terminal, end])
    events = [event async for event in runner._read_stream()]
    assert [(e.is_complete, e.error) for e in events] == [(True, None)]
    assert child.wait.await_count == (2 if stuck_on == "exit" else 0)


@pytest.mark.parametrize("runner_class", [PiRunner, AntigravityRunner])
@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ([], (None, None, None)),
        ([(0, 0, 0)], (0, None, None)),
        ([(12, 4, 7), (None, 1, None), (3, 2, 5)], (12, 7, 12)),
    ],
)
async def test_turn_totals_preserve_missing_and_zero_counts(runner_class, counts, expected):
    lines = []
    if runner_class is PiRunner:
        for inputs, outputs, cached in counts:
            usage = {"input": inputs, "output": outputs, "cacheRead": cached}
            message = {"role": "assistant", "usage": usage}
            lines.append({"type": "message_end", "message": message})
        lines.append({"type": "agent_settled"})
    else:
        for inputs, outputs, cached in counts:
            usage = {"input_tokens": inputs, "output_tokens": outputs, "cache_read_tokens": cached}
            step = {"step_type": "agent_response", "state": "DONE", "usage": usage}
            lines.append({"event": "step_update", "step_update": step})
        lines.append({"event": "result", "result": {"status": "SUCCESS"}})
    runner = runner_class()
    runner._read_line = AsyncMock(side_effect=[json.dumps(line) for line in lines] + [""])
    *messages, result = [event async for event in runner._read_stream()]
    assert [(m.input_tokens, m.output_tokens, m.cache_read_tokens) for m in messages] == counts
    assert result.is_complete and result.error is None
    assert (result.input_tokens, result.output_tokens, result.cache_read_tokens) == expected
