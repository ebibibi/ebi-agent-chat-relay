"""Done in the Console starts the post-completion note update (ADR-0044), end to end."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord.console import completion_followup as cf
from claude_discord.console.work_repo import STATE_DONE
from claude_discord.console.workspace import Workspace
from tests.test_completion_followup import MemoryRepo
from tests.test_console_conversations import WRITE, _settle
from tests.test_console_conversations import env as conversation_env
from tests.test_console_workspace import notes as workspace_notes

env = conversation_env
notes = workspace_notes


@pytest.fixture
def followup_on(env, notes, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(cf.ENV_FORCE, raising=False)
    env.console.workspace = Workspace(notes)
    repo = MemoryRepo()
    repo.values[cf.SETTING_KEY] = "on"
    env.console.api.components.backend_settings = SimpleNamespace(
        repo=repo,
        current_backend=AsyncMock(return_value="claude"),
        current_model=AsyncMock(return_value=None),
        current_effort=AsyncMock(return_value=None),
    )
    sessions = env.host._session_repo
    env.console.api.session_repo = sessions
    env.host._settings.pin_thread = AsyncMock()
    original = env.host._run_session
    turns = iter(range(1, 1000))

    async def run(config):
        # The real runner stamps the session row and reports the turn's end.
        out = await original(config)
        record = sessions.records[config.surface.thread_key]
        record.last_used_at = f"2026-12-10 10:00:{next(turns):02d}"
        record.summary = "ship the website"
        if config.result_sink is not None:
            await config.result_sink(out, None)
        return out

    env.host._run_session = run
    return repo


async def _started_item(env) -> str:
    created = await env.client.post(
        "/console/api/items",
        headers=WRITE,
        json={"title": "Ship it", "workspace_path": "Work/Client/Website", "start": True},
    )
    item_id = (await created.json())["item"]["id"]
    await _settle(env.host)
    return item_id


async def _done(env, item_id: str) -> dict:
    response = await env.client.post(f"/console/api/items/{item_id}/done", json={}, headers=WRITE)
    assert response.status == 200
    return (await response.json())["workspace"]


async def test_done_starts_a_followup_that_closes_itself(env, followup_on) -> None:
    item_id = await _started_item(env)
    workspace = await _done(env, item_id)

    followup = workspace["followup"]
    assert followup["status"] == "started" and followup["mode"] == "fresh"
    # The judgement-based update replaces the string-matching mirror.
    assert "path" not in workspace
    assert env.console.workspace.entry("Work/Client/Website")["tasks"][0]["done"] is False

    await _settle(env.host)
    prompt = env.runs[-1].prompt
    assert "AUTOMATIC POST-COMPLETION NOTE UPDATE" in prompt
    assert "Work/Client/Website" in prompt and "ship the website" in prompt
    child = await env.console.work_repo.get(f"t{followup['thread_id']}")
    assert child is not None and child.state == STATE_DONE
    # The finished thread is still finished.
    source = await env.console.work_repo.get(item_id)
    assert source is not None and source.state == STATE_DONE


async def test_archived_workspace_binding_does_not_block_completion_followup(
    env, followup_on, notes, caplog
) -> None:
    item_id = await _started_item(env)
    project = notes / "02_Contexts/Work/Client/Website"
    archive = project.parent / "_archive"
    archive.mkdir()
    project.rename(archive / "Website")
    env.console.goal_routes = SimpleNamespace(
        brief=AsyncMock(return_value="[GOAL CONTEXT]\nKeep the goal context")
    )

    workspace = await _done(env, item_id)

    assert workspace["followup"]["status"] == "started"
    await _settle(env.host)
    assert "AUTOMATIC POST-COMPLETION NOTE UPDATE" in env.runs[-1].prompt
    assert "Keep the goal context" in env.runs[-1].prompt
    # The transcript may still quote an old brief; newly gathered context omits it.
    assert await env.console._workspace_brief(item_id) == ("[GOAL CONTEXT]\nKeep the goal context")
    assert "Workspace brief unavailable" in caplog.text
    source = await env.console.work_repo.get(item_id)
    assert source is not None and source.state == STATE_DONE


async def test_reopen_and_done_without_new_turns_uses_the_mirror(env, followup_on) -> None:
    item_id = await _started_item(env)
    await _done(env, item_id)
    await _settle(env.host)
    runs = len(env.runs)
    await env.client.post(f"/console/api/items/{item_id}/reopen", json={}, headers=WRITE)

    workspace = await _done(env, item_id)
    assert workspace["followup"] == {"status": "skipped", "reason": "no new turns"}
    assert workspace["path"] == "Work/Client/Website"
    await _settle(env.host)
    assert len(env.runs) == runs


async def test_off_keeps_the_old_behaviour(env, followup_on) -> None:
    followup_on.values[cf.SETTING_KEY] = "off"
    item_id = await _started_item(env)
    workspace = await _done(env, item_id)
    assert "followup" not in workspace and workspace["path"] == "Work/Client/Website"


async def test_open_session_files_a_fork_under_its_parent_and_reports_the_end(env) -> None:
    from unittest.mock import MagicMock

    from claude_discord.conversation_reach import ResumeSession
    from claude_discord.thread_marker import family_code

    parent = await env.conversations.create(4242, "✅ Ship it")
    lineage = MagicMock()
    lineage.record = AsyncMock()
    ended: list[tuple] = []

    async def sink(result, error) -> None:
        ended.append((result, error))

    original = env.host._run_session

    async def run(config):
        out = await original(config)
        await config.result_sink(out, None)
        return out

    env.host._run_session = run
    env.host._session_repo.save = AsyncMock()
    key, _ = await env.host.open_session(
        near=parent.thread_key,
        title="📝 Notes: Ship it",
        prompt="update the notes",
        resume=ResumeSession(session_id="s0", origin="console", fork=True),
        parent_thread_id=parent.thread_key,
        lineage_repo=lineage,
        result_sink=sink,
    )
    await _settle(env.host)
    lineage.record.assert_awaited_once_with(key, 4242, family_code(4242))
    renamed = await env.conversations.get(4242)
    assert renamed is not None and renamed.name.startswith("✅ ")
    assert len(ended) == 1 and ended[0][1] is None
