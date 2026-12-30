"""Codex behind the relay: the Responses format, the launch, and the real CLI.

Everything here is fictional and nothing leaves the loopback interface. The last
test runs the installed Codex CLI with a made-up sign-in: it is what notices that
a CLI update changed the protocol.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from claude_code_core.codex_runner import CodexRunner
from claude_code_core.connections import Connection
from claude_code_core.privacy import anonymization_availability, codex_cli, session
from claude_code_core.privacy.alias_note import ALIAS_NOTE
from claude_code_core.privacy.anthropic_messages import RequestRefusedError
from claude_code_core.privacy.codex_cli import KEY_HEADER, KEY_VARIABLE
from claude_code_core.privacy.codex_responses import Events, Responses, forwarded_headers
from claude_code_core.privacy.relay import AnonymizingRelay
from tests.anonymize_rigs import ListDetector, make_conversation
from tests.test_anonymize_relay import post
from tests.test_anonymize_session import detector as installed_detector  # noqa: F401

EVENTS = "text/event-stream"
NAMES = {"Nightjar": "project", "HKDFS02": "host", "桐生 沙耶": "person"}
SIGN_IN = {"Authorization": "Bearer fictional", "ChatGPT-Account-ID": "acct-1"}
EXEC = {
    "type": "custom",
    "name": "exec",
    "description": "Run a program about Nightjar",
    "format": {"type": "grammar", "syntax": "lark", "definition": "start: /.+/"},
}
SPAWN = {"type": "function", "name": "spawn_agent", "description": "", "parameters": {}}


def message(text: str, role: str = "user") -> dict[str, Any]:
    kind = "output_text" if role == "assistant" else "input_text"
    return {"type": "message", "role": role, "content": [{"type": kind, "text": text}]}


def body_of(*items: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"model": "gpt-6-astra", "stream": True, "store": False, "input": [*items], **extra}


def frame(event: dict[str, Any]) -> bytes:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode()


def events_in(stream: bytes) -> list[dict[str, Any]]:
    lines = stream.decode().splitlines()
    return [json.loads(line[6:]) for line in lines if line.startswith("data: ")]


async def sent(conversation, body: dict[str, Any]) -> dict[str, Any]:
    rewriter = Responses(conversation)
    await conversation.inspect(rewriter.texts(body))
    return rewriter.rewrite(body)


def received(conversation, item: dict[str, Any]) -> dict[str, Any]:
    """The item as the CLI gets it, and keeps it in its history."""
    raw = Events(conversation).frame(frame({"type": "response.output_item.done", "item": item}))
    return events_in(raw)[0]["item"]


# -------------------------------------------------------------------- requests


async def test_every_text_of_a_current_request_is_replaced():
    conversation = make_conversation(ListDetector(NAMES))
    namespace = {
        "type": "namespace",
        "name": "functions",
        "description": "for Nightjar",
        "tools": [EXEC, SPAWN],
    }
    agents = {**namespace, "name": "collaboration", "tools": [SPAWN]}
    program = 'await tools.exec_command({cmd: "ssh HKDFS02"})'
    body = body_of(
        {"type": "additional_tools", "role": "developer", "tools": [namespace, agents]},
        message("Nightjar notes", "developer"),
        message("Ask 桐生 沙耶"),
        {"type": "custom_tool_call", "call_id": "call_a", "name": "exec", "input": program},
        {
            "type": "custom_tool_call_output",
            "call_id": "call_a",
            "output": [{"type": "input_text", "text": "HKDFS02 up"}],
        },
        {
            "type": "function_call",
            "call_id": "call_b",
            "name": "mcp__Nightjar__read",
            "arguments": '{"Nightjar": ["HKDFS02"]}',
        },
        {"type": "function_call_output", "call_id": "call_b", "output": "HKDFS02 down"},
        instructions="You help Nightjar",
        reasoning={"effort": "low", "context": "all_turns"},
        text={"verbosity": "low"},
        tool_choice="auto",
        parallel_tool_calls=False,
        include=["reasoning.encrypted_content"],
        prompt_cache_key="01a2c636-15e6-7192-bd9a-b9905298dbd3",
        client_metadata={"x-codex-turn-metadata": "/home/Nightjar"},
    )
    result = await sent(conversation, body)
    text = json.dumps(result, ensure_ascii=False)
    assert not [name for name in (*NAMES, "桐生", "client_metadata") if name in text]
    assert result["reasoning"] == body["reasoning"]
    assert result["prompt_cache_key"] == body["prompt_cache_key"]
    # Only tools of this computer are offered.
    (offered,) = result["input"][0]["tools"]
    assert [tool["name"] for tool in offered["tools"]] == ["exec"]
    assert offered["tools"][0]["format"] == EXEC["format"]


@pytest.mark.parametrize(
    "change",
    [
        {"previous_response_id": "resp_1"},
        {"stream": False},
        {"store": True},
        {"model": "Nightjar"},
        {"reasoning": {"effort": "Nightjar plan"}},
        {"prompt_cache_key": "Nightjar"},
        {"text": {"format": {"type": "json_schema"}}},
        {"tools": [{"type": "web_search"}]},
        {"tools": [{"type": "namespace", "name": "functions", "tools": [{"type": "mcp"}]}]},
        {"input": []},
        {"input": [{"type": "web_search_call", "id": "ws_1"}]},
        {"input": [{"type": "compaction", "encrypted_content": "x"}]},
        {"input": [{**message("hi"), "extra": "Nightjar"}]},
        {"input": [{**message("hi"), "id": "Nightjar notes"}]},
        {"input": [{"type": "message", "role": "user", "content": [{"type": "new"}]}]},
    ],
)
async def test_what_is_not_known_stops_before_sending(change):
    conversation = make_conversation(ListDetector({}))
    async with AnonymizingRelay(conversation, "http://127.0.0.1:1", codex=True) as relay:
        body = {**body_of(message("hello")), **change}
        headers = {**SIGN_IN, KEY_HEADER: relay.key}
        status, answer, _ = await post(relay.base_url + "/responses", body, headers=headers)
        assert status == 400 and "Nightjar" not in answer
        assert relay.stats.requests == 0


async def test_images_are_withheld_with_a_note():
    conversation = make_conversation(ListDetector({}))
    output = [{"type": "input_image", "image_url": "data:image/png;base64,AAAA"}]
    call = {"type": "custom_tool_call", "call_id": "call_a", "name": "exec", "input": "x"}
    result = {"type": "custom_tool_call_output", "call_id": "call_a", "output": output}
    body = await sent(conversation, body_of(call, result))
    (part,) = body["input"][1]["output"]
    assert part["type"] == "input_text" and "image withheld" in part["text"]


async def test_a_complete_address_wins_over_a_name_that_overlaps_it():
    conversation = make_conversation(ListDetector({"Contact sakura": "person"}))
    body = await sent(conversation, body_of(message("Contact sakura@tidepool.example now")))
    text = body["input"][0]["content"][0]["text"]
    assert "@example.invalid" in text and "tidepool" not in text


@pytest.mark.parametrize(
    ("reported", "text"),
    [
        ("Contact sakura", "Contact sakura@tidepool.example now"),
        ("tidepool.example Nightjar", "sakura@tidepool.example Nightjar now"),
        ("vault sakura@tidepool.example Nightjar", "vault sakura@tidepool.example Nightjar now"),
    ],
)
async def test_an_entry_that_reaches_over_an_address_leaves_nothing_behind(reported, text):
    conversation = make_conversation(ListDetector({reported: "term"}))
    result = await sent(conversation, body_of(message(text)))
    masked = result["input"][0]["content"][0]["text"]
    words = ("Contact", "vault", "sakura", "tidepool", "Nightjar")
    assert not [word for word in words if word in masked]
    assert masked.endswith(" now") and conversation.names.restore(masked) == text
    assert conversation.leftovers(text) == 0
    # Sent once, it is not read again, and a name learned later is counted.
    assert await conversation.inspect([text]) == 0


async def test_the_note_about_aliases_arrives_unchanged():
    conversation = make_conversation(ListDetector({**NAMES, "person-N": "person"}))
    body = await sent(conversation, body_of(message(f"Nightjar\n\n{ALIAS_NOTE}", "developer")))
    text = body["input"][0]["content"][0]["text"]
    assert text.endswith(ALIAS_NOTE) and "Nightjar" not in text


# ------------------------------------------------------------------- responses


async def test_what_the_model_wrote_goes_back_byte_for_byte():
    conversation = make_conversation(ListDetector(NAMES))
    aliased = (await sent(conversation, body_of(message("Nightjar HKDFS02"))))["input"][0]
    project, host = aliased["content"][0]["text"].split()
    items = [
        {
            "type": "reasoning",
            "id": "rs_1",
            "summary": [{"type": "summary_text", "text": f"About {project}"}],
            "encrypted_content": "gAAAsealed",
        },
        {
            "type": "custom_tool_call",
            "id": "ctc_1",
            "call_id": "call_a",
            "name": "exec",
            "input": f'text("{host}")',
        },
        {
            "type": "function_call",
            "id": "fc_1",
            "call_id": "call_b",
            "name": "exec_command",
            "arguments": f'{{ "cmd" : "ping {host}" }}',
        },
        {**message(f"{project} is up", "assistant"), "id": "msg_1", "phase": "final_answer"},
    ]
    history = [received(conversation, item) for item in items]
    assert history[0]["summary"][0]["text"] == "About Nightjar"
    assert history[1]["input"] == 'text("HKDFS02")'
    assert json.loads(history[2]["arguments"]) == {"cmd": "ping HKDFS02"}
    assert history[3]["content"][0]["text"] == "Nightjar is up"
    assert (await sent(conversation, body_of(message("Next"), *history)))["input"][1:] == items


async def test_reasoning_from_before_anonymization_is_left_out():
    conversation = make_conversation(ListDetector({}))
    reasoning = {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "old"}
    rewriter = Responses(conversation)
    result = rewriter.rewrite(body_of(reasoning, message("hello")))
    assert [item["type"] for item in result["input"]] == ["message"]
    assert rewriter.dropped_thinking == 1


async def test_a_name_stays_inside_the_string_of_a_program():
    conversation = make_conversation(ListDetector({}), rules={"terms": ['Night"jar']})
    body = await sent(conversation, body_of(message('Night"jar')))
    alias = body["input"][0]["content"][0]["text"]
    call = {"type": "custom_tool_call", "call_id": "call_a", "name": "exec"}
    restored = received(conversation, {**call, "input": f'text("{alias}")'})
    assert restored["input"] == r'text("Night\"jar")'


@pytest.mark.parametrize("finished", [True, False])
async def test_an_alias_split_over_deltas_is_restored(finished):
    conversation = make_conversation(ListDetector(NAMES))
    body = await sent(conversation, body_of(message("Nightjar")))
    alias = body["input"][0]["content"][0]["text"]
    ending = " runs" if finished else ""
    stream = Events(conversation)
    where = {"item_id": "msg_1", "output_index": 0, "content_index": 0}
    raw = b"".join(
        stream.frame(frame({"type": "response.output_text.delta", "delta": piece, **where}))
        for piece in [*alias, *ending]
    )
    raw += stream.frame(
        frame({"type": "response.output_text.done", "text": alias + ending, **where})
    )
    *deltas, done = events_in(raw)
    assert "".join(d["delta"] for d in deltas) == done["text"] == "Nightjar" + ending


# ---------------------------------------------------------------------- headers


async def test_only_the_sign_in_and_protocol_headers_pass():
    seen: list[web.Request] = []

    async def answer(request: web.Request) -> web.StreamResponse:
        seen.append(request)
        if request.method == "GET":
            return web.json_response({"models": []})
        # Like the real endpoint: a stream that is not labelled as one.
        stream = web.StreamResponse(headers={"x-codex-turn-state": "sticky"})
        await stream.prepare(request)
        await stream.write(frame({"type": "response.completed"}))
        return stream

    async def unlabelled(request: web.Request, response: web.StreamResponse) -> None:
        if request.method == "POST":
            del response.headers["Content-Type"]

    app = web.Application()
    app.on_response_prepare.append(unlabelled)
    app.router.add_route("*", "/{path:.*}", answer)
    server = web.AppRunner(app)
    await server.setup()
    await web.TCPSite(server, "127.0.0.1", 0).start()
    upstream = f"http://127.0.0.1:{server.addresses[0][1]}"
    headers = {
        **SIGN_IN,
        "originator": "codex_exec",
        "User-Agent": "codex_exec/0.180.0 (Linux)",
        "x-openai-internal-codex-responses-lite": "true",
        "x-codex-turn-metadata": "/home/Nightjar",
        "session-id": "Nightjar",
    }
    try:
        conversation = make_conversation(ListDetector({}))
        async with AnonymizingRelay(conversation, upstream, codex=True) as relay:
            url = relay.base_url
            assert relay.key not in url
            for key in ("", "wrong"):
                status, _, _ = await post(
                    url + "/responses",
                    body_of(message("hi")),
                    headers={**headers, KEY_HEADER: key},
                )
                assert status == 404 and not seen
            headers[KEY_HEADER] = relay.key
            for state in ("Nightjar", "sticky"):
                sent_with = {**headers, "x-codex-turn-state": state}
                status, text, got_headers = await post(
                    url + "/responses", body_of(message("hi")), headers=sent_with
                )
                assert status == 200 and "response.completed" in text
                assert got_headers["Content-Type"] == EVENTS
            async with aiohttp.ClientSession(headers=headers) as client:
                async with client.get(f"{url}/models?client_version=0.180.0&x=Nightjar") as got:
                    assert got.status == 200
                async with client.get(f"{url}/models?client_version=Nightjar") as got:
                    assert got.status == 404
                async with client.get(f"{url}/other") as got:
                    assert got.status == 404
    finally:
        await server.cleanup()
    # A turn token passes only if the endpoint itself handed it out.
    assert [request.headers.get("x-codex-turn-state") for request in seen[:2]] == [None, "sticky"]
    assert [request.path_qs for request in seen] == [
        "/responses",
        "/responses",
        "/models?client_version=0.180.0",
    ]
    for request in seen:
        assert request.headers["Authorization"] == "Bearer fictional"
        assert request.headers["ChatGPT-Account-ID"] == "acct-1"
        assert request.headers["x-openai-internal-codex-responses-lite"] == "true"
        assert "Nightjar" not in str(request.headers)
        assert KEY_HEADER not in request.headers


@pytest.mark.parametrize("missing", list(SIGN_IN))
def test_another_sign_in_is_refused(missing):
    with pytest.raises(RequestRefusedError, match="ChatGPT"):
        forwarded_headers({k: v for k, v in SIGN_IN.items() if k != missing})


# ----------------------------------------------------------------------- launch


def sign_in(home: Path, **changes: Any) -> None:
    def part(value: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    claims = {
        "exp": int(time.time()) + 86400,
        "email": "someone@example.invalid",
        "https://api.openai.com/auth": {
            "chatgpt_account_id": "acct-1",
            "chatgpt_plan_type": "plus",
            "chatgpt_user_id": "user-1",
        },
    }
    token = f"{part({'alg': 'none'})}.{part(claims)}.{part({'none': 1})}"
    tokens = {
        "id_token": token,
        "access_token": token,
        "refresh_token": "fictional",
        "account_id": "acct-1",
    }
    saved = {
        "auth_mode": "chatgpt",
        "OPENAI_API_KEY": None,
        "tokens": tokens,
        "last_refresh": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    home.mkdir(parents=True, exist_ok=True)
    (home / "auth.json").write_text(json.dumps({**saved, **changes}))


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "home" / ".codex"
    monkeypatch.setenv("CODEX_HOME", str(folder))
    monkeypatch.setattr(codex_cli, "SYSTEM_SETTINGS", ())
    sign_in(folder)
    return folder


async def test_it_needs_a_chatgpt_sign_in(home):
    assert (await anonymization_availability("codex")).available
    for changes in ({"auth_mode": "apikey"}, {"tokens": None}):
        sign_in(home, **changes)
        assert (await anonymization_availability("codex")).code == "codex_login_missing"
    (home / "auth.json").unlink()
    answer = await anonymization_availability("codex")
    assert answer.code == "codex_login_missing" and answer.fix == "Run: codex login"


async def test_settings_of_the_project_or_the_computer_stop_it(home, tmp_path, monkeypatch):
    # The person's own settings sit in a parent of every project and are ignored.
    (home / "config.toml").write_text("")
    project = home.parent / "work"
    (project / ".codex").mkdir(parents=True)
    assert (await anonymization_availability("codex", cwd=str(project))).available
    (project / ".codex" / "config.toml").write_text("")
    inner = project / "src"
    inner.mkdir()
    assert (await anonymization_availability("codex", cwd=str(inner))).code == "settings_conflict"
    monkeypatch.setattr(codex_cli, "SYSTEM_SETTINGS", (project / ".codex" / "config.toml",))
    assert (await anonymization_availability("codex")).code == "settings_conflict"


def test_the_launch_closes_the_ways_around_the_relay():
    runner = CodexRunner(working_dir="/work", append_system_prompt='Say "hi"')
    argv = codex_cli.codex_argv(runner._build_args("x", "0a-1b"), "http://127.0.0.1:1/t", "NOTE")
    settings = [value for flag, value in zip(argv, argv[1:], strict=False) if flag == "-c"]
    assert "memories.generate_memories=false" in settings
    assert [s for s in settings if s.startswith("developer_instructions=")] == [
        'developer_instructions="Say \\"hi\\"\\n\\nNOTE"'
    ]
    assert argv.index("resume") > argv.index("--ignore-user-config")
    env = codex_cli.codex_env(
        {"CODEX_HOME": "/h", "OPENAI_API_KEY": "x", "CODEX_API_KEY": "x", "NO_PROXY": "a"},
        "secret",
    )
    assert env == {
        "CODEX_HOME": "/h",
        "NO_PROXY": "a,127.0.0.1",
        "no_proxy": "127.0.0.1",
        KEY_VARIABLE: "secret",
    }


@pytest.mark.parametrize("change", ["signed out", "connection"])
async def test_a_turn_that_cannot_be_anonymized_starts_nothing(change, home, monkeypatch, tmp_path):
    monkeypatch.setenv("CCDB_CODEX_TRANSPORT", "app-server")
    runner = CodexRunner(command="/nonexistent", working_dir=str(tmp_path))
    runner.anonymize = True
    if change == "connection":
        runner.connection = Connection(backend="codex", id="x", kind="api", label="x")
    else:
        (home / "auth.json").unlink()
    for candidate in (runner, runner.clone()):
        (event,) = [e async for e in candidate.run("test")]
        assert event.is_complete and "Anonymization is on" in (event.error or "")


def scripted(body: dict[str, Any]) -> dict[str, Any]:
    """Reads a file with a program, then answers, using only what it was sent."""
    prompt = next(
        part["text"]
        for item in reversed(body["input"])
        if item.get("role") == "user"
        for part in item["content"]
    )
    last = body["input"][-1]
    if last["type"].endswith("_output"):
        host = re.findall(r"host-\d+", json.dumps(last["output"]))[0]
        content = [{"type": "output_text", "text": f"It runs on {host}.", "annotations": []}]
        return {"type": "message", "id": "msg_1", "role": "assistant", "content": content}
    name = re.findall(r"project-\d+", prompt)[0]
    program = (
        f'const r = await tools.exec_command({{cmd: "grep {name} notes.txt"}}); text(r.output);'
    )
    return {
        "type": "custom_tool_call",
        "id": "ctc_1",
        "call_id": f"call_{len(body['input'])}",
        "name": "exec",
        "input": program,
    }


@pytest.mark.skipif(shutil.which("codex") is None, reason="the Codex CLI is not installed")
async def test_the_installed_cli_holds_a_conversation(home, tmp_path, monkeypatch, request):
    request.getfixturevalue("installed_detector").names = dict(NAMES)
    bodies: list[dict[str, Any]] = []

    async def answer(http: web.Request) -> web.Response:
        if http.method == "GET":
            return web.Response(status=404)
        bodies.append(await http.json())
        item = scripted(bodies[-1])
        done = {"id": f"resp_{len(bodies)}", "status": "completed", "output": [item]}
        stream = (
            {"type": "response.created", "response": {"id": done["id"]}},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": done},
        )
        return web.Response(body=b"".join(map(frame, stream)), content_type=EVENTS)

    app = web.Application(client_max_size=2**28)
    app.router.add_route("*", "/{path:.*}", answer)
    server = web.AppRunner(app)
    await server.setup()
    await web.TCPSite(server, "127.0.0.1", 0).start()
    monkeypatch.setattr(session, "CODEX_UPSTREAM", f"http://127.0.0.1:{server.addresses[0][1]}")
    monkeypatch.setenv("HOME", str(home.parent))
    work = tmp_path / "work"
    work.mkdir()
    (work / "notes.txt").write_text("Nightjar runs on HKDFS02\n")
    runner = CodexRunner(
        model="gpt-6-astra",
        working_dir=str(work),
        dangerously_skip_permissions=True,
        thread_id=101,
        timeout_seconds=60,
    )
    runner.anonymize = True
    try:
        first = [e async for e in runner.run("Where does Nightjar run?")]
        session_id = next(e.session_id for e in first if e.session_id)
        second = [e async for e in runner.clone().run("And Nightjar now?", session_id)]
    finally:
        await server.cleanup()
    for events in (first, second):
        assert events[-1].is_complete and not events[-1].error, events[-1].error
        assert any("It runs on HKDFS02." in (e.text or "") for e in events)
    everything = json.dumps(bodies, ensure_ascii=False)
    assert not [name for name in (*NAMES, "桐生") if name in everything]
    offered = {t["name"] for b in bodies for ns in b["input"][0]["tools"] for t in ns["tools"]}
    assert offered <= {"exec", "wait", "sleep"}
    # The second turn repeats the first one, so the provider's cache still holds.
    assert bodies[2]["input"][: len(bodies[1]["input"])] == bodies[1]["input"]
