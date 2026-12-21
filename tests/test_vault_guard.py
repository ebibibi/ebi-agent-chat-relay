"""Exercise the guard against real linked checkouts, without touching user notes."""

import subprocess
from pathlib import Path

import pytest

from claude_discord.vault_guard import check_vault, inspect_vault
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
def test_queue_requires_exact_tips_and_still_blocks(vault, tmp_path, namespace):
    wt = tmp_path / "wt-42"
    git(vault, "worktree", "add", "-b", "session/42", str(wt))
    git(wt, "commit", "--allow-empty", "-m", "save")
    tip = subprocess.check_output(["git", "-C", str(wt), "rev-parse", "HEAD"], text=True).strip()
    ref = namespace + tip
    git(vault, "update-ref", ref, "HEAD")
    assert check_vault(42) == "vault_unmerged"
    git(vault, "update-ref", ref, tip)
    assert check_vault(42) == "vault_queued"
    assert not inspect_vault(42).outstanding
    assert not WorktreeManager(str(tmp_path)).cleanup_for_thread(42).removed
    git(wt, "switch", "-c", "session/42-tasks")
    git(wt, "commit", "--allow-empty", "-m", "task")
    assert check_vault(42) == "vault_partial"
    git(vault, "update-ref", "refs/ebi-workspace/review/" + tip, tip)
    git(vault, "update-ref", "-d", ref)
    assert check_vault(42) == "vault_unmerged"
    (wt / "draft").write_text("pending")
    assert check_vault(42) == "vault_dirty"


LOG = "02_Contexts/log.md"


@pytest.fixture
def noted(vault, tmp_path):
    """A shared log, and a session branch that appended to it and closed a task."""
    (vault / LOG).write_text("# Log\n- [ ] task\n")
    git(vault, "add", ".")
    git(vault, "commit", "-m", "log")
    wt = tmp_path / "wt-42"
    git(vault, "worktree", "add", "-b", "session/42", str(wt))
    (wt / LOG).write_text("# Log\n- [x] task\nmine\n")
    git(wt, "commit", "-am", "note")
    return vault


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("# Log\n- [x] task\nother session\nmine\nlater\n", None),
        ("# Log\n- [x] task\nother session\n", "vault_unmerged"),
        ("# Log\n- [ ] task\nmine\n", "vault_unmerged"),
        ("# Log\n- [ ] task\n- [x] task\nmine\n", "vault_unmerged"),
    ],
)
def test_content_delivered_under_another_commit(noted, tmp_path, text, expected):
    (noted / LOG).write_text(text)
    git(noted, "commit", "-am", "delivered")
    assert check_vault(42) == expected
    # Ancestry still decides whether a checkout may be deleted.
    assert not WorktreeManager(str(tmp_path)).cleanup_for_thread(42).removed


def test_cherry_picked_note_stays_delivered_after_later_edits(noted):
    git(noted, "cherry-pick", "-x", "session/42")
    (noted / LOG).write_text("# Log\nrewritten\n")
    git(noted, "commit", "-am", "later")
    # -x changes the message only; the patch is the same.
    assert check_vault(42) is None


def test_uncommitted_text_in_the_checkout_is_not_delivered(noted):
    (noted / LOG).write_text("# Log\n- [x] task\nmine\n")
    assert check_vault(42) == "vault_unmerged"


def test_new_deleted_and_binary_files(vault, tmp_path):
    (vault / "old.md").write_text("old\n")
    git(vault, "add", ".")
    git(vault, "commit", "-m", "old")
    wt = tmp_path / "wt-42"
    git(vault, "worktree", "add", "-b", "session/42", str(wt))
    (wt / "old.md").unlink()
    (wt / "日本 [語].md").write_text("新規\n")
    (wt / "a.png").write_bytes(b"\0one")
    git(wt, "add", "-A")
    git(wt, "commit", "-m", "files")
    (vault / "日本 [語].md").write_text("新規\n追記\n")
    (vault / "a.png").write_bytes(b"\0two")
    git(vault, "rm", "-q", "old.md")
    git(vault, "add", "-A")
    git(vault, "commit", "-m", "partly")
    assert check_vault(42) == "vault_unmerged"
    (vault / "a.png").write_bytes(b"\0one")
    git(vault, "commit", "-am", "all")
    assert check_vault(42) is None
