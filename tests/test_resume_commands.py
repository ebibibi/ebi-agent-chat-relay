"""/fork, /resume, /resume-info and /sync-* on the Console and Teams (#1870, ADR-0040)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from claude_discord.commands import CONSOLE, TEAMS, CommandContext, default_registry
from claude_discord.conversation_reach import ResumeSession, SessionOpener
from claude_discord.database.settings_repo import SettingsRepository
from tests.parity_rigs import ParityRig, build_rig

SESSION = "11111111-2222-3333-4444-555555555555"
CLI_SESSION = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


@pytest.fixture(params=["console", "teams"])
async def rig(request: pytest.FixtureRequest, tmp_path: Path) -> ParityRig:
    rig = await build_rig(request.param, tmp_path)
    # A fresh runner per turn (as BackendFactory.build gives), noting whether it forked.
    forks: list[bool] = []

    def build(**_: Any) -> Any:
        return SimpleNamespace(command="claude", working_dir="/work", fork_session=False)

    original = rig.record_run

    async def record_run(config: Any) -> str | None:
        forks.append(config.runner.fork_session is True)
        return await original(config)

    rig.host._factory = SimpleNamespace(build=build, codex_command="codex")  # type: ignore[attr-defined]
    rig.host._run_session = record_run  # type: ignore[attr-defined]
    rig.forks = forks  # type: ignore[attr-defined]
    rig.settings_repo = SettingsRepository(rig.db_path)  # type: ignore[attr-defined]
    return rig


async def _command(rig: ParityRig, key: int | None, text: str) -> Any:
    """Type *text* in conversation *key* through the frontend's own command path."""
    frontend = CONSOLE if rig.name == "console" else TEAMS
    ctx = CommandContext(
        frontend=frontend,
        thread_key=key,
        authorized=True,
        services=SimpleNamespace(
            session_repo=rig.sessions,
            backend_settings=rig.host._settings,  # type: ignore[attr-defined]
            settings_repo=rig.settings_repo,  # type: ignore[attr-defined]
        ),
        extras={"session_host": rig.host},  # type: ignore[attr-defined]
    )
    reply = await default_registry().dispatch(text, ctx)
    await rig.drain()
    assert reply is not None
    return reply


async def _with_session(rig: ParityRig, summary: str = "fix the login bug") -> int:
    key = await rig.open_conversation()
    await rig.sessions.save(
        thread_id=key, session_id=SESSION, working_dir="/repo", summary=summary, backend="claude"
    )
    return key


def _new_keys(rig: ParityRig, *known: int) -> list[int]:
    return [t.thread_key for t in rig.turns if t.thread_key not in known]


def test_both_hosts_open_sessions() -> None:
    from claude_discord.console.host import ConsoleSessionHost
    from claude_discord.teams_integration import TeamsSessionHost

    for host in (ConsoleSessionHost, TeamsSessionHost):
        assert callable(host.open_session)
    assert isinstance(SimpleNamespace(open_session=lambda **_: None), SessionOpener)


class TestFork:
    async def test_a_fork_branches_the_session_once_and_leaves_the_source(
        self, rig: ParityRig
    ) -> None:
        source = await _with_session(rig)
        reply = await _command(rig, source, "/fork")

        assert reply.ok, reply.text
        assert "Forked" in reply.text
        [fork] = _new_keys(rig, source)
        [turn] = rig.turns
        assert turn.session_id == SESSION
        assert rig.forks == [True]  # type: ignore[attr-defined]
        record = await rig.sessions.get(fork)
        assert record is not None and record.working_dir == "/repo"
        # The source conversation keeps its session; it did not run a turn.
        source_record = await rig.sessions.get(source)
        assert source_record is not None and source_record.session_id == SESSION

        await rig.reply(fork, "and now?")
        await rig.drain()
        assert rig.forks == [True, False]  # type: ignore[attr-defined]

    async def test_the_fork_keeps_the_source_ai(self, rig: ParityRig) -> None:
        source = await _with_session(rig)
        await _command(rig, source, "/fork")
        [fork] = _new_keys(rig, source)
        rig.host._settings.pin_thread.assert_awaited_with(fork, "claude", None, None, None)  # type: ignore[attr-defined]

    async def test_no_session_yet(self, rig: ParityRig) -> None:
        key = await rig.open_conversation()
        reply = await _command(rig, key, "/fork")
        assert not reply.ok and "No session" in reply.text
        assert rig.turns == []


class TestResume:
    async def test_without_arguments_it_lists(self, rig: ParityRig) -> None:
        await _with_session(rig)
        reply = await _command(rig, None if rig.name == "console" else 1, "/resume")
        assert reply.ok and SESSION[:8] in reply.text and "fix the login bug" in reply.text

    @pytest.mark.parametrize("ref", [SESSION, SESSION[:8], "login"])
    async def test_an_id_a_prefix_or_words_open_it(self, rig: ParityRig, ref: str) -> None:
        source = await _with_session(rig)
        reply = await _command(rig, source, f"/resume {ref}")

        assert reply.ok, reply.text
        assert "Resumed" in reply.text
        [turn] = rig.turns
        assert turn.thread_key != source and turn.session_id == SESSION
        assert rig.forks == [False]  # type: ignore[attr-defined]

    async def test_several_matches_are_listed_not_opened(self, rig: ParityRig) -> None:
        a = await rig.open_conversation("a")
        b = await rig.open_conversation("b")
        await rig.sessions.save(thread_id=a, session_id=SESSION, summary="login one")
        await rig.sessions.save(thread_id=b, session_id=CLI_SESSION, summary="login two")
        reply = await _command(rig, a, "/resume login")
        assert reply.ok and "2 sessions match" in reply.text
        assert rig.turns == []

    async def test_nothing_matches(self, rig: ParityRig) -> None:
        key = await _with_session(rig)
        reply = await _command(rig, key, "/resume deadbeef")
        assert not reply.ok
        assert rig.turns == []

    async def test_resume_info(self, rig: ParityRig) -> None:
        key = await _with_session(rig)
        reply = await _command(rig, key, "/resume-info")
        assert reply.ok and f"claude --resume {SESSION}" in reply.text and "/repo" in reply.text


def _write_cli_session(root: Path, session_id: str, text: str) -> None:
    project = root / "-home-me-repo"
    project.mkdir(parents=True, exist_ok=True)
    lines = [
        {
            "type": "user",
            "cwd": "/home/me/repo",
            "timestamp": "2026-12-09T10:00:00Z",
            "message": {"content": text},
        },
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "On it."}]}},
    ]
    path = project / f"{session_id}.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines))
    now = time.time()
    os.utime(path, (now, now))


class TestSync:
    async def test_cli_sessions_open_here_and_resume_on_reply(
        self, rig: ParityRig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cli_root = tmp_path / "projects"
        _write_cli_session(cli_root, CLI_SESSION, "refactor the parser")
        monkeypatch.setenv("CLI_SESSIONS_PATH", str(cli_root))
        here = await rig.open_conversation()

        reply = await _command(rig, here, "/sync-sessions")
        assert reply.ok, reply.text
        assert "imported 1" in reply.text
        assert rig.turns == []  # imported, not started

        record = await rig.sessions.get_by_session_id(CLI_SESSION)
        assert record is not None and record.origin == "cli"
        assert record.working_dir == "/home/me/repo"
        shown = "\n".join(await rig.visible_text(record.thread_id))
        assert "refactor the parser" in shown and "On it." in shown

        again = await _command(rig, here, "/sync-sessions")
        assert "imported 0, already synced 1" in again.text

        await rig.reply(record.thread_id, "carry on")
        await rig.drain()
        [turn] = rig.turns
        assert turn.thread_key == record.thread_id and turn.session_id == CLI_SESSION

    async def test_without_a_path_it_says_so(
        self, rig: ParityRig, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("CLI_SESSIONS_PATH", raising=False)
        reply = await _command(rig, await rig.open_conversation(), "/sync-sessions")
        assert not reply.ok and "CLI_SESSIONS_PATH" in reply.text

    async def test_settings_show_and_change(self, rig: ParityRig) -> None:
        key = await rig.open_conversation()
        shown = await _command(rig, key, "/sync-settings")
        assert shown.ok and "24h" in shown.text and "**10**" in shown.text

        changed = await _command(rig, key, "/sync-settings since_hours=0 min-results=3")
        assert changed.ok and "updated" in changed.text
        assert "no time filter" in changed.text and "**3**" in changed.text

        bad = await _command(rig, key, "/sync-settings since_hours=soon")
        assert not bad.ok and "Usage" in bad.text


class TestPrivileges:
    @pytest.mark.parametrize("name", ["resume", "sync-sessions", "sync-settings"])
    def test_operator_commands_are_privileged(self, name: str) -> None:
        spec = default_registry().get(name)
        assert spec is not None and spec.privileged

    @pytest.mark.parametrize("name", ["fork", "resume-info"])
    def test_conversation_commands_need_one(self, name: str) -> None:
        spec = default_registry().get(name)
        assert spec is not None and spec.needs_conversation and not spec.privileged


async def test_teams_types_fork_as_text(tmp_path: Path) -> None:
    rig = await build_rig("teams", tmp_path)
    source = await _with_session(rig)
    await rig.reply(source, "/fork")
    await rig.drain()
    [turn] = rig.turns
    assert turn.thread_key != source and turn.session_id == SESSION
    assert any("Forked" in text for text in await rig.visible_text(source))


async def test_teams_personal_chat_cannot_open_one(tmp_path: Path) -> None:
    rig = await build_rig("teams", tmp_path)
    key = await rig.ledger.register("teams", "a:personal-chat")  # type: ignore[attr-defined]
    with pytest.raises(LookupError, match="personal chat"):
        await rig.host.open_session(  # type: ignore[attr-defined]
            near=key,
            title="t",
            prompt="p",
            resume=ResumeSession(session_id=SESSION, origin="teams"),
        )
