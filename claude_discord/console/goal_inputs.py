"""What the goals home is computed from, read once and kept while it stays the same (#2533).

The goals, the goal tree and its check read every Workspace record and every board item. They
are asked for on every poll, by several screens at once, while agents write to the database
all the time. So nothing here is keyed on the database's version: a result is kept for as long
as the *values* it was computed from are equal, and a caller always reads those values first.
A change is therefore never missed, and one that does not concern the goals costs a comparison.

Everything handed out is shared between callers: read it, never change it.
"""

from __future__ import annotations

import os
import stat
import threading
import time
from bisect import bisect_left
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import goal_tasks
from . import goals as gl
from .goal_focus import checkpoint
from .workspace import ENTRY_CACHE_SECONDS

if TYPE_CHECKING:
    from .server import ConsoleServer
    from .workspace import Workspace

#: The files of a Workspace folder the goals are read from.
RECORDS = frozenset(("status.md", "AGENTS.md", "single-actions.md", "overview.md"))
#: File times tick coarsely: a file changed this recently may change again unnoticed.
RACY_NS = 2_000_000_000

Fingerprint = tuple[int, int, int, int]


# -- keeping a result ---------------------------------------------------------------------------
class Kept[T]:
    """The latest result of one computation, reused while its inputs are equal.

    Called from worker threads. Callers that overlap wait for the one computing: if it had the
    same inputs they share its result, else they compute their own.
    """

    def __init__(self, settle: Callable[[T, T], T] | None = None) -> None:
        """*settle* takes the result kept so far and the new one, and answers the new one made
        of the old one's objects where they are equal: what is computed from it stays kept."""
        self._settle = settle
        self._lock = threading.Lock()
        self._held: tuple[Any, float | None, T] | None = None

    def get(
        self,
        inputs: Any,
        compute: Callable[[], T],
        *,
        until: Callable[[], float | None] = lambda: None,
    ) -> T:
        """*until* says up to which moment (``time.time()``) the result holds while its inputs
        stay equal; None for as long as they do."""
        with self._lock:
            held = self._held
            if held and (held[1] is None or time.time() < held[1]) and held[0] == inputs:
                return held[2]
            value = compute()
            if held and self._settle is not None:
                value = self._settle(held[2], value)
            self._held = (inputs, until(), value)
            return value


def equal[T](old: T, new: T) -> T:
    """*old* when the two are equal."""
    return old if old == new else new


def same_rows(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*new* with every item that did not change being the object it was in *old*.

    One pass over thousands of items; every later comparison then stops at the objects.
    """
    if new == old:  # One comparison of the lists is several times faster than the loop.
        return old
    before = {i["id"]: i for i in old}
    rows = [held if (held := before.get(i["id"], i)) == i else i for i in new]
    if len(rows) == len(old) and all(a is b for a, b in zip(rows, old, strict=True)):
        return old
    return rows


def next_change(
    now: datetime, moments: list[datetime], windows: Iterable[timedelta]
) -> float | None:
    """When the first of the sorted *moments* enters or leaves "within *window* of now"; None
    if none will.

    Until then, counting what happened in the last week or month gives the same numbers.
    """
    found = []
    for window in windows:
        at = bisect_left(moments, now - window)
        if at < len(moments):
            found.append(moments[at] + window)
    return min(found).timestamp() if found else None


# -- the Workspace folder -----------------------------------------------------------------------
def _fingerprint(st: os.stat_result) -> Fingerprint:
    return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)


class FolderWatch:
    """Tells whether any record of the Workspace changed, without listing it again.

    Adding, removing or renaming anything in a folder moves the folder's own time, so only the
    folders that moved are listed. A log entry or another note leaves the records as they were.
    """

    def __init__(self, base: Path) -> None:
        self._base = str(base)
        self._dirs: dict[str, int] = {}
        self._inside: dict[str, tuple[set[str], set[str]]] = {}
        self.files: dict[str, Fingerprint] = {}

    def moved(self) -> bool:
        """Whether a record or the folder structure changed since the last call."""
        changed = False
        if not self._dirs:
            self._list(self._base)
            changed = True
        for directory, seen in list(self._dirs.items()):
            if directory not in self._dirs:
                continue  # Dropped with the folder above it.
            try:
                st = os.lstat(directory)
            except OSError:
                self._drop(directory)
                changed = True
                continue
            if not stat.S_ISDIR(st.st_mode):
                self._drop(directory)
                changed = True
            elif st.st_mtime_ns != seen:
                changed = self._list(directory) or changed
        for path, seen in list(self.files.items()):
            try:
                current = _fingerprint(os.lstat(path))
            except OSError:
                self.files.pop(path, None)
                changed = True
                continue
            if current != seen:
                self.files[path] = current
                changed = True
        return changed

    def _drop(self, directory: str) -> None:
        dirs, files = self._inside.pop(directory, (set(), set()))
        self._dirs.pop(directory, None)
        for path in files:
            self.files.pop(path, None)
        for child in dirs:
            self._drop(child)

    def _list(self, directory: str) -> bool:
        """List one folder again; whether its records or subfolders are other ones now."""
        dirs: set[str] = set()
        files: set[str] = set()
        try:
            moment = os.lstat(directory).st_mtime_ns
            # Something added within the same tick leaves the time as it is: list again.
            self._dirs[directory] = -1 if time.time_ns() - moment < RACY_NS else moment
            with os.scandir(directory) as listing:
                for entry in listing:
                    if entry.name in RECORDS:
                        files.add(entry.path)
                    elif entry.name[0] not in "._" and entry.is_dir(follow_symlinks=False):
                        dirs.add(entry.path)
        except OSError:
            self._dirs[directory] = -1
        old_dirs, old_files = self._inside.get(directory, (set(), set()))
        self._inside[directory] = (dirs, files)
        for gone in old_dirs - dirs:
            self._drop(gone)
        for path in old_files - files:
            self.files.pop(path, None)
        for path in files - old_files:
            try:
                self.files[path] = _fingerprint(os.lstat(path))
            except OSError:
                self._dirs[directory] = -1
        for new in dirs - old_dirs:
            self._list(new)
        return dirs != old_dirs or files != old_files


class BoardIndex:
    """The board items by what the goals screens look them up with."""

    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.by_id = {i["id"]: i for i in items}
        #: Item id → its thread's id, for the items that have one.
        self.thread_ids = {i["id"]: str(i["thread_id"]) for i in items if i.get("thread_id")}
        #: (Workspace path, title) → the open thread started from that task.
        self.tasks = goal_tasks._threads(items)
        #: Thread id → its items with their place in the board's order.
        self.by_thread: dict[str, list[tuple[int, dict[str, Any]]]] = {}
        #: Every thread waiting on the person, in the board's order.
        self.waiting: list[str] = []
        for position, item in enumerate(items):
            thread = self.thread_ids.get(item["id"])
            if thread is None:
                continue
            self.by_thread.setdefault(thread, []).append((position, item))
            if item.get("bucket") != "done" and (
                item.get("bucket") == "me"
                or item.get("status") in ("waiting", "review", "action", "error")
            ):
                self.waiting.append(thread)

    def of_threads(self, threads: Iterable[str]) -> list[dict[str, Any]]:
        """The items of *threads* in the board's order, whatever order they are named in."""
        found = [pair for t in set(threads) for pair in self.by_thread.get(t, ())]
        return [item for _, item in sorted(found, key=lambda pair: pair[0])]


class GoalInputs:
    """The Workspace entries and the bound board items the goals routes share."""

    def __init__(self, server: ConsoleServer) -> None:
        self._server = server
        self._lock = threading.Lock()
        self._workspace: Workspace | None = None
        self._watch: FolderWatch | None = None
        self._entries: list[dict[str, Any]] = []
        self._version = 0
        self._expires: float | None = None
        self._facts: dict[Any, tuple[Any, Any]] = {}
        self._items_lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self._index: Kept[BoardIndex] = Kept()
        self._bound: Kept[list[dict[str, Any]]] = Kept(same_rows)
        self._moments: Kept[list[datetime]] = Kept()
        self._tasks: Kept[list[dict[str, Any]]] = Kept()

    def entries(self) -> tuple[int, list[dict[str, Any]]]:
        """``Workspace.snapshot()``'s entries and a number that moves with every change to the
        records of any folder (its overview and key file too, which no entry shows)."""
        workspace = self._server.workspace
        if workspace.root is None:
            return 0, []
        with self._lock:
            if workspace is not self._workspace or self._watch is None:
                self._workspace = workspace
                self._watch = FolderWatch(workspace.root / "02_Contexts")
                self._facts = {}
            # The watch looks before the records are read: a change in between shows next time.
            moved = self._watch.moved()
            now = time.monotonic()
            if moved or (self._expires is not None and now >= self._expires):
                # The snapshot itself reuses an entry for a while (its context may be behind a
                # folder above it), so everything is read once more after that.
                self._expires = now + ENTRY_CACHE_SECONDS + 1 if moved else None
                self._entries = workspace.snapshot()["entries"]
                self._version += 1
            return self._version, self._entries

    def seen(self) -> tuple[int, list[dict[str, Any]]]:
        """What :meth:`entries` last answered, for the rest of a screen that just asked it."""
        with self._lock:
            if self._watch is not None and self._server.workspace is self._workspace:
                return self._version, self._entries
        return self.entries()

    def fact[T](self, key: Any, files: tuple[Path, ...], extra: Any, compute: Callable[[], T]) -> T:
        """What *compute* reads from the records *files*, kept until one of them changes.

        Only for records of the Workspace, after :meth:`entries`: their times come from there.
        """
        watch = self._watch
        seen = tuple(watch.files.get(str(f)) for f in files) if watch is not None else ()
        held = self._facts.get(key)
        if held is not None and held[0] == (seen, extra):
            return held[1]
        value = compute()
        since = time.time_ns() - RACY_NS
        if watch is not None and all(f is None or max(f[0], f[3]) <= since for f in seen):
            self._facts[key] = ((seen, extra), value)
        else:
            self._facts.pop(key, None)
        return value

    def open_tasks(self, goals: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
        """``goal_tasks`` of each of *goals*, those of its next milestone's project first."""
        version, entries = self.seen()
        asked = [
            ({k: g.get(k) for k in goal_tasks.LINKS}, checkpoint(g).get("project")) for g in goals
        ]

        def compute() -> list[dict[str, Any]]:
            by_path = {e["path"]: e for e in entries if e.get("path")}
            return [
                goal_tasks.goal_tasks(links, by_path, {}, today, project=project)
                for links, project in asked
            ]

        return self._tasks.get((version, today, asked), compute)

    def same(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """*items*, with those that did not change being the objects of the last call.

        Every read of the board hands out copies. Comparing them once here lets everything
        computed from them recognise the same board at a glance.
        """
        with self._items_lock:
            self._items = same_rows(self._items, items)
            return self._items

    def index(self, items: list[dict[str, Any]]) -> BoardIndex:
        """What the board's screens look up in *items*."""
        return self._index.get(items, lambda: BoardIndex(items))

    def bound(
        self, items: list[dict[str, Any]], version: int, entries: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """``Workspace.bind_items``: the board items with the folder each one belongs to.

        *version* and *entries* are what :meth:`entries` answered.
        """
        return self._bound.get(
            (version, items),
            lambda: self._server.workspace.bind_items(items, entries),
            # A guess also asks whether a repository's folder exists.
            until=lambda: time.time() + ENTRY_CACHE_SECONDS,
        )

    def holds_until(
        self, now: datetime, items: list[dict[str, Any]], human_at: dict[str, str] | None
    ) -> float | None:
        """How long what was counted at *now* from *items* stays right by the clock alone."""
        moments = self._moments.get((items, human_at), lambda: sorted(gl.moments(items, human_at)))
        return next_change(now, moments, gl.WINDOWS)
