"""Notes a turn left behind go to the agent once, never to the person."""

import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from claude_code_core.memory_surface import MemorySurface
from claude_code_core.types import MessageType, StreamEvent
from claude_discord import vault_followup
from claude_discord.cogs._run_helper import run_claude_with_config
from claude_discord.cogs.run_config import RunConfig
from claude_discord.console.messages import _AUTOMATIC_PROMPT

KEY = 42


def git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def wt(tmp_path, monkeypatch):
    root = tmp_path / "notes"
    (root / "02_Contexts").mkdir(parents=True)
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(root))
    git(root, "init", "-b", "main")
    git(root, "config", "user.email", "test@example.org")
    git(root, "config", "user.name", "Test")
    git(root, "commit", "--allow-empty", "-m", "start")
    path = tmp_path / "wt-42"
    git(root, "worktree", "add", "-b", f"session/{KEY}", str(path))
    vault_followup._known.clear()
    yield path
    vault_followup._known.clear()


class Agent:
    """A backend whose turns run the given steps in the session worktree."""

    def __init__(self, *turns) -> None:
        self.turns = list(turns)
        self.prompts: list[str] = []
        self.runner = MagicMock()
        self.runner.clone.return_value = self.runner
        self.runner.api_port = None
        self.runner.unconsumed_messages = lambda: []
        self.runner.interrupt = AsyncMock()
        self.runner.run = self._run

    async def _run(self, prompt, session_id=None):
        self.prompts.append(prompt)
        step, *outcome = self.turns.pop(0)
        step()
        kind = outcome[0] if outcome else "done"
        yield StreamEvent(message_type=MessageType.SYSTEM, session_id="s")
        if kind == "stopped":
            return
        yield StreamEvent(message_type=MessageType.ASSISTANT, text="answer")
        yield StreamEvent(
            message_type=MessageType.RESULT,
            is_complete=True,
            session_id="s",
            text="answer",
            error="boom" if kind == "error" else None,
            interrupted=kind == "interrupted",
        )


class Conversation(MemorySurface):
    thread_key = KEY


async def turn(agent: Agent, **extra):
    face = Conversation()
    await run_claude_with_config(
        RunConfig(surface=face, runner=agent.runner, prompt="hi", session_id="s", **extra)
    )
    return [str(notice) for notice in face.notices]


def write(wt, text="note"):
    return lambda: (wt / "n.md").write_text(text)


def commit(wt):
    def step():
        write(wt)()
        git(wt, "add", ".")
        git(wt, "commit", "-m", "note")

    return step


def nothing():
    pass


@pytest.mark.parametrize("left", [write, commit])
async def test_left_behind_goes_to_the_agent_once(wt, left):
    agent = Agent((left(wt),), (nothing,), (nothing,))
    notices = await turn(agent)
    assert len(agent.prompts) == 2
    assert vault_followup.HEADER in agent.prompts[1]
    assert f"session/{KEY}" in agent.prompts[1] and str(wt) in agent.prompts[1]
    assert not any("ault" in n or "session/" in n for n in notices)
    # The agent could not save it. Later turns do not nag.
    await turn(agent)
    assert len(agent.prompts) == 3


async def test_followup_that_changes_the_leftover_does_not_loop(wt):
    agent = Agent((write(wt),), (commit(wt),), (nothing,))
    await turn(agent)
    await turn(agent)
    assert len(agent.prompts) == 3


async def test_older_leftovers_start_nothing_but_new_ones_do(wt):
    commit(wt)()
    agent = Agent((nothing,), (write(wt, "more"),), (nothing,))
    await turn(agent)
    assert len(agent.prompts) == 1
    await turn(agent)
    assert len(agent.prompts) == 3
    assert "uncommitted changes" in agent.prompts[2]
    assert "not delivered" not in agent.prompts[2]


async def test_more_edits_to_an_old_leftover_count_as_new(wt):
    write(wt)()
    agent = Agent((write(wt, "longer note"),), (nothing,))
    await turn(agent)
    assert len(agent.prompts) == 2


@pytest.mark.parametrize("outcome", ["stopped", "interrupted", "error"])
async def test_stopped_or_failed_turn_waits_for_the_next_normal_one(wt, outcome):
    agent = Agent((write(wt), outcome), (nothing,), (nothing,))
    await turn(agent)
    assert len(agent.prompts) == 1
    await turn(agent)
    assert len(agent.prompts) == 3
    assert vault_followup.HEADER in agent.prompts[2]


async def test_queued_delivery_is_silent(wt):
    def step():
        commit(wt)()
        tip = git(wt, "rev-parse", "HEAD")
        git(wt, "update-ref", f"refs/ebi-workspace/ready/{tip}", tip)

    agent = Agent((step,))
    notices = await turn(agent)
    assert len(agent.prompts) == 1
    assert not any("ault" in n for n in notices)


async def test_returned_delivery_is_handed_back(wt):
    def queue():
        commit(wt)()
        tip = git(wt, "rev-parse", "HEAD")
        git(wt, "update-ref", f"refs/ebi-workspace/ready/{tip}", tip)

    agent = Agent((queue,), (nothing,), (nothing,))
    await turn(agent)
    tip = git(wt, "rev-parse", "HEAD")
    git(wt, "update-ref", f"refs/ebi-workspace/review/{tip}", tip)
    git(wt, "update-ref", "-d", f"refs/ebi-workspace/ready/{tip}")
    await turn(agent)
    assert len(agent.prompts) == 3


async def test_a_caller_waiting_for_the_reply_gets_the_reply(wt):
    sink = AsyncMock()
    agent = Agent((write(wt),))
    await turn(agent, result_sink=sink)
    assert len(agent.prompts) == 1
    sink.assert_awaited_once_with("answer", None)


async def test_unverified_state_keeps_what_was_known(wt):
    write(wt)()
    state = await vault_followup.left_behind(KEY)
    assert vault_followup.take_new(KEY, state)
    from claude_discord.vault_guard import VaultState

    assert not vault_followup.take_new(KEY, VaultState("vault_unverified"))
    assert not vault_followup.take_new(KEY, state)


def test_prompt_is_recognised_as_automatic():
    assert _AUTOMATIC_PROMPT.match(vault_followup.HEADER)
