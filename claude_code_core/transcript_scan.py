"""The work of one transcript search, run in a process of its own.

Reading gigabytes of transcripts in a thread of the relay starves its event loop: Python runs
one thread at a time, so a few searches at once held up every Console request for up to a
minute (ADR-0054). ``transcript_search`` starts this file as a script, writes the request to its
standard input and reads the hits from its standard output. It must import nothing but the
standard library, so it starts quickly and does not depend on the import path.

Transcripts are searched newest first in batches: ``grep`` finds the files of a batch that
contain the keyword, and only those are parsed. The search ends with the batch that completes
the requested number of hits, so a common word does not read the whole history.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import deque
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from itertools import batched
from pathlib import Path

# Transcript files are named "<uuid>.jsonl"; the uuid is the session_id.
SESSION_FILE_RE = re.compile(r"^[0-9a-f\-]{36}\.jsonl$")
_SNIPPET_WIDTH = 60
#: Files per ``grep`` call, and how many of those calls one search runs side by side.
_BATCH_FILES = 250
_PARALLEL_BATCHES = 3


@dataclass(frozen=True)
class TranscriptHit:
    """A transcript file whose conversation body contains the query."""

    session_id: str
    path: str
    snippet: str
    mtime: float


def make_snippet(text: str, query: str, width: int = _SNIPPET_WIDTH) -> str:
    """Return a one-line snippet of ``text`` centred on the first ``query`` hit."""
    flat = " ".join(text.split())
    idx = flat.lower().find(query.lower())
    if idx < 0:
        return flat[: width * 2].strip()
    start = max(0, idx - width)
    end = min(len(flat), idx + len(query) + width)
    snippet = flat[start:end].strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(flat):
        snippet = snippet + "…"
    return snippet


def _iter_text_blocks(obj: object) -> Iterator[str]:
    """Yield human-readable text from one parsed transcript line."""
    if not isinstance(obj, dict):
        return
    message = obj.get("message")
    if not isinstance(message, dict):
        return
    content = message.get("content")
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = block.get("text")
                if isinstance(text, str):
                    yield text


def scan_file_for_query(path: str, query: str) -> str | None:
    """Return a snippet for the first message text matching ``query``, else None."""
    needle = query.lower()
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                # Cheap prefilter: transcript text is stored as raw UTF-8, so a
                # match in any message block is present in the raw line too.
                if needle not in line.lower():
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                for text in _iter_text_blocks(obj):
                    if needle in text.lower():
                        return make_snippet(text, query)
    except OSError:
        return None
    return None


def _transcript_paths(root: str) -> list[Path]:
    """All session transcript files under ``root``, newest first."""
    base = Path(root)
    files = [
        f for f in (*base.glob("*.jsonl"), *base.glob("*/*.jsonl")) if SESSION_FILE_RE.match(f.name)
    ]
    files.sort(key=lambda p: _safe_mtime(p), reverse=True)
    return files


def _safe_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _grep(files: tuple[Path, ...], query: str) -> list[Path] | None:
    """Those of *files* that contain *query*, in the same order; None without a usable grep."""
    command = ["grep", "-ilFIs", "-e", query, "--", *map(str, files)]
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    # 0 = matches, 1 = none, 2 = error: also when one file was deleted meanwhile.
    if done.returncode not in (0, 1, 2):
        return None
    found = set(done.stdout.decode("utf-8", "surrogateescape").splitlines())
    return [f for f in files if str(f) in found]


def _candidates(files: list[Path], query: str, scan_cap: int, use_grep: bool) -> Iterator[Path]:
    """The files worth parsing, newest first; without grep the *scan_cap* newest ones."""
    if not use_grep:
        yield from files[:scan_cap]
        return
    batches = batched(files, _BATCH_FILES)
    with ThreadPoolExecutor(_PARALLEL_BATCHES) as pool:
        running: deque[Future[list[Path] | None]] = deque()
        try:
            while True:
                while len(running) < _PARALLEL_BATCHES and (batch := next(batches, None)):
                    running.append(pool.submit(_grep, batch, query))
                if not running:
                    return
                found = running.popleft().result()
                if found is None:
                    yield from files[:scan_cap]
                    return
                yield from found
        finally:
            for future in running:
                future.cancel()


def find_hits(
    root: str, query: str, *, limit: int, scan_cap: int, use_grep: bool = True
) -> list[TranscriptHit]:
    """The newest transcripts whose conversation contains *query*, at most *limit* (blocking)."""
    hits: list[TranscriptHit] = []
    for path in _candidates(_transcript_paths(root), query, scan_cap, use_grep):
        snippet = scan_file_for_query(str(path), query)
        if snippet is None:
            continue
        hits.append(TranscriptHit(path.stem, str(path), snippet, _safe_mtime(path)))
        if len(hits) >= limit:
            break
    return hits


if __name__ == "__main__":
    print(json.dumps([asdict(hit) for hit in find_hits(**json.load(sys.stdin))]))
