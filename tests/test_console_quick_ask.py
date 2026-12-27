"""Ephemeral Console questions."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord.console import quick_ask
from claude_discord.turn_ai import TurnAI
from tests.console_sessions import AUTH, WRITE
from tests.console_sessions import env as env

URL = "/console/api/quick-ask"
PREVIEW = "/console/api/preview/quick-ask"


class Settings(dict):
    async def get(self, key):
        return super().get(key)

    async def set(self, key, value):
        self[key] = value


@pytest.fixture(autouse=True)
def store(env):
    env.console.api.components = SimpleNamespace(backend_settings=SimpleNamespace(repo=Settings()))


@pytest.fixture
async def on(env):
    assert (await env.client.post(PREVIEW, headers=WRITE, json={"enabled": True})).status == 200
    return env


async def test_off_by_default(env, monkeypatch):
    fake = AsyncMock(return_value="Paris")
    monkeypatch.setattr("claude_discord.console.quick_ask.ask_model", fake)
    assert not (await (await env.client.get(PREVIEW, headers=AUTH)).json())["enabled"]
    assert (await env.client.post(URL, headers=WRITE, json={"question": "Hi"})).status == 404
    assert (await env.client.get(URL + "/ai", headers=AUTH)).status == 404
    assert (await env.client.post(PREVIEW, headers=AUTH, json={"enabled": True})).status == 403
    await env.client.post(PREVIEW, headers=WRITE, json={"enabled": True})
    assert (await env.client.post(URL, headers=WRITE, json={"question": "Hi"})).status == 200
    await env.client.post(PREVIEW, headers=WRITE, json={"enabled": False})
    assert (await env.client.post(URL, headers=WRITE, json={"question": "Hi"})).status == 404
    assert fake.await_count == 1


@pytest.mark.parametrize(
    "body",
    [
        {"question": "Hi", "ai": {"backend": "--tools"}},
        {"question": "Hi", "ai": {"backend": "local"}},
        {"question": "Hi", "ai": {"backend": "agui"}},
        {"question": "Hi", "ai": {"backend": "claude", "model": "--dangerously-skip-permissions"}},
        {"question": "Hi", "ai": {"backend": "claude", "model": "a b"}},
        {"question": "Hi", "ai": {"backend": "antigravity", "effort": "--mode"}},
        {"question": "Hi", "ai": {"backend": "claude", "extra": "x"}},
        {"question": "Hi", "ai": "claude"},
        {"question": "Hi", "model": "haiku", "ai": []},
        {"question": "  "},
        {"question": "x" * 2001},
        {"question": "Hi", "history": [{"answer": "a"}]},
        {"question": "Hi", "history": [{"question": "q", "answer": "a"}] * 5},
    ],
)
async def test_invalid(env, on, body):
    assert (await env.client.post(URL, headers=WRITE, json=body)).status == 400


async def test_claude_failure(env, on, monkeypatch):
    monkeypatch.setattr("claude_discord.console.quick_ask.ask_model", AsyncMock(return_value=None))
    response = await env.client.post(URL, headers=WRITE, json={"question": "Hi"})
    assert response.status == 502
    assert (await response.json())["error"]


async def test_ask(env, on, monkeypatch):
    fake = AsyncMock(return_value=" Paris ")
    monkeypatch.setattr("claude_discord.console.quick_ask.ask_model", fake)
    body = {"question": "Capital?", "history": [{"question": "Which country?", "answer": "France"}]}
    assert (await env.client.post(URL, headers=AUTH, json=body)).status == 403
    response = await env.client.post(URL, headers=WRITE, json=body)
    assert await response.json() == {"answer": "Paris"}
    assert "France" in fake.call_args.args[0]
    assert fake.call_args.kwargs["model"] == "haiku"
    assert fake.call_args.kwargs["web_search"]
    assert not env.runs


async def test_each_backend_runs_once(env, on, monkeypatch):
    claude, codex = AsyncMock(return_value="c"), AsyncMock(return_value="x")
    runs = []

    async def run_once(argv, stdin, env_, **_):
        runs.append((argv, stdin))
        if argv[0] == "agy":
            lines = [
                {
                    "step_update": {
                        "step_type": "agent_response",
                        "step_index": 1,
                        "text_delta": "He",
                    }
                },
                {
                    "step_update": {
                        "step_type": "agent_response",
                        "step_index": 1,
                        "text_delta": "y",
                    }
                },
                {"result": {"status": "SUCCESS", "response": ""}},
            ]
            return "\n".join(json.dumps(line) for line in lines)
        return "pi says"

    monkeypatch.setattr(quick_ask, "ask_model", claude)
    monkeypatch.setattr(quick_ask, "ask_codex", codex)
    monkeypatch.setattr(quick_ask, "run_once", run_once)
    for key in ("CCDB_AGY_COMMAND", "CCDB_PI_COMMAND", "CCDB_CODEX_COMMAND"):
        monkeypatch.delenv(key, raising=False)

    async def ask(ai):
        response = await env.client.post(URL, headers=WRITE, json={"question": "Q", "ai": ai})
        return (await response.json())["answer"]

    assert await ask({"backend": "claude", "model": "sonnet", "effort": "low"}) == "c"
    assert {
        "model": "sonnet",
        "effort": "low",
        "web_search": True,
    }.items() <= claude.call_args.kwargs.items()
    assert await ask({"backend": "codex", "model": "gpt-5.5", "effort": "high"}) == "x"
    assert codex.call_args.kwargs["model"] == "gpt-5.5"
    assert codex.call_args.kwargs["effort"] == "high"
    assert await ask({"backend": "antigravity", "model": "gemini-helium-low"}) == "Hey"
    argv, stdin = runs[-1]
    assert argv[:3] == ["agy", "--print", ""]
    assert argv[argv.index("--model") + 1] == "gemini-helium-low"
    settings = json.loads(argv[argv.index("--settings") + 1])
    assert settings["permissions"]["allow"] == []
    assert "command(*)" in settings["permissions"]["deny"]
    assert json.loads(stdin)["message"]["content"].endswith('"question": "Q"}')
    assert (
        await ask({"backend": "pi", "model": "anthropic/claude-opus-5", "effort": "off"})
        == "pi says"
    )
    argv, stdin = runs[-1]
    assert argv[:3] == ["pi", "-p", "--no-tools"]
    assert argv[-4:] == ["--model", "anthropic/claude-opus-5", "--thinking", "off"]
    assert '"question": "Q"' in stdin
    assert not env.runs


def test_agy_answer():
    ok = json.dumps({"result": {"status": "SUCCESS", "response": " Final "}})
    assert quick_ask.agy_answer(ok) == "Final"
    assert quick_ask.agy_answer(json.dumps({"result": {"status": "ERROR"}})) is None
    assert quick_ask.agy_answer("not json\n") is None


async def test_catalog(env, on, monkeypatch):
    monkeypatch.setattr(
        quick_ask, "model_choices", AsyncMock(return_value=[{"value": "m", "label": "M"}])
    )
    data = await (await env.client.get(URL + "/ai", headers=AUTH)).json()
    assert data["backends"] == ["claude", "codex", "pi", "antigravity"]
    assert (data["backend"], data["model"], data["models"]) == (
        "claude",
        "haiku",
        [{"value": "m", "label": "M"}],
    )
    data = await (await env.client.get(URL + "/ai?backend=antigravity", headers=AUTH)).json()
    assert data["model"] is None and "high" in data["efforts"]
    assert (await env.client.get(URL + "/ai?backend=local", headers=AUTH)).status == 400


async def test_profile_env_skips_exhausted_logins(monkeypatch):
    from claude_code_core.account_pool import PoolConfig, ProfileSpec

    pool = PoolConfig(
        backend="codex",
        profiles=(ProfileSpec(name="default"), ProfileSpec(name="work", home="/w")),
    )
    statuses = [
        SimpleNamespace(backend="codex", profile="default", unavailable_until=99),
        SimpleNamespace(backend="codex", profile="work", unavailable_until=None),
    ]
    router = SimpleNamespace(pool_for=lambda b: pool, statuses=AsyncMock(return_value=statuses))
    assert await quick_ask.QuickAsk(lambda: router)._profile_env("codex") == {"CODEX_HOME": "/w"}
    assert await quick_ask.QuickAsk()._profile_env("codex") == {}


def test_parse_ai_default():
    assert quick_ask.parse_ai(None) == TurnAI(backend="claude", model="haiku")


async def test_handoff_starts_with_the_chosen_ai(env, monkeypatch):
    from tests.console_sessions import settle

    settings = SimpleNamespace(pin_thread=AsyncMock())
    monkeypatch.setattr(env.console, "_backend_settings", lambda: settings)
    bad = {"title": "Q", "start": True, "ai": {"backend": "claude", "model": "-p x"}}
    assert (await env.client.post("/console/api/items", headers=WRITE, json=bad)).status == 400
    ai = {"backend": "antigravity", "model": "gemini-helium-low"}
    body = {"title": "Q", "note": "quoted", "start": True, "ai": ai}
    response = await env.client.post("/console/api/items", headers=WRITE, json=body)
    assert response.status == 201
    await settle(env.host)
    key = int((await response.json())["item"]["thread_id"])
    settings.pin_thread.assert_awaited_once_with(
        key, "antigravity", "gemini-helium-low", None, None
    )
    assert len(env.runs) == 1


async def test_claude_uses_the_pool_login_and_the_configured_command(monkeypatch):
    from claude_code_core.account_pool import PoolConfig, ProfileSpec

    pool = PoolConfig(backend="claude", profiles=(ProfileSpec(name="work", home="/w"),))
    statuses = [SimpleNamespace(backend="claude", profile="work", unavailable_until=None)]
    router = SimpleNamespace(pool_for=lambda b: pool, statuses=AsyncMock(return_value=statuses))
    fake = AsyncMock(return_value="ok")
    monkeypatch.setattr(quick_ask, "ask_model", fake)
    monkeypatch.setenv("CCDB_CLAUDE_COMMAND", "/opt/claude")
    await quick_ask.QuickAsk(lambda: router)._answer(TurnAI(backend="claude"), "Q")
    assert fake.call_args.kwargs["env"] == {"CLAUDE_CONFIG_DIR": "/w"}
    assert fake.call_args.kwargs["command"] == "/opt/claude"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
async def test_a_timeout_ends_what_the_cli_started(monkeypatch, tmp_path):
    """A child that keeps the output open must not hold one of the two slots for good."""
    monkeypatch.setattr(quick_ask, "TIMEOUT", 0.3)
    pid = tmp_path / "pid"
    script = f"sleep 30 & echo $! > {pid}; wait"
    answer = await asyncio.wait_for(quick_ask.run_once(["sh", "-c", script], "", {}), 5)
    assert answer is None
    await asyncio.sleep(0.2)
    state = Path(f"/proc/{pid.read_text().strip()}/stat")
    assert not state.exists() or state.read_text().split()[2] == "Z"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
async def test_a_failed_search_call_leaves_a_reason_in_the_log(tmp_path, caplog):
    cli = tmp_path / "claude"
    cli.write_text("#!/bin/sh\necho 'usage limit reached'\nexit 1\n")
    cli.chmod(0o755)
    assert await quick_ask.ask_model("Q", command=str(cli), web_search=True) is None
    assert "usage limit" in caplog.text


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
async def test_a_failure_never_logs_the_answer(tmp_path, caplog):
    cli = tmp_path / "cli"
    cli.write_text("#!/bin/sh\necho 'a private answer'\nexit 1\n")
    cli.chmod(0o755)
    assert await quick_ask.ask_model("Q", command=str(cli), web_search=True) is None
    assert await quick_ask.run_once([str(cli)], "Q", {}) is None
    assert "exit 1" in caplog.text and "private answer" not in caplog.text


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
async def test_an_older_pi_without_no_mcp_still_answers(tmp_path):
    cli = tmp_path / "pi"
    cli.write_text(
        '#!/bin/sh\nfor a in "$@"; do\n'
        '  [ "$a" = --no-mcp ] && { echo "Error: Unknown option: --no-mcp" >&2; exit 1; }\n'
        'done\necho "$@"\n'
    )
    cli.chmod(0o755)
    answer = await quick_ask.run_once(quick_ask.pi_argv(str(cli), TurnAI(backend="pi")), "Q", {})
    assert answer is not None and "--no-tools" in answer and "--no-mcp" not in answer
