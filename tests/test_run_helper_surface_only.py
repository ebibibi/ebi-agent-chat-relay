"""A surface-only RunConfig must survive the whole run helper.

PR4 let a caller pass ``surface=`` instead of ``thread=``. Every caller that
actually did so was still a Discord one until PR6 rewired the scheduler, and
the helper's system-context builder still reached for ``config.thread.id``.
Nothing caught it: the scheduler's own tests mock ``run_claude_with_config``
out entirely, so the one function that broke was never executed.

These tests run it for real against a surface with no Discord object behind it.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from claude_code_core.memory_surface import MemorySurface
from claude_discord.cogs._run_helper import _build_system_context
from claude_discord.cogs.run_config import RunConfig
from claude_discord.concurrency import SessionRegistry
from claude_discord.turn_context import build_turn_context


def _runner() -> MagicMock:
    runner = MagicMock()
    runner.working_dir = "/tmp/example"
    runner.model = "test-model"
    return runner


async def test_system_context_is_built_without_a_discord_thread() -> None:
    surface = MemorySurface()
    config = RunConfig(
        surface=surface,
        runner=_runner(),
        prompt="scheduled work",
        registry=SessionRegistry(),
    )

    context = await _build_system_context(config)

    assert str(surface.thread_key) in context


async def test_file_delivery_guidance_forbids_local_path_links() -> None:
    surface = MemorySurface()
    config = RunConfig(
        surface=surface,
        runner=_runner(),
        prompt="send me the report",
    )

    context = await _build_system_context(config)

    assert "Discord cannot open local filesystem paths" in context
    assert "Never describe a local path as a clickable link" in context
    assert f".ccdb-attachments-{surface.thread_key}" in context


async def test_the_session_is_registered_under_the_surface_key() -> None:
    """The registry is how two sessions notice each other — a wrong key is a silent collision."""
    surface = MemorySurface()
    registry = SessionRegistry()
    config = RunConfig(
        surface=surface, runner=_runner(), prompt="scheduled work", registry=registry
    )

    await build_turn_context(config)

    assert surface.thread_key in {s.thread_id for s in registry.list_active()}


async def test_lounge_context_is_built_without_a_discord_thread() -> None:
    lounge_repo = MagicMock()
    lounge_repo.get_recent = AsyncMock(return_value=[])
    config = RunConfig(
        surface=MemorySurface(),
        runner=_runner(),
        prompt="scheduled work",
        lounge_repo=lounge_repo,
    )

    await build_turn_context(config)

    lounge_repo.get_recent.assert_awaited_once()


async def test_wait_guidance_appears_only_while_a_watcher_runs() -> None:
    from claude_discord import waits

    runner = _runner()
    runner.api_port = 8099
    config = RunConfig(surface=MemorySurface(), runner=runner, prompt="push and wait for CI")

    waits.register_watcher(None)
    assert "/api/waits" not in (await _build_system_context(config) or "")

    waits.register_watcher(MagicMock())
    try:
        assert "/api/waits" in (await _build_system_context(config) or "")
    finally:
        waits.register_watcher(None)


async def test_file_delivery_guidance_names_the_console() -> None:
    """A console conversation must not be told its files go to Discord."""
    surface = MemorySurface(frontend="console")
    config = RunConfig(surface=surface, runner=_runner(), prompt="send me the report")

    context = await _build_system_context(config)

    assert "Ebi AI Console cannot open local filesystem paths" in context
    assert "send files to Discord" not in context


async def test_console_thread_link_guidance_uses_verified_search_ids() -> None:
    config = RunConfig(surface=MemorySurface(), runner=_runner(), prompt="find earlier work")
    context = await _build_system_context(config)
    assert "[thread title](/#focus/t<thread_id>)" in context
    assert "[note title](/#note/<vault-relative path>)" in context
    assert "/api/search?q=" in context
    assert "Never invent thread IDs" in context


async def test_delegation_guidance_preserves_preselected_child_ai() -> None:
    config = RunConfig(surface=MemorySurface(), runner=_runner(), prompt="delegate work")
    context = await _build_system_context(config)
    assert "parent_thread_id" in context
    assert "child AI preferences" in context
    assert "native subagents" in context


async def test_a_parent_is_told_how_to_keep_its_situation_panel_current() -> None:
    surface = MemorySurface()
    config = RunConfig(surface=surface, runner=_runner(), prompt="coordinate the children")
    context = await _build_system_context(config)
    assert f"/api/threads/{surface.thread_key}/situation" in context
    assert '"doing"' in context
    assert '"decided"' in context


async def test_agents_are_told_to_ask_the_user_with_a_decision_request() -> None:
    surface = MemorySurface()
    config = RunConfig(surface=surface, runner=_runner(), prompt="anything")
    context = await _build_system_context(config) or ""
    # The format and the bar, in one place, for the markers and the situation panel alike.
    assert "## Asking the user: decision cards" in context
    assert "forgotten the whole matter" in context
    # The entry point is a command, not hand-written JSON (#1946).
    assert "ask_cli.py waiting --title" in context
    for flag in ("--context", "--option", "--recommend", "--deadline", "--multi", "--input"):
        assert flag in context
    assert "never copies a child's card" in context
    assert "Do not write questions into `asks`" in context
    # v1 told parents to write asks as short strings; that produced shorthand nobody could answer.
    assert "array of short strings" not in context


async def test_without_the_control_plane_there_is_no_request_format() -> None:
    runner = _runner()
    runner.api_port = None
    config = RunConfig(surface=MemorySurface(), runner=runner, prompt="anything")
    context = await _build_system_context(config) or ""
    assert "## Asking the user" not in context


async def test_agents_are_told_how_to_send_a_review_deck() -> None:
    surface = MemorySurface()
    config = RunConfig(surface=surface, runner=_runner(), prompt="anything")
    context = await _build_system_context(config) or ""
    assert "## Asking the user to look: review decks" in context
    assert "/api/threads/$DISCORD_THREAD_ID/reviews" in context
    assert '"type": "review_result"' in context
