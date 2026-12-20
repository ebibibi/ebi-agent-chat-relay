"""Cross-backend contracts for the one-prompt CLIs."""

from __future__ import annotations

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
