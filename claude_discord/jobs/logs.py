"""The private log of each run: its last output, limited in size and age."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

#: One run's log. When it is full, the older half goes: how a run ended is what people look for.
MAX_LOG_BYTES = 10 * 1024 * 1024
KEEP_DAYS = 30
MAX_FOLDER_BYTES = 1024 * 1024 * 1024
TAIL_BYTES = 64 * 1024
_DROPPED = b"[earlier output was dropped]\n"


def log_path(folder: Path, run_id: int) -> Path:
    """Named by the run's number, so no name from a job or a request reaches the file system."""
    return folder / f"{int(run_id)}.log"


def make_folder(folder: Path) -> None:
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        folder.chmod(0o700)


class RunLog:
    """Append output, keeping at most *limit* bytes of its end."""

    def __init__(self, path: Path, limit: int = MAX_LOG_BYTES) -> None:
        self._limit = limit
        flags = os.O_RDWR | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        self._file = os.fdopen(os.open(path, flags, 0o600), "r+b", buffering=0)
        self._size = 0

    def write(self, data: bytes) -> None:
        if self._size + len(data) > self._limit:
            self._shorten()
        data = data[-(self._limit // 2) :]
        self._file.write(data)
        self._size += len(data)

    def _shorten(self) -> None:
        self._file.seek(max(self._size - self._limit // 2, 0))
        # From the next full line, so the log does not begin in the middle of a character.
        rest = self._file.read()
        kept = _DROPPED + (rest.partition(b"\n")[2] or rest)
        self._file.seek(0)
        self._file.write(kept)
        self._file.truncate()
        self._size = len(kept)

    def close(self) -> None:
        self._file.close()


def read_tail(folder: Path, run_id: int) -> tuple[str, bool] | None:
    """The end of a run's output and whether more came before; ``None`` when there is no log."""
    try:
        with log_path(folder, run_id).open("rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(size - TAIL_BYTES, 0))
            data = handle.read(TAIL_BYTES)
    except FileNotFoundError:
        return None
    cut = size > TAIL_BYTES
    if cut:
        data = data.partition(b"\n")[2] or data
    return data.decode("utf-8", errors="replace"), cut or data.startswith(_DROPPED)


def prune(folder: Path, active: set[int], now: float | None = None) -> None:
    """Remove logs past their age, then the oldest until the folder fits its limit."""
    now = time.time() if now is None else now
    entries = []
    for path in folder.glob("*.log"):
        if not path.stem.isdecimal() or int(path.stem) in active:
            continue
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        entries.append((info.st_mtime, info.st_size, path))
    entries.sort()
    total = sum(size for _, size, _ in entries)
    for modified, size, path in entries:
        if modified >= now - KEEP_DAYS * 86_400 and total <= MAX_FOLDER_BYTES:
            break
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("jobs: an old log could not be removed: %s", exc.strerror)
        total -= size
