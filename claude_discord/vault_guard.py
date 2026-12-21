"""Read-only checks for session notes missing from the configured Workspace."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .console.workspace import Workspace

REQUEST_PREFIXES = ("refs/vault-ready/", "refs/ebi-workspace/ready/")

#: More changed files than this is not a note-taking commit; leave it for review.
MAX_COMPARED_FILES = 50


@dataclass(frozen=True)
class VaultState:
    """Notes of one conversation that are not in the configured checkout."""

    reason: str
    #: (kind, branch, path, fingerprint) for everything the agent could still act on.
    #: Tips waiting in a delivery queue are left out: they need no action.
    outstanding: frozenset[tuple[str, str, str, str]] = frozenset()


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args],
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout


def check_vault(thread_id: int) -> str | None:
    """Why this conversation's notes are not all in the checkout; None when they are."""
    state = inspect_vault(thread_id)
    return state.reason if state else None


def inspect_vault(thread_id: int) -> VaultState | None:
    """Use the checkout the reader sees, independent of upstream and branch names."""
    root = Workspace.discover().root
    if root is None or not (root / ".git").exists():
        return None
    prefix = f"refs/heads/session/{thread_id}"
    try:
        # %(worktreepath) also works on Git versions without worktree list -z.
        records = _git(
            root,
            "for-each-ref",
            "--format=%(refname)%00%(objectname)%00%(worktreepath)%00",
            prefix,
            prefix + "-*",
        )
        if not records:
            return None
        head = _git(root, "rev-parse", "HEAD").strip().decode("ascii")
        dirty: set[tuple[str, str, str, str]] = set()
        # Include refs whose worktrees have already disappeared.
        pending: dict[str, tuple[str, str]] = {}
        for record in records.removesuffix(b"\0\n").split(b"\0\n"):
            ref, oid, raw_path = record.split(b"\0", 2)
            name = os.fsdecode(ref)
            if name != prefix and not name.startswith(prefix + "-"):
                continue
            branch = name.removeprefix("refs/heads/")
            path = os.fsdecode(raw_path)
            if path and (changes := _changes(Path(path))):
                dirty.add(("dirty", branch, path, changes))
            tip = oid.decode("ascii")
            if tip not in pending and not _in_checkout(root, head, tip):
                pending[tip] = (branch, path)
        if not pending and not dirty:
            return None
        requests = set(
            _git(
                root, "for-each-ref", "--format=%(refname) %(objectname)", *REQUEST_PREFIXES
            ).splitlines()
        )
        queued = {
            tip
            for tip in pending
            if any(f"{namespace}{tip} {tip}".encode() in requests for namespace in REQUEST_PREFIXES)
        }
        waiting = {
            ("commit", branch, path, tip)
            for tip, (branch, path) in pending.items()
            if tip not in queued
        }
        if dirty:
            reason = "vault_dirty"
        elif not queued:
            reason = "vault_unmerged"
        else:
            reason = "vault_partial" if waiting else "vault_queued"
        return VaultState(reason, frozenset(dirty | waiting))
    except (OSError, subprocess.SubprocessError, ValueError):
        return VaultState("vault_unverified")


def _in_checkout(root: Path, head: str, tip: str) -> bool:
    """Whether *tip*'s notes are already at *head*, even under another commit id."""
    if not _git(root, "rev-list", "-1", tip, "^" + head, "--"):
        return True
    base = _git(root, "merge-base", head, tip).strip().decode("ascii")
    fields = _git(root, "diff", "--no-renames", "--name-status", "-z", base, tip).split(b"\0")
    pairs = zip(fields[0::2], fields[1::2], strict=False)
    changes = [(status, os.fsdecode(name)) for status, name in pairs]
    if not changes or len(changes) > MAX_COMPARED_FILES:
        return False
    if all(_file_present(root, base, head, tip, *change) for change in changes):
        return True
    return _patches_applied(root, head, tip, [name for _, name in changes])


def _patches_applied(root: Path, head: str, tip: str, names: list[str]) -> bool:
    """Whether each commit was applied to *head* under another id, whatever came later.

    Limited to the changed files: comparing every commit of a long history takes too long.
    """
    if _git(root, "rev-list", "--merges", "-1", tip, "^" + head, "--"):
        return False
    paths = [f":(literal){name}" for name in names]
    spec = f"{head}...{tip}"
    return not _git(root, "rev-list", "--cherry-pick", "--right-only", "-1", spec, "--", *paths)


def _file_present(root: Path, base: str, head: str, tip: str, status: bytes, name: str) -> bool:
    """Compare each changed line, so a delivery that adds to newer notes still counts.

    Conservative: a line must occur at least as often at *head* as at *tip* when the
    session added it, and at most as often when the session removed it.
    """
    if status not in (b"A", b"M", b"D"):
        return False
    exists = bool(_git(root, "ls-tree", "-z", head, "--", f":(literal){name}"))
    if exists == (status == b"D"):
        return False
    if status == b"D":
        return True
    before = b"" if status == b"A" else _git(root, "cat-file", "blob", f"{base}:{name}")
    after = _git(root, "cat-file", "blob", f"{tip}:{name}")
    now = _git(root, "cat-file", "blob", f"{head}:{name}")
    if now == after:
        return True
    if b"\0" in after:
        return False
    old, new, current = (Counter(blob.splitlines()) for blob in (before, after, now))
    changed = [line for line in old | new if line.strip() and old[line] != new[line]]
    return bool(changed) and all(
        current[line] >= new[line] if new[line] > old[line] else current[line] <= new[line]
        for line in changed
    )


def _status(path: Path) -> bytes:
    options = ("--porcelain", "-z", "--no-renames", "--untracked-files=all")
    return _git(path, "status", *options, "--ignore-submodules=none")


def _changes(path: Path) -> str:
    """Fingerprint of the uncommitted edits in *path*; empty when it is clean.

    Built from file sizes and times. A full diff of an old checkout can take many seconds.
    """
    status = _status(path)
    if not status:
        return ""
    digest = hashlib.sha256(status)
    for entry in status.split(b"\0")[:-1]:
        with contextlib.suppress(OSError):  # Deleted: the status line already says so.
            info = (path / os.fsdecode(entry[3:])).lstat()
            digest.update(f"{info.st_size}:{info.st_mtime_ns};".encode())
    return digest.hexdigest()


def cleanup_blocker(main_repo: str, path: str) -> str | None:
    """Guard the actual checkout even when its directory has a misleading name."""
    root = Workspace.discover().root
    if root is None or Path(main_repo).resolve() != root:
        return None
    try:
        checkout = Path(path)
        if _status(checkout):
            return "vault_dirty"
        tip = _git(checkout, "rev-parse", "HEAD").strip().decode("ascii")
        if _git(root, "rev-list", "-1", tip, "^HEAD", "--"):
            return "vault_unmerged"
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return "vault_unverified"
    return None


async def vault_blocker(thread_id: int) -> str | None:
    return await asyncio.to_thread(check_vault, thread_id)
