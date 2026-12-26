"""A goal session opens from Goals, is told to start no other work, and cannot (#2517)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from claude_discord import goal_session
from claude_discord.cogs._run_helper import _build_system_context, _get_question_nudge_prompt
from claude_discord.cogs.run_config import RunConfig
from claude_discord.console import goal_session_start
from claude_discord.console import goals as gl
from claude_discord.console.completion_followup import CompletionFollowup
from claude_discord.console.workspace import Workspace
from claude_discord.database.settings_repo import SettingsRepository
from claude_discord.parent_mode import ParentModeSettings
from tests.panel_clients import page_repo
from tests.test_console_boards import API, AUTH, WRITE
from tests.test_console_boards import console as board_console
from tests.test_console_goals_api import notes as vault_notes
from tests.test_console_goals_api import setup
from tests.test_parent_mode_api import PARENT
from tests.test_parent_mode_api import api as spawn_api
from tests.test_parent_mode_api import bot as spawn_bot
from tests.test_parent_mode_api import db_path as spawn_db

console = board_console
repo = page_repo
notes = vault_notes
api = spawn_api
bot = spawn_bot
db_path = spawn_db
URL = API + "/pages/goals-preview"


class _Sessions:
    """Stands in for the session host: keeps what a start was given."""

    def __init__(self) -> None:
        self.started: list[dict] = []

    async def start(self, *, prepare=None, **kwargs) -> int:
        key = 9000 + len(self.started)
        if prepare is not None:
            await prepare(key)
        self.started.append(kwargs)
        return key


async def _board(console) -> dict:
    return (await (await console.get(URL + "/board", headers=AUTH)).json())["board"]


def _action(board: dict, key: str) -> dict | None:
    return next((a for a in board["actions"] if a["id"] == key), None)


async def _press(console, action: dict):
    body = {"id": action["id"], "token": action["token"], "values": {}}
    return await console.post(URL + "/actions", headers=WRITE, json=body)


def _host(server, monkeypatch) -> _Sessions:
    sessions = _Sessions()
    monkeypatch.setattr(server, "sessions", sessions)
    real = server._board_items

    async def items():
        # The board lists threads from the session store, which this host does not fill.
        have = await real()
        known = {i["id"] for i in have}
        return have + [
            {**i.as_dict(), "bucket": "done" if i.state == "done" else "me"}
            for i in await server.work_repo.list_all()
            if i.id not in known
        ]

    monkeypatch.setattr(server, "_board_items", items)
    return sessions


async def test_button_starts_one_session_and_then_resumes_it(
    console, notes, tmp_path, monkeypatch
) -> None:
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    sessions = _host(server, monkeypatch)

    board = await _board(console)
    assert board["sections"][0]["id"] == "goal-session"
    button = _action(board, "goal-session")
    assert _action(board, "goal-session-new") is None
    response = await _press(console, button)
    assert response.status == 200, await response.text()
    opened = [e for e in (await response.json())["effects"] if e["type"] == "open"]
    assert [e["target"] for e in opened] == ["9000"]

    item = await server.work_repo.get("t9000")
    assert set(item.tags) == {goal_session.TAG, "goal:none"}
    assert item.workspace_path is None and item.workspace_source == "pinned"
    assert await goal_session.is_session(server._settings_repo(), 9000)

    brief = sessions.started[0]["brief"]
    assert brief.startswith("[GOAL SESSION]")
    assert str(notes / "02_Contexts/Work/focus.md") in brief
    # The briefs that push one project on stay out.
    assert "[GOAL CONTEXT]" not in brief and "[EBI WORKSPACE CONTEXT]" not in brief

    # A second press goes back to the same conversation; starting afresh is a choice.
    board = await _board(console)
    response = await _press(console, _action(board, "goal-session"))
    opened = [e for e in (await response.json())["effects"] if e["type"] == "open"]
    assert [e["target"] for e in opened] == ["9000"] and len(sessions.started) == 1
    response = await _press(console, _action(board, "goal-session-new"))
    assert response.status == 200 and len(sessions.started) == 2


async def test_failed_start_is_retried_with_the_same_item(
    console, notes, tmp_path, monkeypatch
) -> None:
    server = console.console_server
    setup(SimpleNamespace(console=server), notes, tmp_path, monkeypatch)
    monkeypatch.setattr(server, "sessions", None)
    for _ in range(2):
        response = await _press(console, _action(await _board(console), "goal-session"))
        assert response.status == 400
    left = [i for i in await server.work_repo.list_all() if goal_session.TAG in i.tags]
    assert len(left) == 1


async def test_console_goals_alone_reach_the_agent(console, monkeypatch) -> None:
    server = console.console_server
    server.workspace = Workspace(None)
    assert _action(await _board(console), "goal-session") is None
    await server._settings_repo().set(
        goal_session_start.LOCAL_GOALS_KEY,
        json.dumps({"a": {"title": "Run a marathon", "done_when": "Finish one", "due": ""}}),
    )
    sessions = _host(server, monkeypatch)
    response = await _press(console, _action(await _board(console), "goal-session"))
    assert response.status == 200, await response.text()
    brief = sessions.started[0]["brief"]
    assert '{"title": "Run a marathon", "done_when": "Finish one"}' in brief
    assert "Goals note" not in brief


async def test_spawn_from_a_goal_session_is_refused(api, bot, db_path) -> None:
    _, client, _ = api
    await goal_session.mark(SettingsRepository(db_path), PARENT)
    resp = await client.post("/api/spawn", json={"prompt": "x", "parent_thread_id": PARENT})
    assert resp.status == 409
    assert "goal session" in (await resp.json())["error"]
    bot.cogs["ClaudeChatCog"].spawn_session.assert_not_awaited()


async def test_system_prompt_swaps_the_working_sections(db_path) -> None:
    settings = SettingsRepository(db_path)
    await ParentModeSettings(settings).set_default(True)
    runner = MagicMock(working_dir="/w", api_port=1)
    config = RunConfig(
        surface=MagicMock(thread_key=PARENT, frontend="console"),
        runner=runner,
        prompt="hi",
        backend_settings=MagicMock(repo=settings),
    )
    before = await _build_system_context(config) or ""
    assert "## Parent mode" in before and "## Goal session" not in before
    assert "ccdb-ask" in before

    await goal_session.mark(settings, PARENT)
    after = await _build_system_context(config) or ""
    assert "## Parent mode" not in after and "ccdb-ask" not in after
    # Last, so it settles what the general sections say; the same text on every turn.
    assert after.endswith(goal_session.build_section())
    assert after == await _build_system_context(config)


async def test_ending_a_session_starts_no_follow_up(db_path, monkeypatch) -> None:
    monkeypatch.setenv("CCDB_COMPLETION_FOLLOWUP", "1")
    settings = SettingsRepository(db_path)
    await goal_session.mark(settings, PARENT)
    followup = CompletionFollowup.__new__(CompletionFollowup)
    followup._host, followup._sessions, followup._repo = MagicMock(), MagicMock(), settings
    gather = AsyncMock()
    assert await followup.start(PARENT, gather) == {"status": "skipped", "reason": "goal session"}
    gather.assert_not_awaited()


def test_a_session_counts_neither_for_nor_against_the_goals() -> None:
    now = datetime(2026, 12, 26, tzinfo=UTC)
    stamp = "2026-12-25T00:00:00+00:00"
    items = [
        {"id": "a", "tags": ["goal:g"], "created_at": stamp, "last_activity_at": stamp},
        {
            "id": "s",
            "tags": [goal_session.TAG, "goal:none"],
            "created_at": stamp,
            "last_activity_at": stamp,
        },
    ]
    goals = [{"id": "g", "projects": [], "contexts": []}]
    placed = gl.assign(items, goals, {})
    assert gl.focus_rate(items, placed, now)["7"]["percent"] == 100
    assert gl.activity(items, goals, {}, now)["unplaced"] == 0


def test_the_open_session_used_last_is_resumed() -> None:
    tags = [goal_session.TAG]
    items = [
        {"id": "t1", "thread_id": "1", "tags": tags, "last_activity_at": "2026-12-01"},
        {"id": "t2", "thread_id": "2", "tags": tags, "last_activity_at": "2026-12-20"},
        {"id": "t3", "thread_id": "3", "tags": tags, "bucket": "done", "last_activity_at": "2027"},
        {"id": "t4", "thread_id": "4", "tags": [], "last_activity_at": "2027"},
    ]
    assert goal_session_start.latest(items)["id"] == "t2"
    assert goal_session_start.latest(items[2:]) is None


async def test_a_question_in_the_text_is_not_nudged_into_a_card(db_path) -> None:
    settings = SettingsRepository(db_path)
    config = RunConfig(
        surface=MagicMock(thread_key=PARENT, frontend="console", send_notice=AsyncMock()),
        runner=MagicMock(working_dir="/w", api_port=1),
        prompt="hi",
        backend_settings=MagicMock(repo=settings),
    )

    async def nudge() -> str | None:
        return await _get_question_nudge_prompt(
            config, session_id="s", final_text="Which goal is on your mind?", final_error=None
        )

    assert await nudge() is not None
    await goal_session.mark(settings, PARENT)
    assert await nudge() is None
