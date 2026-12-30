"""The 対応表 (alias mapping table).

This is the single most sensitive file the gateway owns: it is what makes the
replacement reversible, and it is what must never leave the operator's machine.
It is stored as JSON next to the rules file, written atomically.

Determinism contract: for a given store, ``alias_for(category, value)`` returns
the same alias forever. That is what lets an answer be restored, and what lets
two sessions weeks apart talk about the same server.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .rules import Category

logger = logging.getLogger(__name__)

__all__ = ["MappingStore", "write_private"]

# Alias templates. Values keep the *shape* of what they replace so the external
# model still sees "a hostname" / "an address" and can reason structurally.
_ALIAS_TEMPLATES: dict[str, str] = {
    Category.ORG: "org-{n:03d}",
    Category.PERSON: "person-{n:03d}",
    Category.HOST: "host-{n:03d}",
    Category.DOMAIN: "example-{n:03d}.invalid",
    Category.EMAIL: "person-{n:03d}@example.invalid",
    Category.PROJECT: "project-{n:03d}",
    Category.TERM: "term-{n:03d}",
}
_FALLBACK_TEMPLATE = "{category}-{n:03d}"

# RFC 5737 documentation ranges — safe to hand to an external model, and still
# parseable as an address by whatever it suggests running.
_IPV4_BLOCKS = ("203.0.113.{n}", "198.51.100.{n}", "192.0.2.{n}")
_IPV4_PER_BLOCK = 254


def write_private(path: Path, text: str) -> None:
    """Write a file only its owner can read, from its first byte on."""
    path.unlink(missing_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)


def _signature(path: Path) -> tuple[int, int, int] | None:
    """Differs after every write, since a write puts a new file in place."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


@contextlib.contextmanager
def _file_lock(path: Path | None) -> Iterator[None]:
    """Keep other processes from writing ``path``. The system frees it after a crash."""
    if path is None:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path.with_name(path.name + ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
    finally:
        os.close(descriptor)


def _alias_for_index(category: str, index: int) -> str:
    """Render the alias for the ``index``-th (1-based) value in ``category``."""
    if category == Category.IPV4:
        block, offset = divmod(index - 1, _IPV4_PER_BLOCK)
        if block < len(_IPV4_BLOCKS):
            return _IPV4_BLOCKS[block].format(n=offset + 1)
        return f"ipv4-{index:03d}"  # ran out of documentation space; stay unique
    template = _ALIAS_TEMPLATES.get(category, _FALLBACK_TEMPLATE)
    return template.format(n=index, category=_safe_category(category))


def _safe_category(category: str) -> str:
    cleaned = "".join(ch if ch.isalnum() else "-" for ch in category.lower()).strip("-")
    return cleaned or "term"


@dataclass(frozen=True)
class _Entry:
    alias: str
    original: str
    category: str


class MappingStore:
    """Bidirectional, persistent alias table.

    Safe for several threads and several processes on one file. An alias is minted
    only while holding a lock on the file and after reading what others added, so
    entries are only ever appended and every process sees them in the same order.
    """

    def __init__(self, path: str | Path | None = None, *, case_sensitive: bool = False) -> None:
        """``case_sensitive`` gives ``Contoso`` and ``contoso`` an alias each.

        Needed where the restored text is executed or written to a file.
        """
        self._path = Path(path) if path is not None else None
        self._case_sensitive = case_sensitive
        self._batching = False
        self._lock = threading.RLock()
        self._by_key: dict[str, _Entry] = {}  # "category\x00casefolded" -> entry
        self._by_alias: dict[str, _Entry] = {}  # casefolded alias -> entry
        self._counters: dict[str, int] = {}
        self._dirty = False
        self._seen_file: tuple[int, int, int] | None = None
        if self._path is not None:
            self._load()

    def _key(self, category: str, value: str) -> str:
        return f"{category}\x00{value if self._case_sensitive else value.casefold()}"

    # ---------------------------------------------------------------- lookup

    @property
    def path(self) -> Path | None:
        return self._path

    def __len__(self) -> int:
        return len(self._by_alias)

    def reserve(self, category: str) -> str:
        """An alias of ``category`` that no value will get. Call it inside a batch."""
        with self._lock:
            index = self._counters.get(category, 0) + 1
            while _alias_for_index(category, index).casefold() in self._by_alias:
                index += 1
            self._counters[category] = index
            self._dirty = True
            return _alias_for_index(category, index)

    def alias_for(self, category: str, value: str, preferred: str | None = None) -> str:
        """Return the stable alias for ``value``, minting one on first sight.

        ``preferred`` is used for a new one if it is free.
        """
        key = self._key(category, value)
        with self._lock:
            existing = self._by_key.get(key)
            if existing is not None:
                return existing.alias
            if not self._batching:
                with self.batch():
                    return self.alias_for(category, value, preferred)
            index = self._counters.get(category, 0) + 1
            alias = _alias_for_index(category, index)
            if preferred is not None and preferred.casefold() not in self._by_alias:
                index, alias = index - 1, preferred
            # Defensive: never hand out an alias that already maps elsewhere.
            while alias.casefold() in self._by_alias:
                index += 1
                alias = _alias_for_index(category, index)
            self._counters[category] = index
            entry = _Entry(alias=alias, original=value, category=category)
            self._by_key[key] = entry
            self._by_alias[alias.casefold()] = entry
            self._dirty = True
            return alias

    @contextlib.contextmanager
    def batch(self) -> Iterator[None]:
        """Hold the file, read what is new in it, and write once at the end."""
        with self._lock, _file_lock(self._path):
            self.refresh()
            self._batching = True
            try:
                yield
            finally:
                self._batching = False
                self.flush()

    def refresh(self) -> None:
        """Take over entries another process has added."""
        with self._lock:
            if self._path is not None and _signature(self._path) != self._seen_file:
                self._load()

    def entries(self) -> list[_Entry]:
        """Every entry, in the order it was minted."""
        with self._lock:
            return list(self._by_alias.values())

    def original_for(self, alias: str) -> str | None:
        """Reverse lookup. Case-insensitive: models rewrite case freely."""
        entry = self._by_alias.get(alias.casefold())
        return entry.original if entry else None

    def aliases(self) -> list[str]:
        with self._lock:
            return [entry.alias for entry in self._by_alias.values()]

    def originals(self) -> list[tuple[str, str]]:
        """Every ``(category, original)`` minted so far.

        This is what lets a term the inspector once flagged be replaced by the
        table on every later pass, without asking the model again.
        """
        with self._lock:
            return [(entry.category, entry.original) for entry in self._by_alias.values()]

    # ----------------------------------------------------------- persistence

    def _load(self) -> None:
        assert self._path is not None
        # Before reading: a file replaced meanwhile is then read again next time.
        signature = _signature(self._path)
        if signature is None:
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # A corrupt table would silently break restoration, which is worse
            # than refusing to start the feature. Surface it loudly.
            logger.exception("Mapping table %s is unreadable", self._path)
            raise
        for raw in data.get("entries", []):
            entry = _Entry(
                alias=str(raw["alias"]),
                original=str(raw["original"]),
                category=str(raw.get("category", Category.TERM)),
            )
            self._by_key[self._key(entry.category, entry.original)] = entry
            self._by_alias[entry.alias.casefold()] = entry
        for category, count in (data.get("counters") or {}).items():
            self._counters[str(category)] = int(count)
        self._seen_file = signature

    def flush(self) -> None:
        """Write the table to disk atomically. No-op for in-memory stores."""
        if self._path is None or not self._dirty:
            return
        payload = {
            "version": 1,
            "counters": dict(self._counters),
            "entries": [
                {"alias": e.alias, "original": e.original, "category": e.category}
                for e in self._by_alias.values()
            ],
        }
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        write_private(tmp, json.dumps(payload, ensure_ascii=False, indent=2))
        os.replace(tmp, self._path)
        self._seen_file = _signature(self._path)
        self._dirty = False
