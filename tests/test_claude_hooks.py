"""The Claude Code hooks in ``.claude/settings.json`` work in any checkout."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / ".claude" / "settings.json"
FORMATTER = ROOT / ".claude" / "hooks" / "format_python.py"
UGLY = "x = {  'a':1 }\n"

needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="hooks run in a POSIX shell")


def _command(event: str) -> str:
    return json.loads(SETTINGS.read_text(encoding="utf-8"))["hooks"][event][0]["hooks"][0][
        "command"
    ]


def _run(command: str, project: Path, event: dict[str, object]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", command],
        input=json.dumps(event),
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
        cwd=project,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Another person's checkout, in a folder whose name needs quoting."""
    project = tmp_path / "my checkout"
    (project / ".githooks").mkdir(parents=True)
    (project / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(FORMATTER, project / ".claude" / "hooks")
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    return project


def test_no_hook_names_a_home_directory():
    assert not re.search(r"/home/|/Users/|[A-Z]:\\\\", SETTINGS.read_text(encoding="utf-8"))


@needs_bash
def test_git_hooks_are_enabled_in_the_checkout_in_use(checkout):
    done = _run(_command("UserPromptSubmit"), checkout, {})
    assert done.returncode == 0, done.stderr
    configured = subprocess.run(
        ["git", "-C", str(checkout), "config", "--local", "core.hooksPath"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert configured.stdout.strip() == ".githooks"


@needs_bash
def test_a_project_without_git_hooks_is_left_alone(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    done = _run(_command("UserPromptSubmit"), tmp_path, {})
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
    assert "hooksPath" not in (tmp_path / ".git" / "config").read_text(encoding="utf-8")


@needs_bash
def test_an_edited_python_file_is_formatted(checkout):
    # The formatter uses the checkout's own environment.
    (checkout / ".venv").symlink_to(Path(sys.prefix), target_is_directory=True)
    file = checkout / "module.py"
    file.write_text(UGLY, encoding="utf-8")
    done = _run(_command("PostToolUse"), checkout, {"tool_input": {"file_path": str(file)}})
    assert done.returncode == 0, done.stderr
    assert file.read_text(encoding="utf-8") == 'x = {"a": 1}\n'


@needs_bash
def test_nothing_happens_without_an_environment_or_outside_the_checkout(checkout, tmp_path):
    inside, outside = checkout / "module.py", tmp_path / "other.py"
    for file in (inside, outside):
        file.write_text(UGLY, encoding="utf-8")
    command = _command("PostToolUse")
    done = _run(command, checkout, {"tool_input": {"file_path": str(inside)}})
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")

    (checkout / ".venv").symlink_to(Path(sys.prefix), target_is_directory=True)
    for event in (
        {"tool_input": {"file_path": str(outside)}},
        {"tool_input": {"file_path": str(checkout / "notes.md")}},
        {"tool_input": {}},
        {},
    ):
        done = _run(command, checkout, event)
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
    assert inside.read_text(encoding="utf-8") == UGLY
    assert outside.read_text(encoding="utf-8") == UGLY
