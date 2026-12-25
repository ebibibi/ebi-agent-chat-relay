"""Note updates waiting in front of the notes folder (#2450), on a real Git folder."""

import subprocess
from pathlib import Path

import pytest

from claude_discord.console import note_delivery as nd
from claude_discord.console import thread_notes
from claude_discord.console.thread_notes import changed_notes
from claude_discord.console.vault import Vault
from tests.test_console_thread_notes import _transcript, git, tool

STATUS = "02_Contexts/Work/status.md"
NEW = "02_Contexts/Work/日記 2026.md"
READY = "refs/ebi-workspace/ready/"


def out(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    (root / "02_Contexts/Work").mkdir(parents=True)
    (root / STATUS).write_text("# Work\n\nold\nlast\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    return root


def reserve(root, prefix, files, when="2026-01-02T00:00:00Z"):
    """Commit *files* in a worktree and reserve the commit, as an agent does."""
    tree = root.parent / f"tree-{len(list(root.parent.iterdir()))}"
    git(root, "worktree", "add", "-q", "--detach", str(tree))
    for path, text in files.items():
        if text is None:
            (tree / path).unlink()
        else:
            (tree / path).write_text(text, encoding="utf-8")
    git(tree, "add", "-A")
    git(tree, "commit", "-qm", "notes", when=when)
    commit = out(tree, "rev-parse", "HEAD")
    git(root, "update-ref", prefix + commit, commit)
    return commit


def test_a_folder_without_a_queue_says_nothing(vault, tmp_path):
    assert nd.NoteDelivery().pending(None) == {}
    assert nd.NoteDelivery().pending(tmp_path) == {}
    assert nd.NoteDelivery().pending(vault) == {}


def test_waiting_and_stopped_updates(vault):
    first = reserve(vault, READY, {STATUS: "# Work\n\nnew\nlast\n", NEW: "-- a\n++ b\n"})
    found = nd.read(vault)
    assert found == {
        STATUS: {"state": "waiting", "since": "2026-01-02T00:00:00Z", "commit": first},
        NEW: {"state": "waiting", "since": "2026-01-02T00:00:00Z", "commit": first},
    }
    assert "-old" in nd.waiting_diff(vault, STATUS, first)
    second = reserve(
        vault,
        "refs/ebi-workspace/review/",
        {STATUS: "# Work\n\nother\nlast\n"},
        "2026-01-03T00:00:00Z",
    )
    status = nd.read(vault)[STATUS]
    assert status == {"state": "review", "since": "2026-01-02T00:00:00Z", "commit": second}


def test_what_arrived_is_not_waiting(vault):
    reserve(vault, "refs/vault-ready/", {STATUS: "# Work\n\nnew\nlast\n"})
    assert STATUS in nd.read(vault)
    # The same text came another way, next to someone else's line.
    (vault / STATUS).write_text("# Work\n\nnew\nmore\nlast\n", encoding="utf-8")
    assert nd.read(vault) == {}
    git(vault, "commit", "-qam", "saved")
    # Merged with its commit, and edited again afterwards.
    commit = reserve(vault, READY, {NEW: "one\n"})
    git(vault, "merge", "-q", commit)
    (vault / NEW).write_text("two\n", encoding="utf-8")
    git(vault, "commit", "-qam", "later")
    assert nd.read(vault) == {}


def test_a_removed_line_and_a_removed_note(vault):
    reserve(vault, READY, {STATUS: "# Work\n\nlast\n"})
    assert STATUS in nd.read(vault)
    (vault / STATUS).write_text("# Work\n\nlast\n", encoding="utf-8")
    git(vault, "commit", "-qam", "saved")
    assert nd.read(vault) == {}
    reserve(vault, READY, {STATUS: None})
    assert STATUS in nd.read(vault)
    git(vault, "rm", "-q", STATUS)
    git(vault, "commit", "-qm", "gone")
    assert nd.read(vault) == {}


def test_the_queue_is_read_once_in_a_while(vault, monkeypatch):
    queue = nd.NoteDelivery()
    assert queue.pending(vault) == {}
    reserve(vault, READY, {STATUS: "new\n"})
    assert queue.pending(vault) == {}
    monkeypatch.setattr(nd, "CACHE_SECONDS", 0)
    assert STATUS in queue.pending(vault)
    monkeypatch.setattr(nd, "_requests", lambda root: _broken())
    assert queue.pending(vault) == {}


def _broken():
    raise OSError("unreadable")


def test_a_thread_shows_what_it_wrote_before_it_arrives(vault, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(thread_notes, "ambient_home", lambda backend: home)
    reserve(vault, READY, {STATUS: "# Work\n\nnew\nlast\n", NEW: "fresh\n"})
    tree = "/somewhere/else"
    writes = [tool("Edit", {"file_path": f"{tree}/{p}"}) for p in (STATUS, NEW)]
    _transcript(home, "abc-1", writes)
    v = Vault(vault, tmp_path / "exclude.txt")
    since = "2026-01-01T12:00:00Z"
    assert changed_notes(v, "abc-1", "claude", since) == []  # as if it wrote nothing
    notes = changed_notes(v, "abc-1", "claude", since, None, nd.read(vault))
    assert [(n["path"], n["status"], n["delivery"]) for n in notes] == [
        (STATUS, "modified", "waiting"),
        (NEW, "added", "waiting"),
    ]
    assert "+new" in notes[0]["diff"] and "+fresh" in notes[1]["diff"]
    v.save_excludes("02_Contexts/\n")
    assert changed_notes(v, "abc-1", "claude", since, None, nd.read(vault)) == []
