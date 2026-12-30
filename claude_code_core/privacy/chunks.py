"""Cut text for inspection so that an edit does not re-inspect what did not change."""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass

__all__ = ["Chunk", "chunks"]

MIN_CHARS = 240
MAX_CHARS = 700
#: Characters repeated from the previous chunk, so a name across a cut stays whole.
CONTEXT_CHARS = 64
# On average one line in this many ends a chunk once it is long enough.
_CUT_EVERY = 4

_LINE = re.compile(r"[^\n]*\n|[^\n]+")
_SPACE = re.compile(r"[\s、。,.;:|]")


@dataclass(frozen=True)
class Chunk:
    """What the detector reads: the chunk itself after a little of what came before."""

    text: str


def _lines(text: str) -> list[str]:
    """Lines, with an overlong one cut at a separator where there is one."""
    lines: list[str] = []
    for line in _LINE.findall(text):
        while len(line) > MAX_CHARS:
            breaks = [m.end() for m in _SPACE.finditer(line, MAX_CHARS // 2, MAX_CHARS)]
            cut = breaks[-1] if breaks else MAX_CHARS
            lines.append(line[:cut])
            line = line[cut:]
        lines.append(line)
    return lines


def chunks(text: str) -> list[Chunk]:
    """Overlapping chunks covering all of ``text``.

    Where a chunk ends depends on the content of the line it ends with, not on
    its distance from the start, so inserting a line shifts nothing after the
    next cut.
    """
    bodies: list[str] = []
    current = ""
    for line in _lines(text):
        if current and len(current) + len(line) > MAX_CHARS:
            bodies.append(current)
            current = ""
        current += line
        if len(current) >= MIN_CHARS and zlib.crc32(line.encode()) % _CUT_EVERY == 0:
            bodies.append(current)
            current = ""
    if current:
        bodies.append(current)
    result: list[Chunk] = []
    before = ""
    for body in bodies:
        if body.strip():
            result.append(Chunk(_tail(before) + body))
        before = body
    return result


def _tail(text: str) -> str:
    """The end of ``text``, starting at a word where that costs little."""
    tail = text[-CONTEXT_CHARS:]
    if len(tail) < len(text):
        space = _SPACE.search(tail, 0, CONTEXT_CHARS // 3)
        if space:
            return tail[space.end() :]
    return tail
