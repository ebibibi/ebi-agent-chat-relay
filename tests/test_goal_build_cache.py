"""The home board, attention and direct polls share the same goal calculations."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from claude_discord.console import goal_tree as gt
from claude_discord.console import goals as gl
from tests.panel_clients import page_repo
from tests.test_console_boards import API, AUTH
from tests.test_console_boards import console as board_console
from tests.test_console_goals_api import notes as vault_notes
from tests.test_console_goals_api import setup

console = board_console
repo = page_repo
notes = vault_notes


async def read(console: Any, path: str) -> dict[str, Any]:
    response = await console.get(API + path, headers=AUTH)
    assert response.status == 200, await response.text()
    return await response.json()


async def test_concurrent_home_and_attention_polls_share_both_builds(
    console: Any, notes: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.setenv(gt.SWITCH_ENV, "1")
    # Even with human activity enabled, the consistency check can use the screen's tree.
    monkeypatch.setattr(server.goal_routes, "_human_at", AsyncMock(return_value={}))
    with (
        patch.object(gl, "build", wraps=gl.build) as goals,
        patch.object(gt, "build", wraps=gt.build) as tree,
    ):
        await asyncio.gather(
            read(console, "/goals"),
            read(console, "/goals/attention"),
            read(console, "/pages/goals-preview/board"),
            read(console, "/goals/tree"),
        )
        before = await read(console, "/goals")
        assert (goals.call_count, tree.call_count) == (1, 1)
        assert before["tree_preview"]
        monkeypatch.setenv(gt.SWITCH_ENV, "0")
        assert "tree_preview" not in await read(console, "/goals")
        assert goals.call_count == 1


async def test_only_current_inputs_are_reused(
    console: Any, notes: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.setenv(gt.SWITCH_ENV, "1")
    project = "Work/Client/Website"
    item = dict(id="t1", thread_id="1", workspace_path=project, title="Build", bucket="ai")
    monkeypatch.setattr(server, "_board_items", AsyncMock(side_effect=lambda: [dict(item)]))
    with (
        patch.object(gl, "build", wraps=gl.build) as goals,
        patch.object(gt, "build", wraps=gt.build) as tree,
    ):
        first = await read(console, "/goals")
        first_tree = await read(console, "/goals/tree")
        for path, result in (("/goals", first), ("/goals/tree", first_tree)):
            assert (await read(console, path + "?since=" + result["sig"]))["unchanged"]
        assert (goals.call_count, tree.call_count) == (1, 1)

        item["archived"] = True
        assert (await read(console, "/goals"))["goals"][0]["items"] == []
        assert (await read(console, "/goals/tree"))["nodes"]["f:" + project]["items"] == []
        directory = notes / "02_Contexts" / project
        (directory / "overview.md").write_text("## ゴール・完了条件\n\n- New target\n")
        assert (await read(console, "/goals"))["goals"][0]["projects"][0]["done_when"] == (
            "New target"
        )
        assert (await read(console, "/goals/tree"))["nodes"]["f:" + project]["done_when"] == (
            "New target"
        )
        (notes / "02_Contexts/Work/focus.md").write_text("## Goals\n### New title\n")
        assert (await read(console, "/goals"))["goals"][0]["title"] == "New title"
        assert (await read(console, "/goals/tree"))["pillars"][0]["title"] == "New title"
        assert (goals.call_count, tree.call_count) == (4, 4)


def test_sliding_window_expires_without_any_writes() -> None:
    from claude_discord.console.goal_build_cache import GoalBuildCache

    now = datetime(2026, 1, 1, tzinfo=UTC)
    items = [{"created_at": now.isoformat()}]
    cache = GoalBuildCache()

    def build() -> dict[str, Any]:
        return {"marker": object()}

    def at(moment: datetime) -> dict[str, Any]:
        return cache.get(items, None, (), moment, build)

    first = at(now)
    boundary = now + timedelta(days=7)
    assert at(boundary) == first
    assert at(boundary + timedelta(microseconds=1)) != first
