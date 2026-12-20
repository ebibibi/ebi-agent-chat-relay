"""Exercise the guard against real linked checkouts, without touching user notes."""

import subprocess
from pathlib import Path

import pytest

from claude_discord.vault_guard import check_vault
from claude_discord.worktree import WorktreeManager


def git(path: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(path), *args], check=True)


@pytest.fixture
def vault(tmp_path, monkeypatch):
    root = tmp_path / "notes"
    (root / "02_Contexts").mkdir(parents=True)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(root))
    git(root, "init", "-b", "main")
    git(root, "config", "user.email", "test@example.org")
    git(root, "config", "user.name", "Test")
    git(root, "commit", "--allow-empty", "-m", "start")
    return root


@pytest.mark.parametrize("suffix", ["", "-notes"])
def test_pending_then_integrated(vault, tmp_path, suffix):
    wt = tmp_path / f"wt-42{suffix}"
    branch = f"session/42{suffix}"
    git(vault, "worktree", "add", "-b", branch, str(wt))
    manager = WorktreeManager(str(tmp_path))
    assert not check_vault(42)
    (wt / "private.md").write_text("private")
    assert check_vault(42) == "vault_dirty"
    assert manager.cleanup_orphaned(set())[0].reason == "vault_dirty"
    git(wt, "add", ".")
    assert check_vault(42) == "vault_dirty"
    git(wt, "commit", "-m", "note")
    assert check_vault(42) == "vault_unmerged"
    assert not check_vault(4)
    assert not manager.cleanup_orphaned(set())[0].removed
    if not suffix:
        assert not manager.cleanup_for_thread(42).removed
    git(vault, "merge", "--ff-only", branch)
    assert not check_vault(42)
    assert manager.cleanup_orphaned(set())[0].removed
    git(vault, "switch", "-c", "other", "HEAD~1")
    assert check_vault(42) == "vault_unmerged"


def test_other_repo_and_unconfigured(vault, tmp_path, monkeypatch):
    wt = tmp_path / "wt-42"
    git(vault, "worktree", "add", "-b", "session/42", str(wt))
    git(wt, "commit", "--allow-empty", "-m", "local")
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path))
    assert not check_vault(42)
    (tmp_path / "02_Contexts").mkdir()
    git(tmp_path, "init", "-b", "main")
    git(
        tmp_path,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "--allow-empty",
        "-m",
        "start",
        "--author=Test <test@example.org>",
    )
    assert not check_vault(42)
    assert WorktreeManager(str(tmp_path)).cleanup_for_thread(42).removed


async def test_notice_without_cleanup_manager(vault, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from claude_discord.cogs._run_helper import _warn_vault

    wt = tmp_path / "linked notes"
    git(vault, "worktree", "add", "-b", "session/42-label", str(wt))
    (wt / "private.md").write_text("sensitive")
    surface = SimpleNamespace(thread_key=42, send_notice=AsyncMock())
    await _warn_vault(SimpleNamespace(surface=surface))
    notice = surface.send_notice.await_args.args[0]
    assert "session/42" in notice.body
    assert not any(
        value in notice.body for value in ("private", "sensitive", "labelled notes", str(wt))
    )


def test_git_failure_preserves_checkout(vault, tmp_path):
    wt = tmp_path / "wt-42"
    git(vault, "worktree", "add", "-b", "session/42", str(wt))
    wt.rename(tmp_path / "moved")
    assert check_vault(42) == "vault_unverified"


def test_no_configuration_never_runs_git(tmp_path, monkeypatch):
    from unittest.mock import patch

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("EBI_WORKSPACE_NOTES_FOLDER", raising=False)
    monkeypatch.delenv("CLAUDE_WORKSPACE_NOTES_FOLDER", raising=False)
    with patch("claude_discord.vault_guard._git") as run:
        assert check_vault(42) is None
        run.assert_not_called()


@pytest.mark.parametrize("namespace", ["refs/vault-ready/", "refs/ebi-workspace/ready/"])
async def test_queue_requires_exact_tips_and_still_blocks(vault, tmp_path, namespace):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from claude_discord.cogs._run_helper import _warn_vault

    wt = tmp_path / "wt-42"
    git(vault, "worktree", "add", "-b", "session/42", str(wt))
    git(wt, "commit", "--allow-empty", "-m", "save")
    tip = subprocess.check_output(["git", "-C", str(wt), "rev-parse", "HEAD"], text=True).strip()
    ref = namespace + tip
    git(vault, "update-ref", ref, "HEAD")
    assert check_vault(42) == "vault_unmerged"
    git(vault, "update-ref", ref, tip)
    assert check_vault(42) == "vault_queued"
    surface = SimpleNamespace(thread_key=42, send_notice=AsyncMock())
    await _warn_vault(SimpleNamespace(surface=surface))
    assert surface.send_notice.await_args.args[0].title == "Vault delivery pending"
    assert not WorktreeManager(str(tmp_path)).cleanup_for_thread(42).removed
    git(wt, "switch", "-c", "session/42-tasks")
    git(wt, "commit", "--allow-empty", "-m", "task")
    assert check_vault(42) == "vault_partial"
    git(vault, "update-ref", "refs/ebi-workspace/review/" + tip, tip)
    git(vault, "update-ref", "-d", ref)
    assert check_vault(42) == "vault_unmerged"
    (wt / "draft").write_text("pending")
    assert check_vault(42) == "vault_dirty"
