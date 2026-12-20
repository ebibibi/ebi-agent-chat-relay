"""Read-only checks for session notes missing from the configured Workspace."""

from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path

from .console.workspace import Workspace

REQUEST_PREFIXES = ("refs/vault-ready/", "refs/ebi-workspace/ready/")

WARNINGS = {
    "vault_queued": "All pending session tips have delivery requests. Integration is unverified.",
    "vault_partial": "Only some pending branches have delivery requests. Check the others.",
    "vault_dirty": "A session checkout contains uncommitted notes.",
    "vault_unmerged": "A session branch has commits outside the configured Vault checkout.",
    "vault_unverified": "Git could not verify the session notes.",
}


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args],
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout


def check_vault(thread_id: int) -> str | None:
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
        refs = []
        for record in records.removesuffix(b"\0\n").split(b"\0\n"):
            ref, oid, path = record.split(b"\0", 2)
            name = os.fsdecode(ref)
            if name == prefix or name.startswith(prefix + "-"):
                refs.append(oid.decode("ascii"))
                if path and _dirty(Path(os.fsdecode(path))):
                    return "vault_dirty"
        # Include refs whose worktrees have already disappeared.
        if refs:
            head = _git(root, "rev-parse", "HEAD").strip().decode("ascii")
            pending = {tip for tip in refs if _git(root, "rev-list", "-1", tip, "^" + head, "--")}
            if not pending:
                return None
            requests = set(
                _git(
                    root, "for-each-ref", "--format=%(refname) %(objectname)", *REQUEST_PREFIXES
                ).splitlines()
            )
            queued = {
                tip
                for tip in pending
                if any(f"{prefix}{tip} {tip}".encode() in requests for prefix in REQUEST_PREFIXES)
            }
            if queued:
                return "vault_queued" if queued == pending else "vault_partial"
            return "vault_unmerged"
    except (OSError, subprocess.SubprocessError, ValueError):
        return "vault_unverified"
    return None


def _dirty(path: Path) -> bool:
    return bool(
        _git(path, "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none")
    )


def cleanup_blocker(main_repo: str, path: str) -> str | None:
    """Guard the actual checkout even when its directory has a misleading name."""
    root = Workspace.discover().root
    if root is None or Path(main_repo).resolve() != root:
        return None
    try:
        checkout = Path(path)
        if _dirty(checkout):
            return "vault_dirty"
        tip = _git(checkout, "rev-parse", "HEAD").strip().decode("ascii")
        if _git(root, "rev-list", "-1", tip, "^HEAD", "--"):
            return "vault_unmerged"
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return "vault_unverified"
    return None


async def vault_blocker(thread_id: int) -> str | None:
    return await asyncio.to_thread(check_vault, thread_id)
