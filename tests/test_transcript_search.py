"""Tests for local Claude transcript body search (token-free grep over .jsonl)."""

from __future__ import annotations

import asyncio
import json
import os
import signal

import pytest

from claude_code_core import transcript_scan, transcript_search
from claude_code_core.transcript_search import (
    TranscriptHit,
    make_snippet,
    scan_file_for_query,
    search_transcripts,
)

_SID_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
_SID_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"


def _write_transcript(path, blocks: list[tuple[str, str]]) -> None:
    """Write a .jsonl transcript. blocks = list of (role, text)."""
    with open(path, "w", encoding="utf-8") as f:
        for role, text in blocks:
            f.write(
                json.dumps(
                    {
                        "type": role,
                        "message": {"role": role, "content": [{"type": "text", "text": text}]},
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )


def test_make_snippet_centres_on_match() -> None:
    text = "x" * 200 + "NEEDLE" + "y" * 200
    snip = make_snippet(text, "needle", width=20)
    assert "NEEDLE" in snip
    assert snip.startswith("…") and snip.endswith("…")
    assert len(snip) < 80


def test_make_snippet_no_match_returns_head() -> None:
    snip = make_snippet("hello world", "zzz", width=20)
    assert snip.startswith("hello")


def test_scan_file_finds_japanese_body(tmp_path) -> None:
    p = tmp_path / f"{_SID_A}.jsonl"
    _write_transcript(
        p, [("user", "SharePointの書き込みが失敗する件を調べたい"), ("assistant", "了解です")]
    )
    snip = scan_file_for_query(str(p), "書き込みが失敗")
    assert snip is not None
    assert "書き込みが失敗" in snip


def test_scan_file_no_match_returns_none(tmp_path) -> None:
    p = tmp_path / f"{_SID_A}.jsonl"
    _write_transcript(p, [("user", "hello")])
    assert scan_file_for_query(str(p), "nonexistent") is None


async def test_search_transcripts_returns_hits(tmp_path) -> None:
    _write_transcript(tmp_path / f"{_SID_A}.jsonl", [("user", "deploy the JAIX dashboard tonight")])
    _write_transcript(tmp_path / f"{_SID_B}.jsonl", [("user", "unrelated conversation")])
    hits = await search_transcripts(str(tmp_path), "JAIX", limit=10)
    assert [h.session_id for h in hits] == [_SID_A]
    assert isinstance(hits[0], TranscriptHit)
    assert "JAIX" in hits[0].snippet


async def test_search_transcripts_case_insensitive(tmp_path) -> None:
    _write_transcript(tmp_path / f"{_SID_A}.jsonl", [("user", "The Substack Sync Broke")])
    hits = await search_transcripts(str(tmp_path), "substack", limit=10)
    assert len(hits) == 1


async def test_search_transcripts_respects_limit(tmp_path) -> None:
    for i in range(5):
        sid = f"{i}{_SID_A[1:]}"
        _write_transcript(tmp_path / f"{sid}.jsonl", [("user", "common keyword here")])
    hits = await search_transcripts(str(tmp_path), "common keyword", limit=2)
    assert len(hits) == 2


async def test_search_transcripts_missing_root_is_empty() -> None:
    assert await search_transcripts("/no/such/dir", "x", limit=5) == []


async def test_search_transcripts_blank_query_is_empty(tmp_path) -> None:
    _write_transcript(tmp_path / f"{_SID_A}.jsonl", [("user", "hello")])
    assert await search_transcripts(str(tmp_path), "   ", limit=5) == []


async def test_search_transcripts_python_fallback(tmp_path) -> None:
    """With grep disabled, the pure-Python scan path must still find matches."""
    _write_transcript(tmp_path / f"{_SID_A}.jsonl", [("user", "find me without grep")])
    hits = await search_transcripts(str(tmp_path), "without grep", limit=10, use_grep=False)
    assert [h.session_id for h in hits] == [_SID_A]


async def test_the_relay_process_reads_no_transcript(tmp_path, monkeypatch) -> None:
    """Read here, even in a thread, gigabytes of JSON starve the event loop (ADR-0054)."""

    def refuse(*args, **kwargs):
        raise AssertionError("read in the relay")

    monkeypatch.setattr(transcript_scan, "find_hits", refuse)
    monkeypatch.setattr(transcript_scan, "scan_file_for_query", refuse)
    _write_transcript(tmp_path / f"{_SID_A}.jsonl", [("user", "請求書の件について")])
    [hit] = await search_transcripts(str(tmp_path), "請求書の件", limit=5)
    assert hit.session_id == _SID_A
    assert "請求書の件" in hit.snippet


async def test_only_a_few_searches_run_at_once(monkeypatch, tmp_path) -> None:
    running = most = 0

    async def scan(request) -> list:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.01)
        running -= 1
        return []

    monkeypatch.setattr(transcript_search, "_scan", scan)
    await asyncio.gather(*(search_transcripts(str(tmp_path), "x") for _ in range(12)))
    assert most == transcript_search._MAX_SEARCHES


async def test_a_cancelled_search_takes_its_process_down(tmp_path, monkeypatch) -> None:
    script = tmp_path / "slow.py"
    script.write_text("import time; time.sleep(60)")
    monkeypatch.setattr(transcript_scan, "__file__", str(script))
    started = []
    real = asyncio.create_subprocess_exec

    async def spawn(*args, **kwargs):
        started.append(await real(*args, **kwargs))
        return started[-1]

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.3):
            await search_transcripts(str(tmp_path), "x")
    assert started[0].returncode == -signal.SIGKILL


async def test_a_failed_search_answers_nothing_and_is_logged(tmp_path, monkeypatch, caplog) -> None:
    script = tmp_path / "broken.py"
    script.write_text("raise SystemExit('broken')")
    monkeypatch.setattr(transcript_scan, "__file__", str(script))
    assert await search_transcripts(str(tmp_path), "private words") == []
    assert "Transcript search failed" in caplog.text
    assert "private words" not in caplog.text


@pytest.mark.parametrize("use_grep", [True, False])
def test_the_newest_hits_come_first_and_end_the_search(tmp_path, monkeypatch, use_grep) -> None:
    monkeypatch.setattr(transcript_scan, "_BATCH_FILES", 2)
    for i in range(9):
        path = tmp_path / f"{i}{_SID_A[1:]}.jsonl"
        _write_transcript(path, [("user", "needle" if i % 2 else "hay")])
        os.utime(path, (1000 + i, 1000 + i))
    parsed = []
    real = transcript_scan.scan_file_for_query
    monkeypatch.setattr(
        transcript_scan,
        "scan_file_for_query",
        lambda path, query: parsed.append(path) or real(path, query),
    )
    hits = transcript_scan.find_hits(
        str(tmp_path), "NEEDLE", limit=2, scan_cap=100, use_grep=use_grep
    )
    assert [h.session_id[0] for h in hits] == ["7", "5"]
    assert len(parsed) == (2 if use_grep else 4)


def test_a_missing_grep_falls_back_to_the_newest_files(tmp_path, monkeypatch) -> None:
    _write_transcript(tmp_path / f"{_SID_A}.jsonl", [("user", "needle")])

    def missing(*args, **kwargs):
        raise FileNotFoundError("grep")

    monkeypatch.setattr(transcript_scan.subprocess, "run", missing)
    [hit] = transcript_scan.find_hits(str(tmp_path), "needle", limit=5, scan_cap=5)
    assert hit.session_id == _SID_A


def test_a_file_deleted_meanwhile_does_not_lose_the_others(tmp_path) -> None:
    kept = tmp_path / f"{_SID_A}.jsonl"
    _write_transcript(kept, [("user", "needle")])
    gone = tmp_path / f"{_SID_B}.jsonl"
    assert transcript_scan._grep((gone, kept), "needle") == [kept]
