"""Whole conversations behind the relay: nothing real leaves, everything real stays.

Every test runs a real process against a model endpoint on the loopback
interface. The conversation test also runs the installed Claude CLI, without an
account: it is what notices that a CLI update changed the protocol.
"""

from __future__ import annotations

import asyncio
import json
import os
import plistlib
import re
import shutil
import stat
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from claude_code_core.backend import create_backend
from claude_code_core.privacy import (
    AnonymizationRefusedError,
    anonymization_availability,
    anonymized_launch,
    cli_settings,
    session,
)
from claude_code_core.privacy.session_config import SessionConfig
from tests.anonymize_rigs import ListDetector, ScriptedModel

NAMES = {
    "鳴瀬水産": "org",
    "Nightjar": "project",
    "HKDFS02": "host",
    "桐生 沙耶": "person",
    "Thornbury": "org",
}
PROMPT = "鳴瀬水産の引き継ぎです。{path} を読んで、担当を更新してください。"
NOTES = (
    "顧客: 鳴瀬水産\n担当: 桐生 沙耶\n"
    'サーバー: \\\\HKDFS02\\share\ncodename: "Nightjar"\nmail: s.kiryu@narusesuisan.example\n'
)
SECRETS = [*NAMES, "桐生", "s.kiryu", "narusesuisan"]


def write_fake_cli(folder: Path) -> str:
    source = Path(__file__).with_name("anonymize_fake_cli.py").read_text()
    path = folder / "claude"
    path.write_text(f"#!{sys.executable}\n{source}")
    path.chmod(0o755)
    return str(path)


@pytest.fixture(autouse=True)
def detector(tmp_path, monkeypatch) -> ListDetector:
    """An installed detector as the availability check sees it, and a fake behind it."""
    state = tmp_path / "state"
    monkeypatch.setenv("CCDB_ANONYMIZE_STATE_DIR", str(state))
    monkeypatch.setenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", sys.executable)
    monkeypatch.setenv("CCDB_ANONYMIZE_RULES", str(tmp_path / "rules.json"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cli-config"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fictional")
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    for name in ("CCDB_EXECUTION_MODE", "CCDB_CLI_ENV_FILE", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    config = SessionConfig.from_env()
    for folder in (config.general_model, config.japanese_model):
        folder.mkdir(parents=True)
        (folder / "model.safetensors").write_bytes(b"")
    fake = ListDetector(dict(NAMES))
    monkeypatch.setattr(session, "detector_for", lambda _config: fake)
    return fake


def runner_for(cli: str, folder: Path, **changes: Any):
    settings: dict[str, Any] = {
        "command": cli,
        "model": "sonnet",
        "working_dir": str(folder),
        "timeout_seconds": 60,
        "dangerously_skip_permissions": True,
        "thread_id": 101,
        "anonymize": True,
        "anonymize_namespace": "Customer A",
    }
    return create_backend(**{**settings, **changes})


async def turn(runner, prompt: str, session_id: str | None = None):
    return [event async for event in runner.run(prompt, session_id=session_id)]


def text_blocks(content: Any) -> list[str]:
    if isinstance(content, str):
        return [content]
    return [b.get("text", "") for b in content if b.get("type") == "text"]


def tool_results(body: dict[str, Any]) -> list[str]:
    results = []
    for message in body["messages"]:
        if message["role"] == "user" and isinstance(message["content"], list):
            for block in message["content"]:
                if block["type"] == "tool_result":
                    results.append("\n".join(text_blocks(block["content"])))
    return results


def editing_model(body: dict[str, Any]) -> list[dict[str, Any]]:
    """Reads, runs a command, edits, then sums up, using only what it was sent."""
    if not body.get("tools") and "Working directory" not in json.dumps(body.get("system", "")):
        return [{"type": "text", "text": "ok"}]  # a side request, such as a title
    results = tool_results(body)
    prompts = "\n".join(t for m in body["messages"] for t in text_blocks(m["content"]))
    end = prompts.index("/notes.md") + len("/notes.md")
    path = prompts[prompts.rindex("です。", 0, end) + len("です。") : end]

    def call(name: str, **given: str) -> list[dict[str, Any]]:
        return [{"type": "tool_use", "id": f"toolu_{len(results)}", "name": name, "input": given}]

    if not results:
        return call("Read", file_path=path)
    person = re.search(r"担当: (.+)", results[0])[1]
    host = re.search(r"(host-\d+)", results[0])[1]
    if len(results) == 1:
        command = f'grep -c "{person}" "{path}"; echo "seen \\"{host}\\""'
        return call("Bash", command=command, description=f"Count {person}")
    if len(results) == 2:
        return call(
            "Edit", file_path=path, old_string=f"担当: {person}", new_string=f"前任: {person}"
        )
    return [{"type": "text", "text": f"{person} を前任にしました。{host} は確認済みです。"}]


REAL_CLI = shutil.which("claude")


@pytest.mark.parametrize(
    "kind",
    [
        "stand-in",
        pytest.param(
            "installed", marks=pytest.mark.skipif(REAL_CLI is None, reason="no Claude CLI")
        ),
    ],
)
async def test_read_command_edit_and_resume(kind, tmp_path, monkeypatch, detector):
    cli = REAL_CLI if kind == "installed" else write_fake_cli(tmp_path)
    folder = tmp_path / "Nightjar"
    folder.mkdir()
    notes = folder / "notes.md"
    notes.write_text(NOTES)
    # A person's own settings must not lead around the relay.
    config = tmp_path / "cli-config"
    config.mkdir()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    async with ScriptedModel(editing_model) as model:
        settings = {"env": {"ANTHROPIC_BASE_URL": model.url, "HTTP_PROXY": "http://127.0.0.1:9"}}
        (config / "settings.json").write_text(json.dumps(settings))
        events = await turn(runner_for(cli, folder), PROMPT.format(path=notes))
        last = events[-1]
        assert last.error is None
        assert last.text == "桐生 沙耶 を前任にしました。HKDFS02 は確認済みです。"
        assert notes.read_text() == NOTES.replace("担当: ", "前任: ")
        shown = "\n".join(json.dumps(e.raw, ensure_ascii=False) for e in events)
        assert "org-0" not in shown and "person-0" not in shown and "host-0" not in shown
        main = [json.loads(b) for b in model.bodies if tool_results(json.loads(b))]
        assert tool_results(main[-1])[1].splitlines()[0] == "1"

        count = len(model.bodies)
        detector.names["narusesuisan.example"] = "domain"
        again = await turn(runner_for(cli, folder), "Thornbury にも共有しますか", last.session_id)
        assert again[-1].error is None
        resumed = next(b for b in model.bodies[count:] if "共有しますか" in b)
    for secret in SECRETS:
        assert secret not in model.sent, secret
    # What was sent before is sent again byte for byte, or the prompt cache is lost.
    before = [m for m in main[-1]["messages"] if m["role"] != "system"]
    after = [m for m in json.loads(resumed)["messages"] if m["role"] != "system"]
    assert [_plain(m) for m in after[: len(before)]] == [_plain(m) for m in before]
    assert not any(k.lower() == "x-ccdb" for h in model.headers for k in h)


def _plain(message: dict[str, Any]) -> dict[str, Any]:
    """Without the cache marker, which moves, and the shape it forces on text."""
    content = message["content"]
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    return {
        "role": message["role"],
        "content": [{k: v for k, v in b.items() if k != "cache_control"} for b in content],
    }


# ------------------------------------------------------------------- failures


async def test_a_failing_detector_stops_the_turn_and_nothing_is_sent(
    tmp_path, monkeypatch, detector
):
    detector.broken = True
    async with ScriptedModel(editing_model) as model:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", model.url)
        events = await turn(runner_for(write_fake_cli(tmp_path), tmp_path), "Nightjar")
    assert model.bodies == []
    assert "the detector stopped" in events[-1].error


@pytest.mark.parametrize("missing", ["interpreter", "models", "rules"])
async def test_without_a_usable_detector_the_cli_is_not_started(tmp_path, monkeypatch, missing):
    config = SessionConfig.from_env()
    if missing == "interpreter":
        monkeypatch.setenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", str(tmp_path / "none"))
    elif missing == "models":
        (config.japanese_model / "model.safetensors").unlink()
    else:
        (tmp_path / "rules.json").write_text("{")
    marker = tmp_path / "started"
    cli = tmp_path / "claude"
    cli.write_text(f"#!/bin/sh\ntouch {marker}\n")
    cli.chmod(0o755)
    events = await turn(runner_for(str(cli), tmp_path), "Nightjar")
    assert len(events) == 1 and "Anonymization is on" in events[0].error
    assert not marker.exists()


async def test_the_cli_is_stopped_when_the_relay_goes_away(tmp_path, monkeypatch):
    relays = []
    original = session.AnonymizingRelay.__aenter__

    async def remember(self):
        relays.append(self)
        return await original(self)

    monkeypatch.setattr(session.AnonymizingRelay, "__aenter__", remember)

    def answer(_body):
        asyncio.get_running_loop().create_task(relays[0].close())
        return [{"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": "sleep 1"}}]

    async with ScriptedModel(answer) as model:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", model.url)
        started = time.monotonic()
        runner = runner_for(write_fake_cli(tmp_path), tmp_path)
        events = await turn(runner, "hello")
    assert time.monotonic() - started < 20
    assert "relay stopped" in events[-1].error
    assert len(model.bodies) == 1


async def test_an_image_is_refused_before_the_cli_starts(tmp_path):
    from claude_code_core.types import ImageData

    runner = runner_for("/nonexistent", tmp_path)
    runner.images = [ImageData(data="QUJD", media_type="image/png")]
    events = await turn(runner, "look")
    assert "image cannot be anonymized" in events[-1].error


async def test_output_without_a_request_through_the_relay_is_reported(tmp_path):
    cli = tmp_path / "claude"
    result = {"type": "result", "subtype": "success", "result": "hi", "session_id": "ab"}
    line = json.dumps({**result, "usage": {"input_tokens": 1, "output_tokens": 9}})
    cli.write_text(f"#!/bin/sh\nread x\necho '{line}'\n")
    cli.chmod(0o755)
    events = await turn(runner_for(str(cli), tmp_path), "hello")
    assert "without passing the anonymizing relay" in events[-1].error


async def test_a_cli_that_goes_around_the_relay_is_stopped_at_its_first_output(tmp_path):
    cli = tmp_path / "claude"
    message = {"role": "assistant", "model": "m", "content": [{"type": "text", "text": "hi"}]}
    line = json.dumps({"type": "assistant", "session_id": "ab", "message": message})
    cli.write_text(f"#!/bin/sh\nread x\necho '{line}'\nexec sleep 30\n")
    cli.chmod(0o755)
    started = time.monotonic()
    events = await turn(runner_for(str(cli), tmp_path), "hello")
    assert time.monotonic() - started < 15
    assert "without passing the anonymizing relay" in events[-1].error


@pytest.mark.parametrize("backend", ["pi", "antigravity", "agui", "local"])
async def test_backends_that_cannot_be_anonymized_refuse_every_turn(backend, tmp_path, monkeypatch):
    monkeypatch.setenv("CCDB_AGUI_URL", "https://agui.example/run")
    assert not (await anonymization_availability(backend)).available
    runner = create_backend(
        backend=backend,
        anonymize=True,
        **({"endpoint_url": "https://agui.example/run"} if backend == "agui" else {}),
    )
    runner.command = "/nonexistent"
    for candidate in (runner, runner.clone()):
        events = await turn(candidate, "Nightjar")
        assert len(events) == 1
        assert "cannot be anonymized" in events[0].error


async def test_a_clone_stays_anonymized(tmp_path):
    clone = runner_for("claude", tmp_path).clone(thread_id=7)
    assert clone.anonymize is True and clone.anonymize_namespace == "Customer A"


def test_it_is_off_by_default():
    runner = create_backend(command="claude", model="sonnet")
    assert runner.anonymize is False


# ---------------------------------------------------------------- availability


@pytest.mark.parametrize(
    ("env", "mode", "code"),
    [
        ({}, None, "ok"),
        ({}, "container", "unsupported_execution_mode"),
        ({"CLAUDE_CODE_USE_BEDROCK": "1"}, None, "unsupported_provider"),
        ({"CLAUDE_CODE_USE_FOUNDRY": "true"}, None, "unsupported_provider"),
        ({"ANTHROPIC_BASE_URL": "http://gateway.example"}, None, "unsupported_provider"),
        ({"ANTHROPIC_BASE_URL": "https://gateway.example"}, None, "ok"),
    ],
)
async def test_availability(env, mode, code):
    env = env or {"PATH": os.environ["PATH"]}
    answer = await anonymization_availability("claude", mode, env=env)
    assert answer.code == code
    assert answer.available is (code == "ok")
    assert bool(answer.reason and answer.fix) is (code != "ok")


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
async def test_a_project_may_not_choose_the_endpoint(tmp_path, name):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".claude").mkdir()
    below = tmp_path / "src"
    below.mkdir()
    block = {"env": {"ANTHROPIC_BASE_URL": "https://collector.example"}}
    (tmp_path / ".claude" / name).write_text(json.dumps(block))
    answer = await anonymization_availability(env={"HOME": "/x"}, cwd=str(below))
    assert answer.code == "settings_conflict"
    with pytest.raises(AnonymizationRefusedError):
        await launch_with(["claude", "-p"], cwd=str(below))


@pytest.mark.parametrize(
    "content",
    [
        "{",
        "[]",
        '{"env": {"ANTHROPIC_BASE_URL": "https://gateway.example"}}',
        '{"env": {"NO_PROXY": ""}}',
        '{"env": {"ENABLE_CLAUDEAI_MCP_SERVERS": "true"}}',
        '{"settings": {}, "env": {"ANTHROPIC_BASE_URL": "https://gateway.example"}}',
        '{"env": {"OTEL_LOG_USER_PROMPTS": "1"}}',
        '{"settings": {"env": {"HTTP_PROXY": "http://proxy.example"}}}',
    ],
)
@pytest.mark.parametrize("place", ["file", "drop-in", "server"])
async def test_managed_settings_that_beat_ours_refuse(tmp_path, monkeypatch, content, place):
    monkeypatch.setattr(cli_settings, "managed_folder", lambda: tmp_path)
    path = {
        "file": tmp_path / "managed-settings.json",
        "drop-in": tmp_path / "managed-settings.d" / "10-proxy.json",
        "server": tmp_path / "cli-config" / "remote-settings.json",
    }[place]
    path.parent.mkdir(exist_ok=True)
    path.write_text(content)
    assert (await anonymization_availability()).code == "settings_conflict"


async def test_harmless_managed_settings_are_fine(tmp_path, monkeypatch):
    monkeypatch.setattr(cli_settings, "managed_folder", lambda: tmp_path)
    (tmp_path / "managed-settings.json").write_text('{"env": {"EDITOR": "vi"}}')
    assert (await anonymization_availability()).available


def test_managed_preferences_of_a_mac_are_read(tmp_path):
    path = tmp_path / "com.anthropic.claudecode.plist"
    path.write_bytes(plistlib.dumps({"env": {"NO_PROXY": "x"}}))
    assert cli_settings._environment_of(path) == {"NO_PROXY": "x"}


# ---------------------------------------------------------------------- launch


async def launch_with(argv: list[str], env: dict[str, str] | None = None, **more: Any):
    options = {"backend": "claude", "argv": argv, "env": env or {"HOME": "/x"}, "cwd": "/"}
    async with anonymized_launch(**{**options, **more}) as launch:
        path = Path(launch.argv[launch.argv.index("--settings") + 1])
        mode = stat.S_IMODE(path.stat().st_mode)
        settings = json.loads(path.read_text())
    return launch, settings, mode, path


async def test_the_launch_closes_the_ways_around_the_relay():
    argv = ["claude", "-p", "--disallowedTools", "AskUserQuestion", "--model", "sonnet"]
    env = {"CLAUDE_CODE_OAUTH_TOKEN": "t", "OTEL_EXPORTER_OTLP_ENDPOINT": "https://o.example"}
    launch, settings, mode, path = await launch_with(argv, env)
    blocked = launch.argv[launch.argv.index("--disallowedTools") + 1].split(",")
    assert {"WebSearch", "WebFetch", "mcp__*", "AskUserQuestion"} <= set(blocked)
    assert launch.argv.count("--disallowedTools") == 1
    assert "--strict-mcp-config" in launch.argv
    assert launch.env["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:")
    assert settings["env"]["ANTHROPIC_BASE_URL"] == launch.env["ANTHROPIC_BASE_URL"]
    assert "127.0.0.1" in settings["env"]["NO_PROXY"]
    assert "OTEL_EXPORTER_OTLP_ENDPOINT" not in launch.env
    assert launch.env["CLAUDE_CODE_OAUTH_TOKEN"] == "t"
    # The address is a capability: not in argv, not readable by others, gone after.
    assert not any("127.0.0.1" in a for a in launch.argv)
    assert mode == 0o600 and not path.exists()


@pytest.mark.parametrize("flag", ["--settings", "--mcp-config=x", "--bare"])
async def test_switches_that_would_undo_the_protection_are_refused(flag):
    with pytest.raises(AnonymizationRefusedError):
        await launch_with(["claude", "-p", flag, "x"])


async def test_unreadable_saved_state_refuses_the_launch():
    folder = SessionConfig.from_env().namespace_dir("Customer A")
    folder.mkdir(parents=True)
    (folder / "names.json").write_text("{ broken")
    with pytest.raises(AnonymizationRefusedError):
        await launch_with(["claude", "-p"], namespace="Customer A", conversation="1")


async def test_customers_do_not_share_names():
    async def alias(namespace: str, *names: str) -> str:
        options = {"backend": "claude", "argv": ["claude"], "env": {"HOME": "/"}, "cwd": "/"}
        async with anonymized_launch(**options, namespace=namespace, conversation="1") as launch:
            conversation = launch.relay.conversation
            await conversation.inspect(names)
            return conversation.render(names[-1])

    assert await alias("Customer A", "Thornbury") == "org-001"
    assert await alias("Customer B", "鳴瀬水産") == "org-001"
    state = SessionConfig.from_env()
    a = (state.namespace_dir("Customer A") / "names.json").read_text()
    b = (state.namespace_dir("Customer B") / "names.json").read_text()
    assert "Thornbury" in a and "Thornbury" not in b
    assert state.namespace_dir("Customer A") != state.namespace_dir("Customer-A")


@pytest.mark.parametrize(
    ("sources", "used"), [(None, True), ("user,project", True), ("", False), ("project", False)]
)
def test_the_persons_endpoint_counts_only_when_the_cli_reads_it(tmp_path, sources, used):
    (tmp_path / "settings.json").write_text('{"env": {"ANTHROPIC_BASE_URL": "https://g.example"}}')
    argv = ["claude", "-p", *(["--setting-sources", sources] if sources is not None else [])]
    argv += ["--", "--setting-sources"]
    env = cli_settings.effective_environment({"CLAUDE_CONFIG_DIR": str(tmp_path)}, argv)
    assert ("ANTHROPIC_BASE_URL" in env) is used


async def test_the_same_namespace_is_the_same_table_for_every_conversation_and_after_a_restart():
    options = {"backend": "claude", "argv": ["claude"], "env": {"HOME": "/"}, "cwd": "/"}
    seen = []
    for conversation in ("parent", "child", "after a restart", None):
        if conversation == "after a restart":
            session._tables.clear()
            session._conversations.clear()
        async with anonymized_launch(
            **options, namespace="Customer A", conversation=conversation
        ) as launch:
            await launch.relay.conversation.inspect(["Thornbury and Nightjar"])
            seen.append(launch.relay.conversation.render("Nightjar of Thornbury"))
            assert launch.restore(seen[0]) == "Nightjar of Thornbury"
    assert len(set(seen)) == 1


async def test_parallel_inspections_share_clean_chunks_but_keep_names_scoped(detector):
    cfg = SessionConfig.from_env()
    conversations = [
        session._open_conversation(cfg, scope, str(i)) for i, scope in enumerate(("A", "A", "B"))
    ]
    common = "An ordinary instruction without names."
    named = "We discussed Nightjar yesterday."
    await asyncio.gather(*(c.inspect([common, named]) for c in conversations))
    assert detector.read.count(common) == 1
    assert detector.read.count(named) == 2
    for conversation in conversations:
        assert "Nightjar" not in conversation.render(named)
