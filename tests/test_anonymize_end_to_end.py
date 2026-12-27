"""The policy and the anonymizing relay together: what a context's setting really sends.

A real CLI process talks to a model endpoint on the loopback interface, so nothing leaves the
machine and every byte a provider would get can be read. All names are fictional.
"""

from __future__ import annotations

import re
import shutil

import pytest

pytest.importorskip("tests.anonymize_rigs", reason="needs the anonymizing relay (#2592)")

from claude_code_core.privacy.session_config import SessionConfig

from claude_code_core.backend import create_backend
from claude_discord import anonymize_policy
from claude_discord.cogs._run_helper import run_claude_with_config
from claude_discord.cogs.run_config import RunConfig
from claude_discord.console.triage import ask_model
from claude_discord.discord_ui.inbox_classifier import classify
from claude_discord.discord_ui.thread_renamer import suggest_title
from tests.anonymize_helpers import policy as policy
from tests.anonymize_rigs import ScriptedModel
from tests.test_anonymize_session import detector as detector
from tests.test_anonymize_session import write_fake_cli
from tests.test_run_helper import _thread

NAME = "鳴瀬水産"
CLAUDE = shutil.which("claude")


def repeat_name(body):
    """Answers with the customer's name exactly as the model was given it."""
    found = re.search(r"\borg-\d+\b", str(body["messages"]), re.IGNORECASE)
    alias = found[0] if found else NAME
    return [{"type": "text", "text": f"{alias} について"}]


async def run_turn(cli, folder, thread_id, session_id=None, backend="claude"):
    answers: list[str] = []

    async def sink(text, error):
        answers.append(str(error or text))

    runner = create_backend(
        backend=backend,
        command=cli,
        model="sonnet",
        working_dir=str(folder),
        timeout_seconds=60,
        dangerously_skip_permissions=True,
        thread_id=thread_id,
    )
    config = RunConfig(
        thread=_thread(thread_id, editable=True),
        runner=runner,
        prompt=f"{NAME} の見積です。",
        session_id=session_id,
        result_sink=sink,
    )
    return await run_claude_with_config(config), answers


async def test_a_contexts_setting_decides_what_the_model_gets(
    policy, detector, tmp_path, monkeypatch
) -> None:
    cli = write_fake_cli(tmp_path)
    async with ScriptedModel(repeat_name) as model:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", model.url)
        await run_turn(cli, tmp_path, 1)
        assert NAME in model.sent  # Off: as before.
        await policy.set_scope("Acme", True, "me")
        await policy.set_unplaced("default")
        policy._guess = _acme
        model.bodies.clear()
        session, answers = await run_turn(cli, tmp_path, 2)
        assert model.bodies and NAME not in model.sent
        assert NAME in answers[0]  # The person still sees the real name.
        # The context is turned off and the session is forked elsewhere: still anonymized, and
        # with the same table.
        await policy.set_scope("Acme", None, "me")
        await run_turn(cli, tmp_path, 2, session)
        await run_turn(cli, tmp_path, 3, session)
        assert len(model.bodies) == 3 and NAME not in model.sent
        spaces = SessionConfig.from_env().state_dir / "namespaces"
        assert [p.name.rpartition("-")[0] for p in spaces.iterdir()] == ["Acme"]


async def _acme(_folder: str) -> str:
    return "Acme"


async def test_nothing_is_sent_when_the_detector_is_missing(
    policy, detector, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("CCDB_ANONYMIZE_DETECTOR_PYTHON", str(tmp_path / "gone"))
    await policy.choose("t1", True, "me")
    async with ScriptedModel(repeat_name) as model:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", model.url)
        _, answers = await run_turn(write_fake_cli(tmp_path), tmp_path, 1)
        assert model.bodies == []
    assert "cannot run" in answers[0]


@pytest.mark.skipif(CLAUDE is None, reason="the Claude CLI is not installed")
@pytest.mark.parametrize("name", ["title", "triage", "inbox"])
async def test_the_relays_own_calls_send_no_name(
    name, policy, detector, tmp_path, monkeypatch
) -> None:
    calls = {
        "title": lambda: suggest_title(f"{NAME} の見積", claude_command=CLAUDE),
        "triage": lambda: ask_model(f"{NAME} の見積", command=CLAUDE, timeout=30),
        "inbox": lambda: classify(f"{NAME} の見積です。よいですか?", claude_command=CLAUDE),
    }
    await policy.choose("t1", True, "me")
    async with ScriptedModel(repeat_name) as model:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", model.url)
        async with anonymize_policy.deciding_for_thread(1):
            answer = await calls[name]()
        assert model.bodies, "the call was not made"
        assert NAME not in model.sent
    if name != "inbox":
        assert NAME in str(answer)
