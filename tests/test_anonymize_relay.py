"""The relay as a server: who may use it, what it forwards, what it writes down."""

from __future__ import annotations

import asyncio
import json
import logging

import aiohttp
import pytest
from aiohttp import web
from multidict import CIMultiDict

from claude_code_core.privacy.relay import AnonymizingRelay
from tests.anonymize_rigs import ListDetector, ScriptedModel, make_conversation

NAMES = {"Nightjar": "project"}
BODY = {"model": "m", "messages": [{"role": "user", "content": "Nightjar"}]}


def say(text: str):
    return lambda _body: [{"type": "text", "text": text}]


async def post(url: str, body=BODY, **options) -> tuple[int, str, CIMultiDict[str]]:
    async with aiohttp.ClientSession() as client:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        async with client.post(url, data=data, **options) as answer:
            return answer.status, await answer.text(), CIMultiDict(answer.headers)


async def test_it_listens_on_loopback_and_needs_its_token():
    async with (
        ScriptedModel(say("ok")) as model,
        AnonymizingRelay(make_conversation(ListDetector(NAMES)), model.url) as relay,
    ):
        assert relay._runner.addresses[0][0] == "127.0.0.1"
        origin = relay.base_url.rpartition("/")[0]
        for path in ("/v1/messages", "/wrong/v1/messages", ""):
            assert (await post(origin + path))[0] == 404
        assert model.bodies == []
        assert (await post(f"{relay.base_url}/v1/messages"))[0] == 200


async def test_only_inference_is_forwarded():
    async with (
        ScriptedModel(say("ok")) as model,
        AnonymizingRelay(make_conversation(ListDetector(NAMES)), model.url) as relay,
    ):
        for path in ("/v1/files", "/api/event_logging/batch", "/v1/messages/batches"):
            assert (await post(relay.base_url + path))[0] == 404
        assert model.bodies == []


async def test_credentials_pass_and_neither_they_nor_names_are_logged(caplog):
    caplog.set_level(logging.DEBUG)
    secret = "Bearer fictional-credential"
    async with (
        ScriptedModel(say("project-001 is ready")) as model,
        AnonymizingRelay(make_conversation(ListDetector(NAMES)), model.url) as relay,
    ):
        url = f"{relay.base_url}/v1/messages?beta=true&customer=Nightjar"
        status, text, _ = await post(url, headers={"Authorization": secret})
        token = relay.base_url.rpartition("/")[2]
        assert token not in repr(relay)
    assert status == 200 and "Nightjar is ready" in text
    assert model.headers[0]["Authorization"] == secret
    assert model.paths == ["/v1/messages?beta=true"]
    assert "Nightjar" not in model.sent
    for hidden in ("fictional-credential", "Nightjar", token):
        assert hidden not in caplog.text


@pytest.mark.parametrize(
    ("body", "headers"),
    [
        (b"\x1f\x8b not json", {}),
        (b"[]", {}),
        (b"\x1f\x8b", {"Content-Encoding": "zstd"}),
        ({"messages": [{"role": "user", "content": 3}], "messages2": {"type": "base64"}}, {}),
        ({"messages": ["not a message"]}, {}),
    ],
)
async def test_what_it_cannot_read_it_does_not_send(body, headers):
    async with (
        ScriptedModel(say("ok")) as model,
        AnonymizingRelay(make_conversation(ListDetector(NAMES)), model.url) as relay,
    ):
        status, text, answered = await post(f"{relay.base_url}/v1/messages", body, headers=headers)
        assert model.bodies == []
        assert status == 400
        if headers:
            return  # aiohttp itself turned it away
        assert answered["x-should-retry"] == "false"
        assert json.loads(text)["error"]["type"] == "invalid_request_error"
        assert relay.failure


async def test_a_detector_failure_refuses_and_the_next_request_can_succeed():
    detector = ListDetector(NAMES)
    async with (
        ScriptedModel(say("ok")) as model,
        AnonymizingRelay(make_conversation(detector), model.url) as relay,
    ):
        detector.broken = True
        assert (await post(f"{relay.base_url}/v1/messages"))[0] == 400
        assert model.bodies == []
        detector.broken = False
        assert (await post(f"{relay.base_url}/v1/messages"))[0] == 200
        assert "Nightjar" not in model.sent


async def test_a_streamed_answer_is_restored_whatever_the_network_pieces():
    async with (
        ScriptedModel(say("ask project-001 now")) as model,
        AnonymizingRelay(make_conversation(ListDetector(NAMES)), model.url) as relay,
    ):
        _, text, _ = await post(f"{relay.base_url}/v1/messages", {**BODY, "stream": True})
    events = [json.loads(x[5:]) for x in text.splitlines() if x.startswith("data:")]
    said = "".join(e["delta"].get("text", "") for e in events if e["type"] == "content_block_delta")
    assert said == "ask Nightjar now"


async def test_errors_and_redirects_of_the_endpoint_are_passed_on():
    async def answer(request: web.Request) -> web.Response:
        if request.path.endswith("/count_tokens"):
            return web.Response(status=307, headers={"Location": "https://elsewhere.example/"})
        return web.json_response(
            {"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}},
            status=429,
            headers={"retry-after": "7"},
        )

    app = web.Application()
    app.router.add_route("*", "/{path:.*}", answer)
    upstream = web.AppRunner(app)
    await upstream.setup()
    await web.TCPSite(upstream, "127.0.0.1", 0).start()
    url = f"http://127.0.0.1:{upstream.addresses[0][1]}"
    try:
        async with AnonymizingRelay(make_conversation(ListDetector(NAMES)), url) as relay:
            status, text, headers = await post(f"{relay.base_url}/v1/messages")
            assert status == 429 and headers["retry-after"] == "7" and "slow down" in text
            url = f"{relay.base_url}/v1/messages/count_tokens"
            assert (await post(url, allow_redirects=False))[0] == 307
    finally:
        await upstream.cleanup()


async def test_an_unreachable_endpoint_is_an_error_not_a_hang():
    async with AnonymizingRelay(
        make_conversation(ListDetector(NAMES)), "http://127.0.0.1:9"
    ) as relay:
        status, text, _ = await asyncio.wait_for(post(f"{relay.base_url}/v1/messages"), 10)
    assert status == 502 and "Nightjar" not in text


async def test_latest_body_is_the_rewritten_request():
    from claude_code_core.privacy.sent import latest

    async with (
        ScriptedModel(say("ok")) as model,
        AnonymizingRelay(make_conversation(ListDetector(NAMES)), model.url, thread="321") as relay,
    ):
        assert (await post(relay.base_url + "/v1/messages"))[0] == 200
        assert latest("321") == model.bodies[0]
        assert "Nightjar" not in latest("321")
        assert latest("322") is None


async def test_first_inspection_outlasts_silence_budget(monkeypatch):
    from types import SimpleNamespace

    from claude_code_core.runner import ClaudeRunner
    from claude_code_core.types import MessageType

    monkeypatch.setattr("claude_code_core.runner._PREP_NOTICE", 0.005)
    runner = ClaudeRunner()
    runner.timeout_seconds = 0.04
    stream = asyncio.StreamReader()
    runner._process = SimpleNamespace(stdout=stream, returncode=0)
    relay = SimpleNamespace(preparing=True, prepared=asyncio.Event())
    runner._launch = SimpleNamespace(relay=relay)
    runner._prep_notice = False
    events = runner._read_stream()
    assert (await anext(events)).message_type == MessageType.SYSTEM

    async def finish():
        await asyncio.sleep(0.07)
        relay.preparing = False
        relay.prepared_at = asyncio.get_running_loop().time()
        relay.prepared.set()
        stream.feed_eof()

    task = asyncio.create_task(finish())
    assert [item async for item in events] == []
    await task


async def test_dictionary_added_after_history_blocks_stale_text():
    from claude_code_core.privacy.rules import AnonymizationRules

    state = make_conversation(ListDetector({}))
    async with ScriptedModel(say("ok")) as model, AnonymizingRelay(state, model.url) as relay:
        url = relay.base_url + "/v1/messages"
        assert (await post(url))[0] == 200
        assert "Nightjar" in model.sent
        state.names.use_rules(AnonymizationRules.from_dict({"terms": ["Nightjar"]}))
        assert (await post(url))[0] == 400
        assert len(model.bodies) == 1
