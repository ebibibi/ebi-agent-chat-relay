"""The system prompt stays the same across turns; per-turn data rides on the user message.

Claude Code records the system prompt on a conversation's first request and
replays it on every resume, so anything per-turn placed there is frozen at the
first turn. Backends without that snapshot (Codex, pi) re-send it and lose the
prompt cache whenever it changes. Either way per-turn data belongs next to the
turn's user message, sent as a delta. See issue #1778.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from claude_code_core.lounge_repo import LoungeMessage
from claude_code_core.memory_surface import MemorySurface
from claude_discord.cogs._run_helper import _build_system_context
from claude_discord.cogs.run_config import RunConfig
from claude_discord.concurrency import SessionRegistry
from claude_discord.turn_context import (
    TurnContextTracker,
    attach_turn_context,
    build_turn_context,
)


def _runner() -> MagicMock:
    runner = MagicMock()
    runner.working_dir = "/tmp/example"
    runner.api_port = None
    return runner


def _msg(msg_id: int, text: str, thread_id: int | None = None) -> LoungeMessage:
    return LoungeMessage(
        id=msg_id,
        label=f"bot{msg_id}",
        message=text,
        posted_at=f"2026-12-05 10:{msg_id:02d}:00",
        thread_id=thread_id,
    )


class _Lounge:
    def __init__(self) -> None:
        self.messages: list[LoungeMessage] = []
        self.get_recent = AsyncMock(side_effect=self._recent)

    async def _recent(self, limit: int = 10) -> list[LoungeMessage]:
        return self.messages[-limit:]


def _config(
    surface: MemorySurface,
    lounge: _Lounge,
    registry: SessionRegistry,
    *,
    session_id: str | None,
    prompt: str = "do the work",
    post_compact_rerun: bool = False,
) -> RunConfig:
    return RunConfig(
        surface=surface,
        runner=_runner(),
        prompt=prompt,
        session_id=session_id,
        lounge_repo=lounge,  # type: ignore[arg-type]
        registry=registry,
        post_compact_rerun=post_compact_rerun,
    )


@pytest.fixture
def world() -> tuple[MemorySurface, _Lounge, SessionRegistry, TurnContextTracker]:
    return MemorySurface(), _Lounge(), SessionRegistry(), TurnContextTracker()


async def test_system_prompt_is_identical_across_turns_while_the_world_changes(world) -> None:
    surface, lounge, registry, _ = world
    lounge.messages = [_msg(1, "starting the deploy")]
    registry.register(111, "other task", "/srv/a")
    first = await _build_system_context(_config(surface, lounge, registry, session_id=None))

    lounge.messages.append(_msg(2, "rotating the zebra logs"))
    registry.register(222, "yet another task", "/srv/b")
    second = await _build_system_context(
        _config(surface, lounge, registry, session_id="sess-1", post_compact_rerun=True)
    )

    assert first == second
    assert first is not None
    assert "AI LOUNGE" in first
    assert "CONCURRENCY NOTICE" in first
    for changing in ("starting the deploy", "rotating the zebra logs", "other task", "/srv/b"):
        assert changing not in first


async def test_fresh_session_gets_the_full_snapshot(world) -> None:
    surface, lounge, registry, tracker = world
    lounge.messages = [_msg(1, "starting the deploy"), _msg(2, "mine", surface.thread_key)]
    registry.register(111, "other task", "/srv/a")

    block = await build_turn_context(
        _config(surface, lounge, registry, session_id=None), tracker=tracker
    )

    assert block is not None
    assert "starting the deploy" in block
    assert "[this thread]" in block
    assert "other task" in block and "/srv/a" in block


async def test_resumed_turn_carries_only_new_lounge_posts(world) -> None:
    surface, lounge, registry, tracker = world
    lounge.messages = [_msg(1, "old news")]
    await build_turn_context(_config(surface, lounge, registry, session_id=None), tracker=tracker)

    lounge.messages.append(_msg(2, "fresh news"))
    block = await build_turn_context(
        _config(surface, lounge, registry, session_id="sess-1"), tracker=tracker
    )

    assert block is not None
    assert "fresh news" in block
    assert "old news" not in block


async def test_nothing_changed_means_no_block(world) -> None:
    surface, lounge, registry, tracker = world
    lounge.messages = [_msg(1, "old news")]
    registry.register(111, "other task", "/srv/a")
    await build_turn_context(_config(surface, lounge, registry, session_id=None), tracker=tracker)

    block = await build_turn_context(
        _config(surface, lounge, registry, session_id="sess-1"), tracker=tracker
    )

    assert block is None


async def test_session_list_is_resent_only_when_it_changes(world) -> None:
    surface, lounge, registry, tracker = world
    registry.register(111, "other task", "/srv/a")
    await build_turn_context(_config(surface, lounge, registry, session_id=None), tracker=tracker)

    # The other session starting a new turn rewrites its description, not membership.
    registry.register(111, "other task, next message", "/srv/a")
    assert (
        await build_turn_context(
            _config(surface, lounge, registry, session_id="sess-1"), tracker=tracker
        )
        is None
    )

    registry.unregister(111)
    registry.register(222, "new neighbour", "/srv/b")
    block = await build_turn_context(
        _config(surface, lounge, registry, session_id="sess-1"), tracker=tracker
    )
    assert block is not None
    assert "new neighbour" in block and "/srv/b" in block

    registry.unregister(222)
    block = await build_turn_context(
        _config(surface, lounge, registry, session_id="sess-1"), tracker=tracker
    )
    assert block is not None
    assert "No other" in block


async def test_unknown_state_on_resume_sends_the_full_snapshot(world) -> None:
    """After a relay restart the tracker is empty: show everything once."""
    surface, lounge, registry, tracker = world
    lounge.messages = [_msg(1, "old news")]

    block = await build_turn_context(
        _config(surface, lounge, registry, session_id="sess-1"), tracker=tracker
    )

    assert block is not None and "old news" in block


async def test_the_session_is_registered_even_without_a_block(world) -> None:
    surface, lounge, registry, tracker = world
    await build_turn_context(_config(surface, lounge, registry, session_id=None), tracker=tracker)
    assert surface.thread_key in {s.thread_id for s in registry.list_active()}


async def test_post_compact_guardrail_rides_on_the_rerun_turn_only(world) -> None:
    surface, lounge, registry, tracker = world
    await build_turn_context(_config(surface, lounge, registry, session_id=None), tracker=tracker)

    rerun = await build_turn_context(
        _config(surface, lounge, registry, session_id="s", post_compact_rerun=True),
        tracker=tracker,
    )
    after = await build_turn_context(
        _config(surface, lounge, registry, session_id="s"), tracker=tracker
    )

    assert rerun is not None and "POST-COMPACT GUARDRAIL" in rerun
    assert after is None


async def test_slash_command_prompt_is_left_alone_and_the_delta_waits(world) -> None:
    """A block in front of /skill would break the command; after it, it becomes arguments."""
    surface, lounge, registry, tracker = world
    lounge.messages = [_msg(1, "old news")]
    await build_turn_context(_config(surface, lounge, registry, session_id=None), tracker=tracker)

    lounge.messages.append(_msg(2, "fresh news"))
    skipped = await build_turn_context(
        _config(surface, lounge, registry, session_id="s", prompt="/goodmorning"),
        tracker=tracker,
    )
    later = await build_turn_context(
        _config(surface, lounge, registry, session_id="s"), tracker=tracker
    )

    assert skipped is None
    assert later is not None and "fresh news" in later


def test_attach_puts_the_block_before_the_user_text() -> None:
    assert attach_turn_context("hello", None) == "hello"
    combined = attach_turn_context("hello", "<relay-context>x</relay-context>")
    assert combined.startswith("<relay-context>")
    assert combined.endswith("hello")


async def test_lounge_failure_does_not_block_the_turn(world) -> None:
    surface, _, registry, tracker = world
    broken = MagicMock()
    broken.get_recent = AsyncMock(side_effect=RuntimeError("db locked"))
    config = RunConfig(
        surface=surface,
        runner=_runner(),
        prompt="x",
        lounge_repo=broken,
        registry=registry,
    )
    await build_turn_context(config, tracker=tracker)  # must not raise


async def test_a_slash_command_rerun_still_gets_the_guardrail(world) -> None:
    """The block cannot ride on /skill, so the guardrail goes into the system prompt.

    Compaction already re-records the system prompt, so this costs no extra cache.
    """
    surface, lounge, registry, tracker = world
    config = _config(
        surface, lounge, registry, session_id="s", prompt="/goodmorning", post_compact_rerun=True
    )

    assert await build_turn_context(config, tracker=tracker) is None
    system = await _build_system_context(config)
    assert system is not None and "POST-COMPACT GUARDRAIL" in system


async def test_an_ordinary_rerun_keeps_the_guardrail_out_of_the_system_prompt(world) -> None:
    surface, lounge, registry, _ = world
    config = _config(surface, lounge, registry, session_id="s", post_compact_rerun=True)
    assert "POST-COMPACT GUARDRAIL" not in (await _build_system_context(config) or "")
