"""Rewriting requests and restoring responses in the Messages format."""

from __future__ import annotations

import asyncio
import json

import pytest

from claude_code_core.privacy.anthropic_messages import (
    RequestRefusedError,
    RequestRewriter,
    StreamRestorer,
    split_tail,
)
from tests.anonymize_rigs import ListDetector, make_conversation, sse

NAMES = {"鳴瀬水産": "org", "Nightjar": "project", "HKDFS02": "host", "CORP\\sato": "person"}


async def send(conversation, body):
    rewriter = RequestRewriter(conversation)
    await conversation.inspect(rewriter.texts(body))
    return rewriter.rewrite(body), rewriter


def answer(conversation, blocks, piece=7):
    """Stream ``blocks`` through the restorer; returns what the CLI assembles."""
    restorer = StreamRestorer(conversation)
    texts: dict[int, str] = {}
    for frame in sse(blocks, piece=piece).split(b"\n\n"):
        if not frame:
            continue
        for event in restorer.feed(json.loads(frame.split(b"data: ", 1)[1])):
            if event["type"] == "content_block_delta":
                delta = event["delta"]
                part = delta.get("text", delta.get("partial_json", delta.get("thinking", "")))
                texts[event["index"]] = texts.get(event["index"], "") + part
    return texts


async def test_every_place_text_can_be_is_rewritten():
    conversation = make_conversation(ListDetector(NAMES))
    name = "鳴瀬水産"
    body = {
        "model": "m",
        "system": [{"type": "text", "text": f"cwd {name}"}],
        "tools": [
            {
                "name": "Agent",
                "description": f"asks {name}",
                "input_schema": {"properties": {"name": {"description": name, "enum": [name]}}},
            }
        ],
        "output_config": {"format": {"schema": {"description": name}}},
        "a_field_from_the_future": {"note": [name]},
        "messages": [
            {"role": "user", "content": name},
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": "t1",
                        "name": "Write",
                        "input": {"name": name, "id": name, "type": name, "data": [{name: name}]},
                    }
                ],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t1",
                        "content": [{"type": "text", "text": name}],
                    },
                    {"type": "a_block_from_the_future", "payload": name, "title": name},
                ],
            },
            {"role": "system", "content": [{"type": "text", "text": name}]},
        ],
    }
    sent, _ = await send(conversation, body)
    assert name not in json.dumps(sent, ensure_ascii=False)
    assert sent["messages"][1]["content"][0]["name"] == "Write"
    assert list(sent["tools"][0]["input_schema"]["properties"]) == ["name"]


@pytest.mark.parametrize(
    "body",
    [
        {"system": [{"type": "text", "text": "x-anthropic-billing-header: Nightjar"}]},
        {"system": "x-anthropic-billing-header: cc_version=1; Nightjar"},
        {"messages": [{"role": "user", "content": "x-anthropic-billing-header: Nightjar"}]},
    ],
)
async def test_text_cannot_pass_itself_off_as_the_attribution_block(body):
    sent, _ = await send(make_conversation(ListDetector(NAMES)), {"messages": [], **body})
    assert "Nightjar" not in json.dumps(sent)


async def test_the_attribution_block_is_not_touched():
    conversation = make_conversation(ListDetector({"sdk-cli": "org"}))
    line = "x-anthropic-billing-header: cc_version=1; cc_entrypoint=sdk-cli;"
    sent, _ = await send(conversation, {"system": [{"type": "text", "text": line}], "messages": []})
    assert sent["system"][0]["text"] == line


@pytest.mark.parametrize("piece", [1, 2, 3, 5, 11, 1000])
async def test_names_split_across_stream_pieces_are_restored(piece):
    conversation = make_conversation(ListDetector(NAMES))
    await send(
        conversation,
        {
            "messages": [
                {"role": "user", "content": "鳴瀬水産 Nightjar HKDFS02 CORP\\sato x@y-z.example"}
            ]
        },
    )
    render = conversation.names.render
    text = render("鳴瀬水産のHKDFS02。x@y-z.example, Nightjar") + " org- person-00"
    tool = {"command": render('echo "CORP\\sato" > HKDFS02\n鳴瀬水産')}
    texts = answer(
        conversation,
        [
            {"type": "text", "text": text},
            {"type": "tool_use", "id": "t", "name": "Bash", "input": tool},
        ],
        piece,
    )
    assert texts[0] == "鳴瀬水産のHKDFS02。x@y-z.example, Nightjar org- person-00"
    assert json.loads(texts[1]) == {"command": 'echo "CORP\\sato" > HKDFS02\n鳴瀬水産'}


def test_only_a_possible_alias_is_held_back():
    assert split_tail("done.") == ("done.", "")
    assert split_tail("see org-0") == ("see ", "org-0")
    assert split_tail("see org-001") == ("see ", "org-001")
    assert split_tail("person-001@exam") == ("", "person-001@exam")
    assert split_tail("at 203.0.113.1") == ("at ", "203.0.113.1")


async def test_what_was_sent_is_sent_again_unchanged_when_a_new_name_appears():
    detector = ListDetector({"Nightjar": "project"})
    conversation = make_conversation(detector)
    first = {"role": "user", "content": "Nightjar and Thornbury"}
    sent, _ = await send(conversation, {"messages": [first]})
    detector.names["Thornbury"] = "org"
    more = [first, {"role": "user", "content": "Thornbury again"}]
    again, _ = await send(conversation, {"messages": more})
    assert again["messages"][0] == sent["messages"][0]
    assert "Thornbury" not in again["messages"][1]["content"]
    assert conversation.leftovers("Nightjar and Thornbury") == 1


async def test_the_models_own_words_go_back_as_it_wrote_them():
    detector = ListDetector(NAMES)
    conversation = make_conversation(detector)
    await send(conversation, {"messages": [{"role": "user", "content": "Nightjar"}]})
    raw = "PROJECT-001 runs on Kestrelbox"
    tool = {"path": "/srv/Project-001", "note": "Kestrelbox"}
    texts = answer(
        conversation,
        [
            {"type": "text", "text": raw},
            {"type": "tool_use", "id": "t", "name": "Bash", "input": tool},
        ],
    )
    assert texts[0] == "Nightjar runs on Kestrelbox"
    detector.names["Kestrelbox"] = "host"
    history = [
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": texts[0]},
                {"type": "tool_use", "id": "t", "name": "Bash", "input": json.loads(texts[1])},
            ],
        }
    ]
    read = len(detector.read)
    sent, _ = await send(conversation, {"messages": history})
    assert sent["messages"][0]["content"][0]["text"] == raw
    assert sent["messages"][0]["content"][1]["input"] == tool
    assert len(detector.read) == read


async def test_thinking_from_before_anonymization_is_dropped_and_own_thinking_kept():
    conversation = make_conversation(ListDetector(NAMES))
    own = {"type": "thinking", "thinking": "about org-001", "signature": "own"}
    answer(conversation, [own])
    body = {
        "messages": [
            {"role": "assistant", "content": [{**own, "signature": "c2lnbmVk"}]},
            {"role": "assistant", "content": [own, {"type": "text", "text": "ok"}]},
        ]
    }
    sent, rewriter = await send(conversation, body)
    assert "c2lnbmVk" not in json.dumps(sent)
    assert sent["messages"][0]["content"][0]["type"] == "text"
    assert sent["messages"][1]["content"][0] == own
    assert rewriter.dropped_thinking == 1


@pytest.mark.parametrize("kind", ["image", "document"])
async def test_files_the_detector_cannot_read_are_withheld(kind):
    conversation = make_conversation(ListDetector(NAMES))
    source = {"type": "base64", "media_type": "image/png", "data": "QUJD"}
    result = {
        "type": "tool_result",
        "tool_use_id": "t",
        "content": [{"type": kind, "source": source}],
    }
    sent, rewriter = await send(conversation, {"messages": [{"role": "user", "content": [result]}]})
    assert "QUJD" not in json.dumps(sent)
    assert rewriter.withheld == 1


@pytest.mark.parametrize(
    "extra",
    [
        {"tools": [{"type": "web_search_20260209", "name": "web_search"}]},
        {"tools": [{"type": "code_execution_20250825", "name": "code_execution"}]},
        {"mcp_servers": [{"type": "url", "url": "https://mcp.example"}]},
        {"attachments": [{"type": "base64", "data": "QUJD"}]},
    ],
)
async def test_what_runs_at_the_provider_is_refused(extra):
    conversation = make_conversation(ListDetector(NAMES))
    with pytest.raises(RequestRefusedError):
        await send(conversation, {"messages": [], **extra})


async def test_a_restarted_conversation_sends_the_same_bytes(tmp_path):
    detector = ListDetector({"Nightjar": "project"})
    body = {"messages": [{"role": "user", "content": "Nightjar and Thornbury"}]}
    conversation = make_conversation(detector, tmp_path)
    sent, _ = await send(conversation, body)
    conversation.save()
    detector.names["Thornbury"] = "org"
    read = len(detector.read)
    again, _ = await send(make_conversation(detector, tmp_path), body)
    assert again == sent
    assert len(detector.read) == read
    stored = (
        (tmp_path / "conversation.json").read_text() + (tmp_path / "clean.txt").read_text()
        if (tmp_path / "clean.txt").exists()
        else (tmp_path / "conversation.json").read_text()
    )
    assert "Nightjar" not in stored and "Thornbury" not in stored


async def test_an_interrupted_inspection_continues_where_it_stopped(tmp_path):
    detector = ListDetector(NAMES)
    text = "\n".join(f"line {i} " + "word " * 40 for i in range(120))
    whole = make_conversation(ListDetector(NAMES))
    count = await whole.inspect([text])
    original = detector.detect

    async def stops_midway(texts):
        if len(detector.read) >= 16:
            raise asyncio.CancelledError
        return await original(texts)

    detector.detect = stops_midway
    with pytest.raises(asyncio.CancelledError):
        await make_conversation(detector, tmp_path).inspect([text])
    detector.detect = original
    assert await make_conversation(detector, tmp_path).inspect([text]) == count - 16
    assert len(detector.read) == count
