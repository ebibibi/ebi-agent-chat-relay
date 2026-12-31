"""Opt-in loopback trial using installed detector weights and synthetic data only."""

import asyncio
import json
import os
import time
from pathlib import Path

import pytest

from claude_code_core.privacy.dictionary import add_name
from claude_code_core.privacy.relay import AnonymizingRelay
from claude_code_core.privacy.sent import latest
from claude_code_core.privacy.session import _open_conversation, detector_for
from claude_code_core.privacy.session_config import SessionConfig
from tests.anonymize_rigs import ScriptedModel
from tests.test_anonymize_relay import post


@pytest.mark.skipif(os.getenv("RUN_LOCAL_NER") != "1", reason="requires installed models")
async def test_real_local_detector(tmp_path: Path, monkeypatch):
    for k in list(os.environ):
        if k.startswith("CCDB_ANONYMIZE_"):
            monkeypatch.delenv(k)
    base = SessionConfig.from_env()
    monkeypatch.setenv("CCDB_ANONYMIZE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("CCDB_ANONYMIZE_RULES", str(tmp_path / "empty.json"))
    monkeypatch.setenv("CCDB_ANONYMIZE_MODELS_DIR", str(base.models_dir))
    monkeypatch.setenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", str(base.detector_python))
    cfg = SessionConfig.from_env()
    assert cfg.reviewer_url is None
    worker = detector_for(cfg)
    names = ["諸星あかり", "諸星 あかり", "諸星　あかり", "鷲尾", "株式会社星凪商事"]
    for n in (names[0], *names[3:]):
        add_name("trial", n, "org" if n.startswith("株") else "person")
    findings = []

    async def run(i, text, scope="trial", system=""):
        start = time.monotonic()
        state = _open_conversation(cfg, scope, str(i))
        async with (
            ScriptedModel(
                lambda b: [{"type": "text", "text": b["messages"][0]["content"]}]
            ) as model,
            AnonymizingRelay(state, model.url, thread=str(i)) as relay,
        ):
            body = {"model": "test", "messages": [{"role": "user", "content": text}]}
            if system:
                body["system"] = system
            code, reply, _ = await post(relay.base_url + "/v1/messages", body)
            print(i, code, round(time.monotonic() - start, 3), relay.stats, flush=True)
            assert code == 200 and latest(str(i)) == model.bodies[0]
            sent = json.loads(model.sent)["messages"][0]["content"]
            restored = json.loads(reply)["content"][0]["text"]
            print(sent, restored, flush=True)
            assert restored == text
            for marker in [
                "諸星",
                "あかり",
                "鷲尾",
                "星凪",
                "yuki",
                "hoshinagi",
                "霧島",
                "凪沙",
                "風鈴台",
            ]:
                if marker in model.sent:
                    findings.append((i, marker))
            return sent

    try:
        text = "株式会社星凪商事の諸星あかりです。決裁は鷲尾さん。連絡先はyuki@hoshinagi.invalid。"
        from tests.test_anonymize_session import runner_for, turn, write_fake_cli

        cli = write_fake_cli(tmp_path)
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cli"))
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fictional")
        for k in (
            "CLAUDE_CODE_OAUTH_TOKEN",
            "ANTHROPIC_AUTH_TOKEN",
            "CCDB_EXECUTION_MODE",
            "CCDB_CLI_ENV_FILE",
        ):
            monkeypatch.delenv(k, raising=False)

        async def first(i):
            runner = runner_for(
                cli, tmp_path, thread_id=i, anonymize_namespace="trial", timeout_seconds=3
            )
            start = time.monotonic()
            events = await turn(runner, text)
            print(
                "runner",
                i,
                round(time.monotonic() - start, 3),
                [e.text or e.error for e in events],
                flush=True,
            )
            assert not events[-1].error and events[-1].is_complete
            assert any("Preparing local" in (e.text or "") for e in events)
            assert "hoshinagi" not in upstream.sent and "諸星" not in upstream.sent
            assert latest(str(i)) in upstream.bodies

        async with ScriptedModel(lambda b: [{"type": "text", "text": "ok"}]) as upstream:
            monkeypatch.setenv("ANTHROPIC_BASE_URL", upstream.url)
            await asyncio.gather(*(first(i) for i in range(1, 4)))
        await run(1, text)
        await run(1, text)
        aliases = await run(1, "諸星あかり、諸星 あかり、諸星　あかり")
        assert len({alias.split("-alt")[0] for alias in aliases.split("、")}) == 1
        await run(4, "株式会社風鈴台の霧島凪沙さんに確認しました。", "unknown")
        await run(
            5,
            text,
            system="\n".join(
                f"Section {i}. Review the project requirements before modifying any files. "
                f"Verify the results for task {i}."
                for i in range(250)
            ),
        )
        # A plain word deliberately becomes a protected name only after turn one.
        old = "Please send the blue umbrella tomorrow."
        assert await run(6, old, "changed") == old
        add_name("changed", "blue umbrella", "org")
        state = _open_conversation(cfg, "changed", "6")
        async with (
            ScriptedModel(lambda b: [{"type": "text", "text": "ok"}]) as model,
            AnonymizingRelay(state, model.url, thread="6") as relay,
        ):
            body = {"model": "test", "messages": [{"role": "user", "content": old}]}
            assert (await post(relay.base_url + "/v1/messages", body))[0] == 400
            assert model.bodies == []
        assert "blue umbrella" not in await run(7, old, "changed")
        print("findings", findings, flush=True)
        assert not findings
    finally:
        await worker.close()
