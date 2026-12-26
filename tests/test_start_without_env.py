"""``ccdb start`` in a folder without ``.env`` says how to go on."""

from __future__ import annotations

from pathlib import Path

import pytest

from claude_discord.cli import cmd_start


def _refusal(capsys: pytest.CaptureFixture[str], path: Path, mode: str | None = None) -> str:
    with pytest.raises(SystemExit) as stopped:
        cmd_start(path, mode=mode)
    assert stopped.value.code == 1
    return capsys.readouterr().err


def test_offers_the_console_that_needs_no_env_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    message = _refusal(capsys, Path(".env"))
    assert "No .env file found" in message
    assert "ccdb start --mode console" in message
    assert "ccdb setup" in message


def test_discord_mode_is_not_sent_to_the_console(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    message = _refusal(capsys, Path(".env"), "discord")
    assert "ccdb setup" in message
    assert "--mode console" not in message


@pytest.mark.parametrize("mode", [None, "console"])
def test_a_named_file_that_is_missing_is_a_wrong_path(tmp_path, capsys, mode):
    """Console mode refuses a named file too, so suggesting it would not help."""
    missing = tmp_path / "prod.env"
    message = _refusal(capsys, missing, mode)
    assert str(missing) in message
    assert "--env" in message
    assert "--mode console" not in message
