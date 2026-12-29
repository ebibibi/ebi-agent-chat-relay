"""Read any note in the Ebi Workspace vault, minus what its owner excludes.

The Workspace routes only know four fixed files per entry. Agents mention every kind of note,
so the Console can open any Markdown note or attachment under the vault root — except paths
the owner excluded. The exclusion list is a plain text file (one pattern per line, ``#``
comments) that can be edited by hand or from the Console:

    ${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/console-exclude.txt

Patterns follow a small, predictable subset of .gitignore:

- ``secret/``           a directory, wherever it is (and everything below it)
- ``02_Contexts/x/``    a directory at that path from the vault root
- ``*.private.md``      a file name pattern, wherever it is
- ``01_Daily/2025-*``   a path pattern from the vault root

Hidden files and folders (``.obsidian``, ``.git``, ``.trash`` …) are always excluded. An
excluded path is reported exactly like a missing one, so its existence does not leak.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import stat
import tempfile
import threading
import time
from collections.abc import Callable, Container
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple

MAX_NOTE_BYTES = 2_000_000
MAX_FILE_BYTES = 20_000_000
MAX_EXCLUDE_BYTES = 20_000
NOTE_SUFFIXES = {".md"}
#: Attachments a note may embed. No SVG: an SVG is a document that can carry script.
FILE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}
DEFAULT_EXCLUDES = (
    "# Ebi AI Console: notes the Console must never show, list, search or link.",
    "# One pattern per line. 'dir/' = a folder anywhere, 'a/b/' = a folder from the vault",
    "# root, '*.x.md' = a file name anywhere, 'a/b*' = a path from the vault root.",
    "# Hidden folders (.obsidian, .git, .trash …) are always excluded.",
    "",
)


class VaultError(ValueError):
    """Unknown, excluded, unsafe or unreadable vault path (all look the same to a client)."""


class VaultConflictError(VaultError):
    """The note changed on disk after the browser read it; carries the current note."""

    def __init__(self, current: dict[str, Any]) -> None:
        super().__init__("The note changed. Review the difference and try again.")
        self.current = current


def exclude_file() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return config / "ebi-workspace" / "console-exclude.txt"


def parse_patterns(text: str) -> list[str]:
    patterns = []
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            patterns.append(line.lstrip("/"))
    return patterns


def excluded(rel: str, patterns: list[str]) -> bool:
    """Whether vault-relative POSIX path *rel* is hidden from the Console."""
    parts = PurePosixPath(rel).parts
    if any(p.startswith(".") for p in parts):
        return True
    for pattern in patterns:
        directory = pattern.endswith("/")
        body = pattern.rstrip("/")
        if not body:
            continue
        if "/" in body:
            # Anchored at the vault root: the path itself, or a folder above it.
            for end in range(len(parts), 0, -1):
                prefix = "/".join(parts[:end])
                if fnmatch.fnmatchcase(prefix, body) and (not directory or end < len(parts)):
                    return True
        else:
            names = parts[:-1] if directory else parts
            if any(fnmatch.fnmatchcase(name, body) for name in names):
                return True
    return False


def _any_of(bodies: list[str]) -> Callable[[str], object]:
    """One matcher for several ``fnmatchcase`` patterns."""
    if not bodies:
        return lambda name: None
    return re.compile("|".join(f"(?:{fnmatch.translate(b)})" for b in bodies)).match


class _Filter:
    """:func:`excluded` for a walk that enters a folder only after it passed.

    What is above an entry was judged on the way down, so its own name and path are all that
    is left to judge. Answers exactly what :func:`excluded` answers for the whole path.
    """

    def __init__(self, patterns: list[str]) -> None:
        folders, files, inside, at = [], [], [], []
        for pattern in patterns:
            directory = pattern.endswith("/")
            body = pattern.rstrip("/")
            if body and "/" in body:
                inside.append(body)
                if not directory:
                    at.append(body)
            elif body:
                folders.append(body)
                if not directory:
                    files.append(body)
        self._folder_name, self._file_name = _any_of(folders), _any_of(files)
        self._folder_path, self._file_path = _any_of(inside), _any_of(at)

    def folder(self, name: str, rel: str) -> bool:
        """Whether nothing in the folder *rel* may be seen; asked, as ever, with a file "x"."""
        return bool(
            name.startswith(".")
            or self._folder_name(name)
            or self._file_name("x")
            or self._folder_path(rel)
            or self._file_path(f"{rel}/x")
        )

    def file(self, name: str, rel: str) -> bool:
        return bool(name.startswith(".") or self._file_name(name) or self._file_path(rel))


def _revision(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_LAST_UPDATED = re.compile(r"(?m)^最終更新:\s*\**(\d{4}-\d{2}-\d{2})")


def move_dates(text: str, today: str) -> str:
    """*text* with its current ``最終更新:`` line and front-matter ``updated:`` set to *today*.

    A note may keep one ``最終更新:`` line per past update. Only the latest date is current
    (the first such line when several share it); the others are history and stay as written.
    """
    current = max(_LAST_UPDATED.finditer(text), key=lambda m: m[1], default=None)
    if current:
        text = text[: current.start(1)] + today + text[current.end(1) :]
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end >= 0:
            text = re.sub(r"(?m)^updated:.*$", f"updated: {today}", text[:end]) + text[end:]
    return text


class Vault:
    """The vault root plus the owner's exclusion list."""

    def __init__(self, root: Path | None, excludes: Path | None = None) -> None:
        self.root = root.resolve() if root else None
        self.excludes_path = excludes or exclude_file()
        self._lock = threading.Lock()
        #: Serialises note writes; separate from _lock, which patterns() takes inside them.
        self._write_lock = threading.Lock()
        self._cache: tuple[float, list[str]] | None = None

    # -- exclusion list ----------------------------------------------------------
    def exclude_text(self) -> str:
        try:
            return self.excludes_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return "\n".join(DEFAULT_EXCLUDES)

    def patterns(self) -> list[str]:
        try:
            stamp = self.excludes_path.stat().st_mtime
        except OSError:
            stamp = -1.0
        with self._lock:
            if self._cache is None or self._cache[0] != stamp:
                self._cache = (stamp, parse_patterns(self.exclude_text()))
            return self._cache[1]

    def save_excludes(self, text: Any) -> list[str]:
        if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_EXCLUDE_BYTES:
            raise VaultError("The exclusion list must be text of at most 20 KB")
        if "\0" in text:
            raise VaultError("The exclusion list must be plain text")
        target = self.excludes_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            raise VaultError("The exclusion list must not be a symbolic link")
        fd, temporary = tempfile.mkstemp(prefix=".console-", dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
                out.write(text if text.endswith("\n") or not text else text + "\n")
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
        with self._lock:
            self._cache = None
        return self.patterns()

    # -- paths -------------------------------------------------------------------
    def resolve(self, rel: Any, suffixes: set[str]) -> tuple[str, Path]:
        """(normalised relative path, absolute file) for a readable, non-excluded file."""
        if self.root is None:
            raise VaultError("Ebi Workspace is not configured")
        if not isinstance(rel, str) or not rel or len(rel) > 1000:
            raise VaultError("Unknown note")
        if "\\" in rel or "\0" in rel:
            raise VaultError("Unknown note")
        pure = PurePosixPath(rel)
        if pure.is_absolute() or any(p in ("", ".", "..") for p in pure.parts):
            raise VaultError("Unknown note")
        clean = pure.as_posix()
        if pure.suffix.lower() not in suffixes or excluded(clean, self.patterns()):
            raise VaultError("Unknown note")
        current = self.root
        for part in pure.parts:
            current = current / part
            if current.is_symlink():
                raise VaultError("Unknown note")
        if not current.is_file() or not current.resolve().is_relative_to(self.root):
            raise VaultError("Unknown note")
        return clean, current

    def note(self, rel: Any) -> dict[str, Any]:
        clean, path = self.resolve(rel, NOTE_SUFFIXES)
        with path.open("rb") as source:
            data = source.read(MAX_NOTE_BYTES + 1)
        if len(data) > MAX_NOTE_BYTES:
            raise VaultError("The note is too large to show")
        return {
            "path": clean,
            "text": data.decode("utf-8", errors="replace"),
            "revision": _revision(data),
            "modified": path.stat().st_mtime,
        }

    def save(
        self, rel: Any, text: Any, revision: Any, *, touch_dates: bool = True
    ) -> dict[str, Any]:
        """Write a note the browser edited, refusing if it changed since *revision* was read.

        The current ``最終更新:`` line and a front-matter ``updated:`` date are moved to today
        when present (:func:`move_dates`), unless *touch_dates* is False (a one-key change
        that must leave every other line).
        Raises :class:`VaultConflictError` (with the current note) on a stale revision.
        """
        if not isinstance(text, str) or "\0" in text:
            raise VaultError("The note must be text")
        data = text.encode("utf-8")
        if len(data) > MAX_NOTE_BYTES:
            raise VaultError("The note is too large to save")
        clean, path = self.resolve(rel, NOTE_SUFFIXES)
        today = date.today().isoformat()
        if touch_dates:
            text = move_dates(text, today)
        with self._write_lock:
            current = self.note(clean)
            if current["revision"] != revision:
                raise VaultConflictError(current)
            fd, temporary = tempfile.mkstemp(prefix=".console-", dir=path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
                    out.write(text)
                os.chmod(temporary, path.stat().st_mode & 0o777)
                if self.note(clean)["revision"] != revision:
                    raise VaultConflictError(self.note(clean))
                os.replace(temporary, path)
            finally:
                Path(temporary).unlink(missing_ok=True)
        return self.note(clean)

    def file(self, rel: Any) -> tuple[Path, str]:
        """An attachment a note embeds: its path and content type."""
        clean, path = self.resolve(rel, set(FILE_TYPES))
        if path.stat().st_size > MAX_FILE_BYTES:
            raise VaultError("The file is too large to show")
        return path, FILE_TYPES[PurePosixPath(clean).suffix.lower()]


# -- links -----------------------------------------------------------------------------
INDEX_SECONDS = 30.0
# More changed folders than this at once: a full walk is as cheap and simpler.
MAX_INCREMENTAL_FOLDERS = 200
# A folder modified this recently when listed is listed again next time.
RACY_NS = 2_000_000_000
MAX_BACKLINK_FILES = 50_000
_WIKILINK = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")
_FENCE = re.compile(r"(?ms)^(```|~~~).*?^\1")


def link_target(raw: str) -> str:
    """``Note#Heading|Alias`` → ``Note``: the part of a wikilink that names a file."""
    return raw.split("|", 1)[0].split("#", 1)[0].split("^", 1)[0].strip()


def wikilinks(text: str) -> list[str]:
    """Every wikilink target in *text* outside code fences, in order, without duplicates."""
    body = _FENCE.sub("", text)
    seen: dict[str, None] = {}
    for match in _WIKILINK.finditer(body):
        target = link_target(match[2])
        if target:
            seen.setdefault(target, None)
    return list(seen)


class _Snapshot(NamedTuple):
    """One walk of the vault: the exclusion list it applied and what it found."""

    patterns: list[str] | None
    paths: list[str]
    by_name: dict[str, list[str]]
    known: frozenset[str]
    stamps: dict[str, int]  # folder -> st_mtime_ns at the walk


def _stamp_of(directory: str) -> int:
    """A folder's mtime, or -1 when it is gone or no longer a real folder."""
    try:
        st = os.lstat(directory)
    except OSError:
        return -1
    return st.st_mtime_ns if stat.S_ISDIR(st.st_mode) else -1


def _changed(stamps: dict[str, int]) -> list[str]:
    """Folders whose mtime moved since the walk (added, removed or renamed entries)."""
    return [d for d, stamp in stamps.items() if stamp < 0 or _stamp_of(d) != stamp]


def _readable(name: str) -> bool:
    """Whether the Console shows files with this name's ending."""
    suffix = "." + name.rpartition(".")[2].lower()
    return suffix in NOTE_SUFFIXES or suffix in FILE_TYPES


class NoteIndex:
    """File names in the vault for Obsidian-style link resolution, plus backlinks.

    Built from a walk that skips hidden folders, symbolic links and excluded paths, so an
    excluded note can never be resolved, listed or reported as linking somewhere.
    """

    def __init__(self, vault: Vault) -> None:
        self.vault = vault
        self._lock = threading.Lock()
        self._built = 0.0
        # Everything one walk produced, swapped in as a single object so a reader never
        # pairs paths from one walk with the exclusion list of another.
        self._snap = _Snapshot(None, [], {}, frozenset(), {})
        self._links: dict[str, tuple[float, list[str]]] = {}

    @property
    def _paths(self) -> list[str]:
        return self._snap.paths

    @property
    def _by_name(self) -> dict[str, list[str]]:
        return self._snap.by_name

    def _walk(
        self,
        patterns: list[str],
        stamps: dict[str, int],
        start: Path | None = None,
        skip: Container[str] = frozenset(),
    ) -> list[str]:
        """Every visible file under *start* (the vault root by default).

        Records each visited folder's mtime in *stamps*. Folders named in *skip* are not
        entered: an incremental refresh already holds what is under them.
        """
        if self.vault.root is None:
            return []
        root = str(self.vault.root)
        hidden = _Filter(patterns)
        out = []
        waiting = [str(start or root)]
        while waiting:
            directory = waiting.pop()
            # Read before the listing: what is added meanwhile moves it and shows next time.
            stamp = _stamp_of(directory)
            try:
                with os.scandir(directory) as found:
                    entries = [(e.name, e.is_dir()) for e in found if not e.is_symlink()]
            except OSError:
                continue
            # Folder mtimes tick coarsely (milliseconds): an entry added within the same
            # tick as this listing leaves the mtime as recorded. A folder changed that
            # recently is therefore marked to be listed again at the next refresh.
            stamps[directory] = -1 if time.time_ns() - stamp < RACY_NS else stamp
            inside = directory[len(root) + 1 :]
            prefix = f"{inside}/" if inside else ""
            for name, is_dir in entries:
                rel = prefix + name
                if is_dir:
                    path = f"{directory}/{name}"
                    if path not in skip and not hidden.folder(name, rel):
                        waiting.append(path)
                elif _readable(name) and not hidden.file(name, rel):
                    out.append(rel)
        return sorted(out)

    def _update(self, snap: _Snapshot, changed: list[str]) -> tuple[list[str], dict[str, int]]:
        """The index with only the *changed* folders listed again.

        A folder that is gone (or became a link) loses everything under it. A folder that
        is still there loses its own files and is listed again, entering only subfolders
        the index has not seen; the ones it knows are either unchanged or in *changed*
        themselves. The same filters as a full walk apply to everything listed.
        """
        assert self.vault.root is not None
        root = str(self.vault.root)
        patterns = snap.patterns or []
        stamps = dict(snap.stamps)
        gone = [d[len(root) + 1 :] for d in changed if _stamp_of(d) < 0]
        for rel in gone:
            directory = f"{root}/{rel}" if rel else root
            stamps = {
                d: v
                for d, v in stamps.items()
                if d != directory and (rel and not d.startswith(directory + "/"))
            }
        below = tuple(f"{rel}/" if rel else "" for rel in gone)
        listed = [d for d in changed if d in stamps]
        relisted = {d[len(root) + 1 :] for d in listed}
        # The files directly inside every folder listed again, and all under a gone one.
        before = {p for p in snap.paths if p.rpartition("/")[0] in relisted or p.startswith(below)}
        after: set[str] = set()
        for directory in listed:
            # Folders seen on the way join *stamps*; none of them is met a second time.
            after.update(self._walk(patterns, stamps, Path(directory), stamps.keys()))
        if after == before:
            return snap.paths, stamps  # Saving a file as editors do moves only the folder's time.
        return sorted((set(snap.paths) - before) | after), stamps

    def refresh(self, *, force: bool = False) -> None:
        """Rebuild when stale, and at once when the exclusion list changed (never fail open).

        A stale index is first checked against the mtime of every folder the last walk
        visited: adding, removing or renaming a file changes its folder's mtime, so when
        none moved the names are still right and the walk (over a second of CPU on a
        vault of 15,000 files) is skipped, and when a few moved only those are listed
        again. File contents are not part of this index.
        """
        with self._lock:
            patterns = self.vault.patterns()
            snap = self._snap
            same_patterns = patterns == snap.patterns
            fresh = time.monotonic() - self._built < INDEX_SECONDS
            if not force and snap.paths and same_patterns:
                if fresh:
                    return
                changed = _changed(snap.stamps)
                if not changed:
                    self._built = time.monotonic()
                    return
            else:
                changed = None
            stamps: dict[str, int] = {}
            if changed is not None and len(changed) <= MAX_INCREMENTAL_FOLDERS:
                paths, stamps = self._update(snap, changed)
            else:
                paths = self._walk(patterns, stamps)
            if paths is snap.paths:
                self._snap = snap._replace(stamps=stamps)
                self._built = time.monotonic()
                return
            by_name: dict[str, list[str]] = {}
            for rel in paths:
                name = rel.rpartition("/")[2].lower()
                by_name.setdefault(name, []).append(rel)
                if name.endswith(".md"):
                    by_name.setdefault(name[:-3], []).append(rel)
            self._snap = _Snapshot(list(patterns), paths, by_name, frozenset(paths), stamps)
            self._built = time.monotonic()

    def state(self) -> object:
        """What names resolve against now: equal to an earlier one while every link still
        points where it did."""
        self.refresh()
        return self._snap.known

    def _visible(self, paths: list[str], snap: _Snapshot | None = None) -> list[str]:
        """Drop anything the current exclusion list hides, whatever the index holds.

        Paths from an index walked under exactly the current list were filtered by it
        already; re-matching every candidate on each link resolution is what made the
        goals view cost seconds of CPU.
        """
        patterns = self.vault.patterns()
        if snap is not None and snap.patterns == patterns:
            return list(paths)
        return [p for p in paths if not excluded(p, patterns)]

    def resolve(self, target: str, source: str = "") -> dict[str, Any]:
        self.refresh()
        snap = self._snap
        found = self._resolve(target, source, snap)
        if found["path"] is not None and not self._visible([found["path"]], snap):
            return {"path": None, "candidates": []}
        return {"path": found["path"], "candidates": self._visible(found["candidates"], snap)}

    def _resolve(self, target: str, source: str, snap: _Snapshot) -> dict[str, Any]:
        """Where ``[[target]]`` in note *source* points: ``{"path", "candidates"}``.

        Obsidian's order: a path from the vault root, then relative to the source note,
        then a unique file name; with several files of that name, the one closest to the
        source wins (same folder, then the shortest path).
        """
        name = link_target(target)
        if not name:
            return {"path": None, "candidates": []}
        known = snap.known
        wanted = [name, f"{name}.md"]
        for candidate in wanted:
            if candidate.lstrip("/") in known:
                return {"path": candidate.lstrip("/"), "candidates": []}
        source_dir = PurePosixPath(source).parent
        for candidate in wanted:
            joined = os.path.normpath((source_dir / candidate).as_posix())
            if joined in known:
                return {"path": joined, "candidates": []}
        if "/" in name:
            tails = [p for p in snap.paths if any(p.endswith("/" + w) for w in wanted)]
        else:
            tails = list(dict.fromkeys(snap.by_name.get(name.lower(), [])))
        if not tails:
            return {"path": None, "candidates": []}
        same = [p for p in tails if PurePosixPath(p).parent == source_dir]
        best = (same or sorted(tails, key=lambda p: (p.count("/"), p)))[0]
        return {"path": best, "candidates": tails if len(tails) > 1 else []}

    def search_names(self, query: str, limit: int = 50) -> list[str]:
        """Notes whose path contains every space-separated term, shortest first."""
        self.refresh()
        terms = [t for t in query.lower().split() if t]
        notes = [p for p in self._paths if p.endswith(".md")]
        hits = [p for p in notes if all(t in p.lower() for t in terms)] if terms else notes
        return self._visible(sorted(hits, key=lambda p: (len(PurePosixPath(p).name), p)))[:limit]

    def search_text(self, query: str, limit: int = 50) -> list[dict[str, Any]]:
        """Notes containing every term of *query* (case-insensitive), with the first match.

        Name matches come first; then files are read in path order until *limit* hits.
        """
        self.refresh()
        root = self.vault.root
        terms = [t for t in query.lower().split() if t]
        if root is None or not terms or len(query) > 200:
            return []
        hits: list[dict[str, Any]] = []
        for path in self._visible([p for p in self._paths if p.endswith(".md")]):
            try:
                with (root / path).open("rb") as source:
                    text = source.read(MAX_NOTE_BYTES).decode("utf-8", errors="replace")
            except OSError:
                continue
            lower = text.lower()
            name = path.lower()
            if not all(t in lower or t in name for t in terms):
                continue
            at = lower.find(terms[0])
            line = lower.count("\n", 0, at) + 1 if at >= 0 else 0
            start = text.rfind("\n", 0, max(at, 0)) + 1
            end = text.find("\n", max(at, 0))
            snippet = text[start : end if end >= 0 else len(text)].strip()[:200]
            hits.append({"path": path, "line": line, "snippet": snippet if at >= 0 else ""})
        hits.sort(key=lambda h: (not all(t in h["path"].lower() for t in terms), h["path"]))
        return hits[:limit]

    def backlinks(self, rel: str) -> list[str]:
        """Notes whose wikilinks resolve to *rel*; each file is re-read only when it changed."""
        self.refresh()
        root = self.vault.root
        if root is None:
            return []
        stem = PurePosixPath(rel).stem.lower()
        out = []
        for path in [p for p in self._paths if p.endswith(".md")][:MAX_BACKLINK_FILES]:
            if path == rel:
                continue
            try:
                stamp = (root / path).stat().st_mtime
            except OSError:
                continue
            cached = self._links.get(path)
            if cached is None or cached[0] != stamp:
                try:
                    with (root / path).open("rb") as source:
                        text = source.read(MAX_NOTE_BYTES).decode("utf-8", errors="replace")
                except OSError:
                    continue
                cached = (stamp, wikilinks(text))
                self._links[path] = cached
            targets = [
                t
                for t in cached[1]
                if PurePosixPath(t).stem.lower() == stem or PurePosixPath(t).name.lower() == stem
            ]
            if any(self.resolve(t, path)["path"] == rel for t in targets):
                out.append(path)
        return self._visible(out)
