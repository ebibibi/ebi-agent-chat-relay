"""Workspace delivery uses only a trusted local plugin."""

from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from claude_discord.workspace_adapter import register_workspace_delivery


@pytest.mark.parametrize("owner", ["", "external", "true"])
def test_no_manual_bypass(monkeypatch: pytest.MonkeyPatch, owner: str) -> None:
    monkeypatch.setenv("CCDB_WORKSPACE_CONSUMER", owner)
    register = Mock()
    register_workspace_delivery(register)
    register.assert_not_called()


@pytest.fixture
def job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mock:
    root = tmp_path / "plugin space"
    (root / "scripts").mkdir(parents=True)
    vault = tmp_path / "vault"
    subprocess.run(["git", "init", "-q", str(vault)], check=True)
    monkeypatch.setenv("CCDB_WORKSPACE_CONSUMER", "console")
    monkeypatch.setenv("CCDB_WORKSPACE_PLUGIN_ROOT", str(root))
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(vault))
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "sentinel")
    monkeypatch.setenv("DISCORD_THREAD_ID", "42")
    script = root / "scripts/deliver.sh"
    missing = Mock()
    register_workspace_delivery(missing)
    missing.assert_not_called()
    script.touch()
    register = Mock()
    register_workspace_delivery(register)
    script.unlink()
    assert register.call_args.args[0] == "workspace-delivery"
    assert register.call_args.kwargs["enabled"]
    return register.call_args.args[1]


async def test_transitions(job: Mock, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    assert await job() == "failed"
    assert await job() == "failed"
    assert caplog.text.count("unavailable") == 1
    script = tmp_path / "plugin space/scripts/deliver.sh"
    for status, code, reason in [
        ("pending", 1, "pending"),
        ("conflict", 1, "conflict"),
        ("disabled", 1, "stopped"),
        ("drained", 1, "unavailable"),
        ("pending", 2, "unavailable"),
        ("drained", 0, "drained"),
        ("sentinel", 0, "unavailable"),
    ]:
        script.write_text(
            """
set -eu
test "$#" = 1 && test "$1" = drain || exit 2
test "$EBI_WORKSPACE_DELIVERY" = consumer
test -z "${DISCORD_BOT_TOKEN-}${DISCORD_THREAD_ID-}"
echo sentinel >&2
"""
            + f"""echo '{{"status":"{status}"}}'
exit {code}
"""
        )
        assert await job() == {"drained": "success", "unavailable": "failed"}.get(reason, "pending")
        assert reason in caplog.messages[-1]
    assert "sentinel" not in caplog.text
    assert str(tmp_path) not in caplog.text


async def test_cancel(job: Mock, tmp_path: Path) -> None:
    pid = tmp_path / "pid"
    (tmp_path / "plugin space/scripts/deliver.sh").write_text(f'echo $$ > "{pid}"\nexec sleep 30')
    task = asyncio.create_task(job())
    async with asyncio.timeout(3):
        while not pid.exists() or not pid.read_text().strip():
            await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


@pytest.mark.parametrize("conflict", [False, True])
async def test_installed_plugin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    conflict: bool,
) -> None:
    """Opt-in compatibility check against an operator-supplied installation."""
    plugin = os.getenv("TEST_WORKSPACE_PLUGIN_ROOT")
    if not plugin:
        pytest.skip("requires an explicitly trusted Workspace installation")
    vault, source = tmp_path / "notes", tmp_path / "session"
    path = Path("02_Contexts/demo/status.md")
    (vault / path.parent).mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CCDB_WORKSPACE_CONSUMER", "console")
    monkeypatch.setenv("CCDB_WORKSPACE_PLUGIN_ROOT", plugin)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(vault))
    monkeypatch.setenv("EBI_WORKSPACE_BRANCH", "main")
    env = {
        k: os.environ[k]
        for k in ("PATH", "HOME", "EBI_WORKSPACE_NOTES_FOLDER", "EBI_WORKSPACE_BRANCH")
    }
    env["EBI_WORKSPACE_DELIVERY"] = "queue"

    def git(cwd: Path, *args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=cwd, env=env, text=True).strip()

    git(vault, "init", "-b", "main")
    git(vault, "config", "user.name", "Test")
    git(vault, "config", "user.email", "test@example.invalid")
    (vault / path).write_text("base\n")
    git(vault, "add", ".")
    git(vault, "commit", "-m", "base")
    register = Mock()
    register_workspace_delivery(register)
    handler = register.call_args.args[1]
    assert await handler() == "success"
    git(vault, "worktree", "add", "-b", "session/demo", str(source))
    (source / path).write_text("change\n")
    git(source, "commit", "-am", "change")
    tip = git(source, "rev-parse", "HEAD")
    command = ["bash", str(Path(plugin) / "scripts/deliver.sh")]
    subprocess.run([*command, tip], cwd=source, env=env, check=True)

    def status() -> int:
        return subprocess.run([*command, "status", tip], cwd=source, env=env).returncode

    git(vault, "update-ref", "refs/vault-ready/example", "HEAD")
    assert await handler() == "pending"
    assert "stopped" in caplog.messages[-1]
    assert status() == 8
    git(vault, "update-ref", "-d", "refs/vault-ready/example")
    git(vault, "update-ref", "refs/ebi-workspace/review/old", "HEAD")
    (vault / path).write_text("other\n")
    assert await handler() == "pending"
    assert status() == 8
    assert "pending" in caplog.messages[-1]
    assert (vault / path).read_text() == "other\n"
    if conflict:
        git(vault, "commit", "-am", "other")
        assert await handler() == "pending"
        assert "conflict" in caplog.messages[-1]
        assert status() == 1
        assert (vault / path).read_text() == "other\n"
    else:
        (vault / path).write_text("base\n")
        assert await handler() == "success"
        assert status() == 0
        assert (vault / path).read_text() == "change\n"


async def test_deadline(
    job: Mock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr("claude_discord.workspace_adapter.DRAIN_SECONDS", 0.15)
    (tmp_path / "plugin space/scripts/deliver.sh").write_text("exec sleep 10")
    for _ in range(2):
        assert await job() == "failed"
    assert caplog.text.count("unavailable") == 1


async def test_script_outside_installation(job: Mock, tmp_path: Path) -> None:
    outside = tmp_path / "vault/deliver.sh"
    outside.write_text("""echo '{"status":"drained"}'""")
    (tmp_path / "plugin space/scripts/deliver.sh").symlink_to(outside)
    assert await job() == "failed"
