"""The detector process: started late, shared, and never trusted when it falters."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from aiohttp import web

from claude_code_core.privacy import detector as module
from claude_code_core.privacy.detector import (
    DetectorError,
    Finding,
    ReviewingDetector,
    WorkerCommand,
    WorkerDetector,
)
from claude_code_core.privacy.detector_worker import as_written, japanese_lines, pieces
from claude_code_core.privacy.inspector import LocalLlmInspector
from tests.anonymize_rigs import ListDetector

WORKER = """
import json, os, sys, time
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    text = request["texts"][0]
    if text == "die":
        sys.exit(1)
    if text == "fail":
        print(json.dumps({"id": request["id"], "error": "RuntimeError"}), flush=True)
        continue
    if text == "garbage":
        print("not json", flush=True)
        continue
    if text == "short":
        print(json.dumps({"id": request["id"], "found": []}), flush=True)
        continue
    if text == "slow":
        time.sleep(0.5)
    if text == "env":
        found = [[[",".join(sorted(os.environ)), "term"]]]
    else:
        found = [[[t, "org"]] for t in request["texts"]]
    print(json.dumps({"id": request["id"], "found": found}), flush=True)
"""


@pytest.fixture
async def worker(tmp_path, monkeypatch):
    script = tmp_path / "worker.py"
    script.write_text(WORKER)
    monkeypatch.setattr(module, "_WORKER", script)
    command = WorkerCommand(Path(sys.executable), tmp_path, tmp_path, 1, "test/1")
    detector = WorkerDetector(command)
    yield detector
    await detector.close()


async def test_answers_keep_the_order_of_the_texts(worker):
    texts = [f"text {i}" for i in range(11)]
    assert await worker.detect(texts) == [[Finding(t, "org")] for t in texts]


@pytest.mark.parametrize("text", ["die", "fail", "garbage", "short"])
async def test_every_failure_is_an_error_and_the_next_text_starts_afresh(worker, text):
    with pytest.raises(DetectorError):
        await worker.detect([text])
    assert await worker.detect(["again"]) == [[Finding("again", "org")]]


async def test_a_worker_that_does_not_answer_in_time_is_replaced(worker, monkeypatch):
    monkeypatch.setattr(module, "BATCH_TIMEOUT_SECONDS", 0.1)
    with pytest.raises(DetectorError):
        await worker.detect(["slow"])
    monkeypatch.setattr(module, "BATCH_TIMEOUT_SECONDS", 10)
    assert await worker.detect(["again"]) == [[Finding("again", "org")]]


async def test_a_cancelled_question_does_not_answer_the_next_one(worker):
    asked = asyncio.create_task(worker.detect(["slow"]))
    await asyncio.sleep(0.2)
    asked.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asked
    assert await worker.detect(["next"]) == [[Finding("next", "org")]]


async def test_conversations_take_turns(worker):
    done: list[str] = []

    async def ask(name: str, count: int) -> None:
        await worker.detect([f"{name} {i}" for i in range(count)])
        done.append(name)

    await asyncio.gather(ask("long", 200), ask("short", 1))
    assert done == ["short", "long"]


async def test_it_gets_no_credentials(worker, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fictional")
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "fictional")
    [[names]] = await worker.detect(["env"])
    assert "ANTHROPIC_API_KEY" not in names.value and "DISCORD" not in names.value


async def test_a_missing_interpreter_is_an_error(tmp_path):
    command = WorkerCommand(tmp_path / "none", tmp_path, tmp_path, 1, "test/1")
    with pytest.raises(DetectorError):
        await WorkerDetector(command).detect(["text"])


async def test_an_idle_worker_is_stopped_and_comes_back(worker):
    worker._idle_seconds = 0.05
    await worker.detect(["one"])
    process = worker._process
    assert await asyncio.wait_for(process.wait(), 5) == 0
    assert await worker.detect(["two"]) == [[Finding("two", "org")]]


def test_a_long_text_is_split_without_losing_a_name_at_the_cut():
    text = "あ" * 495 + "鳴瀬水産" + "い" * 495
    parts = list(pieces(text, lambda t: len(t) <= 600))
    assert len(parts) > 1 and any("鳴瀬水産" in p for p in parts)


def test_a_tokenizers_word_is_found_as_it_was_written():
    assert as_written("桐生沙耶", "担当は桐生 沙耶です") == "桐生 沙耶"
    assert as_written("[UNK]生", "担当は桐生です") == "は桐生" or as_written(
        "[UNK]生", "担当は桐生です"
    ).endswith("桐生")
    assert as_written("[UNK]", "text") is None


# --------------------------------------------------------------- second stage


async def review(reply: dict, **options):
    """Ask a second stage that answers ``reply`` about one text."""
    seen = {}

    async def answer(request: web.Request) -> web.Response:
        seen.update(path=request.path, key=request.headers.get("Authorization"))
        return web.json_response(reply)

    app = web.Application()
    app.router.add_post("/{path:.*}", answer)
    server = web.AppRunner(app)
    await server.setup()
    await web.TCPSite(server, "127.0.0.1", 0).start()
    url = f"http://127.0.0.1:{server.addresses[0][1]}/v1"
    try:
        reviewer = LocalLlmInspector(base_url=url, model="m", api="openai", **options)
        first = ListDetector({"Nightjar": "project"})
        return await ReviewingDetector(first, reviewer).detect(["Nightjar and Bluefinch"]), seen
    finally:
        await server.cleanup()


def completion(content: str, reason: str = "stop", tokens: int | None = 900) -> dict:
    choice = {"finish_reason": reason, "message": {"content": content}}
    return {"choices": [choice], "usage": {"prompt_tokens": tokens}}


async def test_a_second_stage_with_the_openai_api_adds_what_the_first_missed():
    suspects = '{"suspects": [{"value": "Bluefinch", "kind": "org", "reason": "a name"}]}'
    [found], seen = await review(completion(suspects), api_key="fictional")
    assert {f.value for f in found} == {"Nightjar", "Bluefinch"}
    assert seen == {"path": "/v1/chat/completions", "key": "Bearer fictional"}


@pytest.mark.parametrize(
    "reply",
    [
        completion("[]"),
        completion('{"suspects": []}', "length"),
        completion('{"suspects": []}', tokens=20),
        completion('{"suspects": []}', tokens=None),
        {"error": "x"},
    ],
)
async def test_a_second_stage_that_cannot_answer_stops_the_detection(reply):
    with pytest.raises(DetectorError):
        await review(reply)


def test_a_japanese_line_is_read_alone_whatever_number_stands_before_it():
    line = "出席: ふじいさん、当社 羽村"
    for text in (f"# memo\n{line}\n", f"1\t# memo\n2\t{line}", f"  12→{line}\n13→end"):
        assert japanese_lines(text) == [line]
    # The whole text has been read already.
    assert japanese_lines(line) == []
