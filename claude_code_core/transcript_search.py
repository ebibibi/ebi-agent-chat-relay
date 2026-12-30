"""Token-free body search over local Claude Code transcripts.

Every Claude Code session writes its full conversation to a JSONL transcript
under ``~/.claude/projects/<escaped-cwd>/<session_id>.jsonl``.  The per-thread
``summary`` search (see ``SessionRepository.search``) only covers the opening
prompt; this module searches the *body* of past conversations — the "I remember
doing something mid-thread, where did it go?" case — without spending a single
AI token.

The files are read by a process of its own (see :mod:`.transcript_scan`), at low priority and
only a few searches at a time, so that a search cannot hold up the relay.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import sys
from contextlib import suppress
from pathlib import Path
from weakref import WeakKeyDictionary

from . import transcript_scan
from .transcript_scan import SESSION_FILE_RE, TranscriptHit, make_snippet, scan_file_for_query

__all__ = [
    "TranscriptHit",
    "default_transcripts_root",
    "find_transcript",
    "make_snippet",
    "scan_file_for_query",
    "search_transcripts",
]

logger = logging.getLogger(__name__)

# Upper bound on transcript files parsed for a snippet in one search without grep.
_DEFAULT_SCAN_CAP = 400
#: Searches that read transcripts at the same time; the others wait their turn.
_MAX_SEARCHES = 3
_NICENESS = 10

_turns: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()


def default_transcripts_root() -> str | None:
    """The standard Claude Code transcript location, or None if absent."""
    root = Path.home() / ".claude" / "projects"
    return str(root) if root.is_dir() else None


def find_transcript(session_id: str, root: str | None) -> str | None:
    """Path to one session's transcript, or None if it isn't on this machine.

    The project directory is derived from the session's working directory, which
    callers generally don't have, so this searches every project directory rather
    than reconstructing the path. The id is validated first because it reaches a
    filesystem glob: anything that isn't exactly a session filename is refused
    rather than allowed to escape ``root``.
    """
    if not root or not SESSION_FILE_RE.match(f"{session_id}.jsonl"):
        return None
    root_path = Path(root)
    if not root_path.is_dir():
        return None
    for project_dir in sorted(root_path.iterdir()):
        candidate = project_dir / f"{session_id}.jsonl"
        if candidate.is_file():
            return str(candidate)
    return None


def _turn() -> asyncio.Semaphore:
    return _turns.setdefault(asyncio.get_running_loop(), asyncio.Semaphore(_MAX_SEARCHES))


async def _scan(request: dict[str, object]) -> list[TranscriptHit]:
    """Run :func:`.transcript_scan.find_hits` in a process of its own.

    A caller that gives up takes the process and its ``grep`` children down with it.
    """
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        transcript_scan.__file__,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    try:
        with suppress(OSError, AttributeError):  # the search only loses its low priority
            os.setpriority(os.PRIO_PROCESS, proc.pid, _NICENESS)
        stdout, stderr = await proc.communicate(json.dumps(request).encode())
    except asyncio.CancelledError:
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                if hasattr(os, "killpg"):
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
        await proc.wait()
        raise
    if proc.returncode != 0:
        # The query stays out of the log.
        reason = stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
        logger.error("Transcript search failed (exit %s): %s", proc.returncode, reason)
        return []
    return [TranscriptHit(**hit) for hit in json.loads(stdout)]


async def search_transcripts(
    root: str | None,
    query: str,
    *,
    limit: int = 10,
    scan_cap: int = _DEFAULT_SCAN_CAP,
    use_grep: bool = True,
) -> list[TranscriptHit]:
    """Find transcripts whose conversation body contains ``query``.

    Args:
        root: Directory holding ``<session_id>.jsonl`` transcripts (recursively).
        query: Keyword (case-insensitive substring). Blank returns [].
        limit: Maximum number of hits (newest first).
        scan_cap: Max files parsed on the pure-Python fallback path.
        use_grep: Set False to force the pure-Python scan (tests / no grep).
    """
    query = query.strip()
    if not root or not query or not Path(root).is_dir():
        return []

    async with _turn():
        return await _scan(
            {
                "root": root,
                "query": query,
                "limit": limit,
                "scan_cap": scan_cap,
                "use_grep": use_grep,
            }
        )
