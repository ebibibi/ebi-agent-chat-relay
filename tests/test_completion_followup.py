"""Post-completion note update: a follow-up conversation after Done (ADR-0043)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console import completion_followup as cf
from claude_discord.console.completion_followup import (
    CompletionFollowup,
    FollowupContext,
    build_prompt,
    can_fork,
)
from claude_discord.console.completion_followup_routes import CompletionFollowupRoutes
from claude_discord.thread_marker import (
    mark_done_thread_name,
    mark_parent_thread_name,
    thread_outcome,
)
from claude_discord.turn_ai import TurnAI

SESSION = "11111111-2222-3333-4444-555555555555"


class MemoryRepo:
    """The settings table, in memory."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def get(self, key: str, *, default: str | None = None) -> str | None:
        return self.values.get(key, default)

    async def set(self, key: str, value: str) -> None:
        self.values[key] = value

    async def delete(self, key: str) -> bool:
        return self.values.pop(key, None) is not None


def _record(last_used: str = "2026-12-10 10:00:00", backend: str = "claude") -> Any:
    return SimpleNamespace(
        session_id=SESSION,
        last_used_at=last_used,
        backend=backend,
        working_dir="/repo",
        summary="fix the login bug",
    )


class FakeHost:
    def __init__(self) -> None:
        self.opened: list[dict[str, Any]] = []
        self.spawned: list[dict[str, Any]] = []
        self.sinks: list[Any] = []
        self.next_key = 900

    async def open_session(self, **kwargs: Any) -> tuple[int, str]:
        self.opened.append(kwargs)
        self.sinks.append(kwargs["result_sink"])
        self.next_key += 1
        return self.next_key, kwargs["title"]

    async def spawn(self, **kwargs: Any) -> int:
        self.spawned.append(kwargs)
        self.sinks.append(kwargs["result_sink"])
        self.next_key += 1
        return self.next_key


@pytest.fixture(autouse=True)
def _no_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(cf.ENV_FORCE, raising=False)


@pytest.fixture
def transcript(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A Claude transcript for SESSION in the ambient home."""
    path = tmp_path / "projects" / "-repo" / f"{SESSION}.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("{}\n")
    monkeypatch.setattr(cf, "ambient_home", lambda _kind: tmp_path)
    return path


def _rig(record: Any = None) -> tuple[CompletionFollowup, MemoryRepo, FakeHost, AsyncMock, Any]:
    repo = MemoryRepo()
    repo.values[cf.SETTING_KEY] = "on"
    settings = SimpleNamespace(
        repo=repo,
        current_backend=AsyncMock(return_value="claude"),
        current_model=AsyncMock(return_value="claude-opus-5-5"),
        current_effort=AsyncMock(return_value="high"),
    )
    sessions = SimpleNamespace(get=AsyncMock(return_value=record or _record()))
    host = FakeHost()
    complete = AsyncMock()
    lineage = MagicMock()
    followup = CompletionFollowup(
        settings=settings,
        session_repo=sessions,
        host=host,
        lineage_repo=lineage,
        complete=complete,
        session_home=AsyncMock(return_value=None),
    )
    return followup, repo, host, complete, sessions


def _ctx(path: str | None = "02_Contexts/work/projects/login") -> FollowupContext:
    return FollowupContext(thread_id=42, title="Fix login", workspace_path=path)


async def _gather() -> FollowupContext:
    return _ctx()


class TestSwitch:
    async def test_off_by_default(self) -> None:
        assert await cf.active(MemoryRepo()) is False
        assert await cf.active(None) is False

    async def test_console_choice(self) -> None:
        repo = MemoryRepo()
        await repo.set(cf.SETTING_KEY, "on")
        assert await cf.active(repo) is True

    async def test_environment_wins(self, monkeypatch: pytest.MonkeyPatch) -> None:
        repo = MemoryRepo()
        await repo.set(cf.SETTING_KEY, "on")
        monkeypatch.setenv(cf.ENV_FORCE, "0")
        assert await cf.active(repo) is False
        monkeypatch.setenv(cf.ENV_FORCE, "1")
        state = await cf.status(MemoryRepo())
        assert state["enabled"] is True and state["forced"] is True

    async def test_a_broken_stored_ai_is_ignored(self) -> None:
        repo = MemoryRepo()
        await repo.set(cf.AI_KEY, "{not json")
        assert await cf.chosen_ai(repo) is None
        await repo.set(cf.AI_KEY, json.dumps({"backend": "nope"}))
        assert await cf.chosen_ai(repo) is None


class TestPrompt:
    def test_fork_prompt_names_the_binding_and_the_rules(self) -> None:
        text = build_prompt(_ctx(), fork=True, today="2026-12-10")
        assert "fork of that conversation" in text
        assert "02_Contexts/work/projects/login" in text
        assert "最終更新:" in text and "2026-12-10" in text
        assert "No pull requests" in text
        assert "relay closes it" in text
        # A fork already has the conversation; it is not pasted again.
        assert "The finished conversation" not in text

    def test_fresh_prompt_carries_the_material(self) -> None:
        ctx = FollowupContext(
            thread_id=42,
            title="Fix login",
            workspace_path=None,
            brief="[WORKSPACE] read AGENTS.md",
            summary="fixed the login bug",
            notes=("02_Contexts/work/projects/login/status.md",),
            tail=(("agent", "x" * 5000), ("human", "thanks")),
        )
        text = build_prompt(ctx, fork=False, today="2026-12-10")
        assert "fixed the login bug" in text
        assert "02_Contexts/work/projects/login/status.md" in text
        assert "thanks" in text
        assert "x" * 1600 not in text  # long messages are cut
        assert "not bound" in text and "change nothing" in text
        assert text.endswith("[WORKSPACE] read AGENTS.md")


class TestCanFork:
    def test_claude_with_a_transcript(self, transcript: Path) -> None:
        assert can_fork(_record(), TurnAI("claude"), None) is True

    def test_no_transcript(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(cf, "ambient_home", lambda _kind: tmp_path)
        assert can_fork(_record(), TurnAI("claude"), None) is False

    def test_codex_never_forks(self, transcript: Path) -> None:
        # Resuming would continue the finished thread's own session.
        assert can_fork(_record(backend="codex"), TurnAI("codex"), None) is False

    def test_another_backend_cannot_resume(self, transcript: Path) -> None:
        assert can_fork(_record(), TurnAI("codex"), None) is False


class TestStart:
    async def test_forks_on_the_source_ai_and_files_it_under_the_thread(
        self, transcript: Path
    ) -> None:
        followup, repo, host, _, _ = _rig()
        result = await followup.start(42, _gather)

        assert result == {"status": "started", "thread_id": "901", "mode": "fork"}
        [opened] = host.opened
        assert opened["resume"].fork is True and opened["resume"].session_id == SESSION
        assert opened["resume"].working_dir == "/repo"
        assert opened["ai"] == TurnAI("claude", "claude-opus-5-5", "high")
        assert opened["parent_thread_id"] == 42
        assert "Notes: Fix login" in opened["title"]
        assert repo.values[f"{cf.OF_PREFIX}901"] == "42"
        assert await followup.is_followup(901)

    async def test_falls_back_to_a_fresh_conversation(self) -> None:
        followup, _, host, _, _ = _rig(_record(backend="codex"))
        result = await followup.start(42, _gather)
        assert result is not None and result["mode"] == "fresh"
        [spawned] = host.spawned
        assert spawned["parent_thread_id"] == 42
        assert "The finished conversation" in spawned["prompt"]

    async def test_a_pinned_ai_is_used(self, transcript: Path) -> None:
        followup, repo, host, _, _ = _rig()
        await repo.set(cf.AI_KEY, json.dumps({"backend": "claude", "model": "claude-haiku-5-5"}))
        await followup.start(42, _gather)
        assert host.opened[0]["ai"].model == "claude-haiku-5-5"

    async def test_off_does_nothing(self) -> None:
        followup, repo, host, _, _ = _rig()
        repo.values[cf.SETTING_KEY] = "off"
        assert await followup.start(42, _gather) is None
        assert host.opened == host.spawned == []

    async def test_the_same_completion_twice_starts_one(self, transcript: Path) -> None:
        followup, _, host, _, _ = _rig()
        first, second = await asyncio.gather(
            followup.start(42, _gather), followup.start(42, _gather)
        )
        assert sorted([first["status"], second["status"]]) == ["skipped", "started"]  # type: ignore[index]
        assert len(host.opened) == 1

    async def test_reopen_and_done_again_runs_only_after_new_turns(self, transcript: Path) -> None:
        followup, _, host, _, sessions = _rig()
        await followup.start(42, _gather)
        assert await followup.start(42, _gather) == {
            "status": "skipped",
            "reason": "no new turns",
        }
        sessions.get.return_value = _record(last_used="2026-12-10 11:00:00")
        result = await followup.start(42, _gather)
        assert result is not None and result["status"] == "started"
        assert len(host.opened) == 2

    async def test_finishing_a_followup_starts_nothing(self, transcript: Path) -> None:
        followup, _, host, _, _ = _rig()
        await followup.start(42, _gather)
        assert await followup.start(901, _gather) == {"status": "skipped", "reason": "follow-up"}
        assert len(host.opened) == 1

    async def test_no_session_no_followup(self) -> None:
        followup, _, host, _, sessions = _rig()
        sessions.get.return_value = None
        assert await followup.start(42, _gather) == {"status": "skipped", "reason": "no session"}

    async def test_a_failed_start_can_be_retried(self, transcript: Path) -> None:
        followup, repo, host, _, _ = _rig()
        host.open_session = AsyncMock(side_effect=RuntimeError("boom"))  # type: ignore[method-assign]
        with pytest.raises(RuntimeError):
            await followup.start(42, _gather)
        assert f"{cf.RAN_PREFIX}42" not in repo.values

    async def test_it_closes_itself_after_a_good_turn_only(self, transcript: Path) -> None:
        followup, _, host, complete, _ = _rig()
        await followup.start(42, _gather)
        await host.sinks[0](None, "Console turn failed")
        complete.assert_not_awaited()
        await host.sinks[0]("done", None)
        complete.assert_awaited_once_with(901)


def test_a_finished_parent_stays_finished_when_it_gains_a_child() -> None:
    name = mark_parent_thread_name(mark_done_thread_name("Fix login"), 123456789)
    assert thread_outcome(name) == "done"
    assert mark_parent_thread_name(name, 123456789) == name


class TestRoutes:
    async def _client(self, repo: Any) -> TestClient:
        settings = SimpleNamespace(repo=repo, current_backend=AsyncMock(return_value="claude"))
        app = web.Application()
        CompletionFollowupRoutes(lambda: settings, lambda _r: "tester").register(app.router, "/api")
        client = TestClient(TestServer(app))
        await client.start_server()
        return client

    @pytest.fixture(autouse=True)
    def _models(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import claude_discord.console.completion_followup_routes as routes

        async def models(backend: str) -> list[dict[str, str]]:
            return [{"value": f"{backend}-model", "label": "m"}]

        monkeypatch.setattr(routes, "model_choices", models)

    async def test_read_and_switch(self) -> None:
        repo = MemoryRepo()
        client = await self._client(repo)
        try:
            body = await (await client.get("/api/defaults/completion-followup")).json()
            assert body["enabled"] is False and body["ai"] is None
            assert "claude" in body["backends"] and body["models"][0]["value"] == "claude-model"
            resp = await client.post("/api/defaults/completion-followup", json={"enabled": True})
            assert resp.status == 200 and (await resp.json())["enabled"] is True
            assert repo.values[cf.SETTING_KEY] == "on"
        finally:
            await client.close()

    async def test_ai_is_validated_and_can_be_cleared(self) -> None:
        repo = MemoryRepo()
        client = await self._client(repo)
        try:
            bad = await client.post(
                "/api/defaults/completion-followup", json={"ai": {"backend": "rm -rf"}}
            )
            assert bad.status == 400
            ok = await client.post(
                "/api/defaults/completion-followup",
                json={"ai": {"backend": "claude", "model": "claude-haiku-5-5"}},
            )
            assert (await ok.json())["ai"]["model"] == "claude-haiku-5-5"
            cleared = await client.post("/api/defaults/completion-followup", json={"ai": None})
            assert (await cleared.json())["ai"] is None and cf.AI_KEY not in repo.values
        finally:
            await client.close()

    async def test_forced_by_the_environment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(cf.ENV_FORCE, "1")
        client = await self._client(MemoryRepo())
        try:
            resp = await client.post("/api/defaults/completion-followup", json={"enabled": False})
            assert resp.status == 409
            empty = await client.post("/api/defaults/completion-followup", json={})
            assert empty.status == 400
        finally:
            await client.close()
