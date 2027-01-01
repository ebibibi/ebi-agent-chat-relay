"""Every model call the relay itself makes follows the same decision (ADR-0056).

Each case runs the real call with a small program in place of the CLI. The program writes down
what it received, so a test sees exactly what would have left.
"""

from __future__ import annotations

import re
import stat
import sys
from pathlib import Path

import pytest

from claude_discord import anonymize_policy
from claude_discord.anonymize_policy import OwnCall
from claude_discord.console import quick_ask, triage, triage_models
from claude_discord.console.finder import ThreadFinder
from claude_discord.discord_ui import inbox_classifier, thread_renamer
from claude_discord.turn_ai import TurnAI
from tests.anonymize_helpers import ALIAS, REAL
from tests.anonymize_helpers import no_relay as no_relay
from tests.anonymize_helpers import policy as policy
from tests.anonymize_helpers import relay as relay

TEXT = f"Call {REAL} about the site"


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """A fake CLI; returns (path, what it received so far)."""
    seen = tmp_path / "seen.txt"
    program = tmp_path / "cli"
    program.write_text(
        f"#!{sys.executable}\nimport sys, json, select\n"
        "got = ' '.join(sys.argv[1:])\n"
        "if '-p' not in sys.argv or select.select([sys.stdin], [], [], 0.2)[0]:\n"
        "    got += sys.stdin.read()\n"
        f"open({str(seen)!r}, 'a').write(got)\n"
        "print('Reply')\n"
    )
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    return str(program), lambda: seen.read_text() if seen.exists() else ""


async def call_ask_model(command: str) -> object:
    return await triage.ask_model(TEXT, command=command, model="haiku")


async def call_ask_codex(command: str) -> object:
    return await triage_models.ask_codex(TEXT, command=command, model=None)


async def call_title(command: str) -> object:
    return await thread_renamer.suggest_title(TEXT, claude_command=command)


async def call_retitle(command: str) -> object:
    return await thread_renamer.suggest_retitle("Old", [TEXT], claude_command=command)


async def call_inbox(command: str) -> object:
    await inbox_classifier.classify(TEXT + "?", claude_command=command)
    return None


CALLS = [call_ask_model, call_ask_codex, call_title, call_retitle, call_inbox]
ON = OwnCall(True, "Acme", "t1")


@pytest.mark.parametrize("call", [c for c in CALLS if c is not call_ask_codex])
async def test_names_are_replaced(call, cli, policy, relay) -> None:
    command, seen = cli
    with anonymize_policy.deciding(ON):
        await call(command)
    assert ALIAS in seen() and REAL not in seen()
    assert relay.launches == [("claude", "Acme", "t1")]


async def test_a_backend_the_relay_cannot_protect_is_not_asked(cli, policy, relay) -> None:
    command, seen = cli
    with anonymize_policy.deciding(ON):
        assert await call_ask_codex(command) is None
    assert seen() == ""


@pytest.mark.parametrize("call", CALLS)
async def test_nothing_is_sent_when_it_cannot_be_anonymized(call, cli, policy, no_relay) -> None:
    command, seen = cli
    with anonymize_policy.deciding(ON):
        await call(command)
    assert seen() == ""


@pytest.mark.parametrize("call", CALLS)
async def test_off_sends_the_text_as_before(call, cli, policy, no_relay) -> None:
    command, seen = cli
    await call(command)
    assert REAL in seen()


@pytest.mark.parametrize("backend", ["pi", "antigravity"])
async def test_a_quick_question_to_another_backend(
    backend, cli, policy, relay, monkeypatch
) -> None:
    command, seen = cli
    monkeypatch.setenv("CCDB_PI_COMMAND", command)
    monkeypatch.setenv("CCDB_AGY_COMMAND", command)
    asker = quick_ask.QuickAsk.__new__(quick_ask.QuickAsk)
    monkeypatch.setattr(asker, "_router", lambda: None, raising=False)
    await asker._answer(TurnAI(backend=backend), TEXT)
    assert REAL in seen()
    before = seen()
    await policy.set_scope("Acme", True, "me")
    assert await asker._answer(TurnAI(backend=backend), TEXT) is None
    assert seen() == before


async def test_the_finders_own_agent_is_not_used_while_the_mode_is(policy) -> None:
    finder = ThreadFinder.__new__(ThreadFinder)
    asked: list[str] = []

    async def plain(query, notice):
        return {"notice": notice}

    async def ask(query):
        asked.append(query)
        return None

    finder._agent, finder._plain, finder._ask = object(), plain, ask
    await finder.find("contract")
    assert asked == ["contract"]
    await policy.set_scope("Acme", True, "me")
    await finder.find("contract")
    assert asked == ["contract"]


#: Modules that start a model CLI and are covered above, by the turn itself (_run_helper),
#: or by their own gateway (escalation). A new one must be added here on purpose.
COVERED = {
    "claude_discord/console/finder.py",
    "claude_discord/console/quick_ask.py",
    "claude_discord/console/triage.py",
    "claude_discord/console/triage_models.py",
    "claude_discord/console/codex_compact.py",
    "claude_discord/discord_ui/inbox_classifier.py",
    "claude_discord/discord_ui/thread_renamer.py",
}
#: Subprocesses that never carry conversation text to a model.
NOT_MODELS = {
    "claude_discord/cogs/auto_upgrade.py",  # git, uv and pip
    "claude_discord/console/antigravity_quota.py",  # usage figures
    "claude_discord/console/cli_login.py",  # sign-in
    "claude_discord/console/thread_archive.py",  # grep
    "claude_discord/cross_backend_handoff.py",  # loads a saved session; no prompt
    "claude_discord/discord_ui/engine_status.py",  # version and account
    "claude_discord/discord_ui/statusline.py",  # the person's status line script
    "claude_discord/jobs/process.py",  # the operator's own commands, from their own files
    "claude_discord/model_catalog.py",  # model names
    "claude_discord/restart_reservation.py",  # service manager
    "claude_discord/waits.py",  # CI probes
    "claude_discord/workspace_adapter.py",  # local Workspace script
}


def test_a_new_place_that_starts_a_program_has_to_say_whether_it_is_a_model() -> None:
    root = Path(__file__).resolve().parent.parent
    found = {
        str(path.relative_to(root))
        for path in (root / "claude_discord").rglob("*.py")
        if re.search(r"await asyncio\.create_subprocess_exec\(", path.read_text(encoding="utf-8"))
    }
    assert found == COVERED | NOT_MODELS
