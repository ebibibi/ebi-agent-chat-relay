"""Codex Responses transport, with a loopback model."""

import json

import pytest
from aiohttp import web

from claude_code_core.privacy.relay import AnonymizingRelay
from tests.anonymize_rigs import ListDetector, make_conversation
from tests.test_anonymize_relay import post


@pytest.mark.parametrize(
    "extra",
    [
        {"previous_response_id": "x"},
        {"tools": [{"type": "web_search"}]},
        {"input": [{"type": "file"}]},
        {"stream": False},
    ],
)
async def test_refuse_unknown(extra):
    async with AnonymizingRelay(
        make_conversation(ListDetector({})), "http://127.0.0.1:1", codex_key="test"
    ) as relay:
        assert (
            await post(
                relay.base_url + "/responses",
                dict(
                    {
                        "model": "gpt-5.4",
                        "stream": True,
                        "input": [{"type": "message", "role": "user", "content": "hello"}],
                    },
                    **extra,
                ),
            )
        )[0] == 400
        assert not relay.stats.requests


async def test_roundtrip(unused_tcp_port):
    async def answer(request):
        data = await request.json()
        assert "Nightjar" not in str(data) + str(request.headers)
        assert request.headers["Authorization"] == "Bearer test"
        alias = data["input"][0]["content"]
        assert alias and json.loads(data["input"][1]["arguments"])["cmd"] == alias
        assert data["input"][2]["output"] == alias
        event = {
            "type": "response.output_item.done",
            "item": {
                "type": "function_call",
                "name": "exec_command",
                "arguments": json.dumps({"cmd": alias}),
            },
        }
        return web.Response(
            text="data: " + json.dumps(event) + "\n\n", content_type="text/event-stream"
        )

    app = web.Application()
    app.router.add_post("/responses", answer)
    server = web.AppRunner(app)
    await server.setup()
    await web.TCPSite(server, "127.0.0.1", unused_tcp_port).start()
    try:
        async with AnonymizingRelay(
            make_conversation(ListDetector({"Nightjar": "project"})),
            f"http://127.0.0.1:{unused_tcp_port}",
            codex_key="test",
        ) as relay:
            body = {
                "model": "gpt-5.4",
                "stream": True,
                "input": [
                    {"type": "message", "role": "system", "content": "Nightjar"},
                    {
                        "type": "function_call",
                        "call_id": "call_1",
                        "name": "exec_command",
                        "arguments": json.dumps({"cmd": "Nightjar"}),
                    },
                    {"type": "function_call_output", "call_id": "call_1", "output": "Nightjar"},
                ],
            }
            status, text, _ = await post(
                relay.base_url + "/responses", body, headers={"X-Codex-Turn-Metadata": "Nightjar"}
            )
            assert status == 200 and "Nightjar" in text
    finally:
        await server.cleanup()


async def test_split_alias_and_overlapping_email():
    from claude_code_core.privacy.codex_responses import Events, Responses

    conv = make_conversation(ListDetector({"Contact sakura": "person", "Nightjar": "project"}))
    body = {
        "model": "gpt-5.4",
        "stream": True,
        "input": [
            {
                "type": "message",
                "role": "user",
                "content": "Contact sakura@example.test for Nightjar",
            }
        ],
    }
    rewriter = Responses(conv)
    await conv.inspect(rewriter.texts(body))
    sent = rewriter.rewrite(body)["input"][0]["content"]
    assert "@example.invalid" in sent and "example.test" not in sent
    alias = conv.names.render("Nightjar")
    assert alias != "Nightjar"
    stream = Events(conv)
    for part in (alias[:2], alias[2:]):
        assert not stream.frame(
            b"data: " + json.dumps(dict(type="response.output_text.delta", delta=part)).encode()
        )
    frames = stream.frame(
        b"data: " + json.dumps(dict(type="response.output_text.done", text=alias)).encode()
    )
    assert frames.count(b"Nightjar") == 2


async def test_no_key_no_direct_fallback(monkeypatch, tmp_path):
    from claude_code_core.codex_runner import CodexRunner

    monkeypatch.delenv("CCDB_ANONYMIZE_CODEX_API_KEY", raising=False)
    monkeypatch.setenv("CCDB_CODEX_TRANSPORT", "app-server")
    runner = CodexRunner(command="/nonexistent", working_dir=str(tmp_path))
    runner.anonymize = True
    for candidate in (runner, runner.clone()):
        events = [e async for e in candidate.run("test")]
        assert len(events) == 1 and "CCDB_ANONYMIZE_CODEX_API_KEY" in events[0].error
