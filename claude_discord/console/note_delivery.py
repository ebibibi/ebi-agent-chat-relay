"""Notes that were written but have not reached the notes folder yet.

A notes folder may have a delivery queue in front of it: an agent commits its notes in a
worktree and reserves the commit, and one consumer brings it into the folder when nothing is in
the way. An unsaved edit to the same file can hold that back for hours, during which the folder
(and every screen that reads it) shows the old text. The reservations are plain Git refs, the
convention ``vault_guard`` and ``workspace_adapter`` already read::

    refs/vault-ready/<commit>, refs/ebi-workspace/ready/<commit>    waiting its turn
    refs/ebi-workspace/review/<commit>                              stopped, someone must look

This module only reads them. A folder without Git or without a queue has nothing to say.
"""

from __future__ import annotations

import logging
import re
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..timestamps import format_timestamp
from ..vault_guard import REQUEST_PREFIXES

logger = logging.getLogger(__name__)

WAITING = "waiting"
REVIEW = "review"
REVIEW_PREFIX = "refs/ebi-workspace/review/"
#: The queue is read at most this often; a screen may be a little behind it.
CACHE_SECONDS = 30.0
GIT_TIMEOUT = 10.0
#: Newest reservations looked into, and notes of one of them.
MAX_REQUESTS = 200
MAX_FILES = 200
#: path → (added lines, removed lines)
Written = dict[str, tuple[list[str], list[str]]]
_COMMIT = re.compile(r"[0-9a-f]{40,64}")


def _git(root: Path, *args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        ["git", "--no-optional-locks", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT,
        check=True,
    ).stdout


def _requests(root: Path) -> list[tuple[str, str, str]]:
    """``(state, commit, committed at)`` of the reservations outside the folder's history,
    newest first."""
    out = []
    listing = _git(
        root,
        "for-each-ref",
        "--no-merged=HEAD",
        "--sort=-committerdate",
        f"--count={MAX_REQUESTS}",
        "--format=%(refname)%09%(objectname)%09%(objecttype)%09%(committerdate:unix)",
        *REQUEST_PREFIXES,
        REVIEW_PREFIX,
    )
    for line in listing.splitlines():
        ref, commit, kind, at = line.split("\t")
        if kind == "commit" and _COMMIT.fullmatch(commit):
            moment = format_timestamp(datetime.fromtimestamp(int(at), UTC))
            out.append((REVIEW if ref.startswith(REVIEW_PREFIX) else WAITING, commit, moment))
    return out


def _written(root: Path, commit: str) -> Written:
    """path → (added lines, removed lines) of the notes *commit* changes since it left the
    folder's history."""
    text = _git(
        root,
        "-c",
        "core.quotepath=off",
        "diff",
        "--no-color",
        "--no-ext-diff",
        "--no-renames",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "--unified=0",
        f"HEAD...{commit}",
        "--",
        "*.md",
    )
    out: Written = {}
    lines: tuple[list[str], list[str]] | None = None
    header, old = True, ""
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            header, lines = True, None
        elif header and line.startswith("--- "):
            old = line[4:]
        elif header and line.startswith("+++ "):
            name = old if line[4:] == "/dev/null" else line[4:]
            # Git ends a name that has a space with a tab, and quotes a name with a control
            # character, which no note has.
            if name[:2] in ("a/", "b/") and len(out) < MAX_FILES:
                lines = out.setdefault(name[2:].rstrip("\t"), ([], []))
        elif line.startswith("@@"):
            header = False
        elif not header and lines and line[:1] in ("+", "-") and line[1:].strip():
            lines[line[0] == "-"].append(line[1:].rstrip())
    return out


def _lines(root: Path, path: str) -> set[str] | None:
    """The lines of the note as it is on disk, which is what every screen reads."""
    note = root / path
    try:
        if not note.resolve().is_relative_to(root.resolve()):
            return None
        text = note.read_text(encoding="utf-8", errors="replace")
    except (OSError, RuntimeError):
        return None
    return {line.rstrip() for line in text.splitlines()}


def _arrived(change: tuple[list[str], list[str]], now: set[str] | None) -> bool:
    """Whether the folder's note already says what the update writes. The same text can arrive
    another way, and its reservation is kept for the record."""
    added, removed = change
    if added:
        return now is not None and all(line in now for line in added)
    return now is None or not any(line in now for line in removed)


def read(root: Path, known: dict[str, Written] | None = None) -> dict[str, dict[str, Any]]:
    """Vault path → ``{"state", "since", "commit"}`` of the updates not in the folder yet.

    With several reservations for a note the newest one is named, ``since`` is the oldest, and
    one that needs a look decides the state. *known* keeps what each commit writes between
    reads: a commit never changes.
    """
    known = {} if known is None else known
    found: list[tuple[str, str, str, Written]] = []
    for state, commit, at in _requests(root):
        if commit not in known:
            try:
                known[commit] = _written(root, commit)
            except subprocess.CalledProcessError:
                logger.info("note delivery: reservation %s cannot be compared", commit[:12])
                known[commit] = {}
        found.append((state, commit, at, known[commit]))
    for commit in known.keys() - {commit for _, commit, _, _ in found}:
        del known[commit]
    if not found:
        return {}
    now = {path: _lines(root, path) for *_, files in found for path in files}
    out: dict[str, dict[str, Any]] = {}
    for state, commit, at, files in found:  # newest first
        for path, change in files.items():
            if _arrived(change, now[path]):
                continue
            entry = out.setdefault(path, {"state": state, "since": at, "commit": commit})
            entry["since"] = min(entry["since"], at)
            if state == REVIEW:
                entry["state"] = REVIEW
    return out


class NoteDelivery:
    """The queue of one notes folder, read at most every :data:`CACHE_SECONDS`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._known: dict[str, Written] = {}
        self._cached: tuple[Path, float, dict[str, dict[str, Any]]] | None = None

    def pending(self, root: Path | None) -> dict[str, dict[str, Any]]:
        if root is None or not (root / ".git").exists():
            return {}
        with self._lock:
            cached = self._cached
            if cached and cached[0] == root and time.monotonic() - cached[1] < CACHE_SECONDS:
                return cached[2]
            if cached and cached[0] != root:
                self._known.clear()
            try:
                found = read(root, self._known)
            except (OSError, subprocess.SubprocessError, ValueError):
                logger.warning("note delivery: the queue is unreadable", exc_info=True)
                found = {}
            self._cached = (root, time.monotonic(), found)
            return found


def waiting_diff(root: Path, path: str, commit: str) -> str:
    """What the waiting update changes in *path*, as a unified diff."""
    try:
        text = _git(
            root,
            "--literal-pathspecs",
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--unified=2",
            f"HEAD...{commit}",
            "--",
            path,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return text
