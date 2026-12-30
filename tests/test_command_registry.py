"""One command registry for Discord, the Console and Teams (#1845, ADR-0040)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from claude_discord import live_runs
from claude_discord.cogs.registry_commands import RegistryCommandCog
from claude_discord.commands import (
    CONSOLE,
    DISCORD,
    TEAMS,
    CommandContext,
    CommandRegistry,
    CommandReply,
    CommandSpec,
    default_registry,
    parse,
)
from claude_discord.commands import conversation as conversation_commands
from claude_discord.teams_integration import TeamsSessionHost, parse_teams_user_ids
from claude_teams.activity import parse_activity


async def _echo(ctx: CommandContext, args: str) -> CommandReply:
    return CommandReply(f"{ctx.frontend}:{args}")


def _ctx(frontend: str = CONSOLE, *, key: int | None = 7, authorized: bool = True, **services):
    return CommandContext(
        frontend=frontend,
        thread_key=key,
        authorized=authorized,
        services=SimpleNamespace(**services),
        actor_id="u1",
    )


class TestParse:
    def test_a_command_and_its_arguments(self) -> None:
        assert parse("/model  opus ") == ("model", "opus")
        assert parse("/Help") == ("help", "")

    @pytest.mark.parametrize("text", ["", "hello", "/tmp/build.log is missing", "/ x"])
    def test_ordinary_text_is_not_a_command(self, text: str) -> None:
        assert parse(text) is None


class TestRegistry:
    def test_duplicate_names_are_rejected(self) -> None:
        spec = CommandSpec("x", "X", _echo, capability="help")
        with pytest.raises(ValueError, match="already registered"):
            CommandRegistry([spec, spec])

    async def test_only_names_offered_on_the_frontend_dispatch(self) -> None:
        registry = CommandRegistry(
            [CommandSpec("x", "X", _echo, capability="help", frontends=frozenset({TEAMS}))]
        )
        assert await registry.dispatch("/x hi", _ctx(TEAMS)) == CommandReply("teams:hi")
        assert await registry.dispatch("/x hi", _ctx(CONSOLE)) is None
        assert await registry.dispatch("/unknown", _ctx(TEAMS)) is None

    async def test_privileged_commands_refuse_an_unauthorized_person(self) -> None:
        registry = CommandRegistry([CommandSpec("x", "X", _echo, capability="h", privileged=True)])
        reply = await registry.dispatch("/x", _ctx(authorized=False))
        assert reply is not None and not reply.ok and "permission" in reply.text

    async def test_conversation_commands_need_a_conversation(self) -> None:
        spec = CommandSpec("x", "X", _echo, capability="h", needs_conversation=True)
        reply = await CommandRegistry([spec]).dispatch("/x", _ctx(key=None))
        assert reply is not None and not reply.ok

    async def test_unavailable_commands_are_hidden_and_refused(self) -> None:
        spec = CommandSpec("x", "X", _echo, capability="h", available=lambda _ctx: False)
        registry = CommandRegistry([spec])
        assert registry.for_frontend(CONSOLE, _ctx()) == []
        reply = await registry.dispatch("/x", _ctx())
        assert reply is not None and not reply.ok

    async def test_a_failing_handler_answers_instead_of_raising(self) -> None:
        async def boom(_ctx: CommandContext, _args: str) -> CommandReply:
            raise RuntimeError("nope")

        reply = await CommandRegistry([CommandSpec("x", "X", boom, capability="h")]).dispatch(
            "/x", _ctx()
        )
        assert reply is not None and not reply.ok and "failed" in reply.text

    def test_the_default_registry_closes_the_discord_only_commands(self) -> None:
        registry = default_registry()
        for name in ("clear", "rewind", "goal", "sandbox", "ask", "engine-status", "attention"):
            spec = registry.get(name)
            assert spec is not None and spec.offered_on(CONSOLE) and spec.offered_on(TEAMS)
        assert [s.name for s in registry.for_frontend(DISCORD)] == [
            "anonymize",
            "connection",
        ]

    def test_commands_that_change_how_the_agent_runs_are_privileged(self) -> None:
        registry = default_registry()
        for name in (
            "anonymize",
            "backend",
            "model",
            "effort",
            "connection",
            "sandbox",
            "skill",
            "ask",
            "sessions",
        ):
            spec = registry.get(name)
            assert spec is not None and spec.privileged, name


class _Runner:
    def __init__(self) -> None:
        self.interrupted = False
        self.killed = False

    async def interrupt(self) -> None:
        self.interrupted = True

    async def kill(self) -> None:
        self.killed = True


class TestConversationCommands:
    async def test_stop_interrupts_the_live_turn(self) -> None:
        runner = _Runner()
        run = live_runs.LiveRun(runner=runner)
        live_runs.register(7, run)
        try:
            reply = await default_registry().dispatch("/stop", _ctx())
        finally:
            live_runs.unregister(7, run)
        assert reply is not None and reply.ok and runner.interrupted

    async def test_stop_with_nothing_running_says_so(self) -> None:
        reply = await default_registry().dispatch("/stop", _ctx())
        assert reply is not None and not reply.ok

    async def test_clear_kills_the_turn_and_forgets_the_session(self) -> None:
        runner = _Runner()
        run = live_runs.LiveRun(runner=runner)
        repo = SimpleNamespace(delete=AsyncMock(return_value=True))
        live_runs.register(7, run)
        try:
            reply = await default_registry().dispatch("/clear", _ctx(session_repo=repo))
        finally:
            live_runs.unregister(7, run)
        assert reply is not None and reply.ok and runner.killed
        repo.delete.assert_awaited_once_with(7)

    async def test_goal_becomes_the_next_turn_for_claude_only(self) -> None:
        record = SimpleNamespace(backend="claude")
        repo = SimpleNamespace(get=AsyncMock(return_value=record))
        reply = await default_registry().dispatch("/goal tests pass", _ctx(session_repo=repo))
        assert reply is not None and reply.prompt == "/goal tests pass"

        record.backend = "codex"
        reply = await default_registry().dispatch("/goal tests pass", _ctx(session_repo=repo))
        assert reply is not None and not reply.ok and reply.prompt is None

    async def test_context_reports_the_recorded_usage(self) -> None:
        record = SimpleNamespace(context_window=200_000, context_used=50_000)
        repo = SimpleNamespace(get=AsyncMock(return_value=record))
        reply = await default_registry().dispatch("/context", _ctx(TEAMS, session_repo=repo))
        assert reply is not None and "25%" in reply.text

    async def test_rewind_lists_then_truncates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        jsonl = tmp_path / "s.jsonl"
        lines = [
            {"type": "user", "message": {"content": "first question"}},
            {"type": "assistant", "message": {"content": "answer"}},
            {"type": "user", "message": {"content": "second question"}},
            {"type": "assistant", "message": {"content": "answer"}},
        ]
        jsonl.write_text("".join(json.dumps(line) + "\n" for line in lines))
        monkeypatch.setattr(conversation_commands, "find_session_jsonl", lambda *_: jsonl)
        record = SimpleNamespace(session_id="s", working_dir=None, backend="claude")
        repo = SimpleNamespace(get=AsyncMock(return_value=record))
        registry = default_registry()

        listed = await registry.dispatch("/rewind", _ctx(session_repo=repo))
        assert listed is not None and "2. second question" in listed.text

        bad = await registry.dispatch("/rewind 9", _ctx(session_repo=repo))
        assert bad is not None and not bad.ok
        assert len(jsonl.read_text().splitlines()) == 4

        done = await registry.dispatch("/rewind 2", _ctx(session_repo=repo))
        assert done is not None and done.ok
        assert len(jsonl.read_text().splitlines()) == 2

    async def test_rewind_refuses_other_backends(self) -> None:
        record = SimpleNamespace(session_id="s", working_dir=None, backend="codex")
        repo = SimpleNamespace(get=AsyncMock(return_value=record))
        reply = await default_registry().dispatch("/rewind", _ctx(session_repo=repo))
        assert reply is not None and not reply.ok and "codex" in reply.text


class TestSettingCommands:
    def _settings(self) -> SimpleNamespace:
        return SimpleNamespace(
            current_backend=AsyncMock(return_value="claude"),
            current_model=AsyncMock(return_value="opus"),
            set_model=AsyncMock(),
            codex_status_mode=AsyncMock(return_value="auto"),
            set_codex_status_mode=AsyncMock(),
        )

    async def test_model_without_an_argument_shows_the_current_one(self) -> None:
        settings = self._settings()
        reply = await default_registry().dispatch("/model", _ctx(backend_settings=settings))
        assert reply is not None and "`opus`" in reply.text
        settings.set_model.assert_not_awaited()

    async def test_model_sets_it_for_this_conversation(self) -> None:
        settings = self._settings()
        reply = await default_registry().dispatch("/model sonnet", _ctx(backend_settings=settings))
        assert reply is not None and reply.ok
        settings.set_model.assert_awaited_once_with("claude", "sonnet", thread_id=7)

    async def test_engine_status_global_and_validation(self) -> None:
        settings = self._settings()
        registry = default_registry()
        reply = await registry.dispatch("/engine-status on global", _ctx(backend_settings=settings))
        assert reply is not None and reply.ok
        settings.set_codex_status_mode.assert_awaited_once_with("on", thread_id=None)
        bad = await registry.dispatch("/engine-status loud", _ctx(backend_settings=settings))
        assert bad is not None and not bad.ok


# --- Teams ------------------------------------------------------------------


def _activity(text: str, *, sender: str = "user-1", aad: str | None = None) -> Any:
    sender_field: dict[str, str] = {"id": sender, "name": "User"}
    if aad:
        sender_field["aadObjectId"] = aad
    return parse_activity(
        {
            "type": "message",
            "id": "a1",
            "serviceUrl": "https://smba.trafficmanager.net/jp/",
            "conversation": {"id": "19:c", "conversationType": "personal"},
            "from": sender_field,
            "recipient": {"id": "bot-id"},
            "text": text,
            "channelData": {"tenant": {"id": "t"}},
        }
    )


def _teams_host(**kwargs: Any) -> tuple[TeamsSessionHost, SimpleNamespace, list[Any]]:
    surface = SimpleNamespace(thread_key=42, send_text=AsyncMock(return_value="m1"))
    frontend = SimpleNamespace(
        interactions=SimpleNamespace(resolve=MagicMock(return_value=True)),
        remember=MagicMock(),
        resolve_surface=AsyncMock(return_value=surface),
    )
    settings = SimpleNamespace(
        current_backend=AsyncMock(return_value="claude"),
        current_model=AsyncMock(return_value="sonnet"),
        current_effort=AsyncMock(return_value=None),
        set_backend=AsyncMock(),
        repo=None,
    )
    record = SimpleNamespace(session_id="s1", backend="claude", working_dir=None)
    runs: list[Any] = []

    async def run_session(config: Any) -> str:
        runs.append(config)
        return "s1"

    host = TeamsSessionHost(
        app_id="bot-id",
        frontend=frontend,
        ledger=SimpleNamespace(register=AsyncMock(return_value=42)),
        session_repo=SimpleNamespace(get=AsyncMock(return_value=record)),
        backend_factory=SimpleNamespace(
            build=MagicMock(return_value=SimpleNamespace(command="claude", working_dir="/w")),
            codex_command="codex",
        ),
        backend_settings=settings,
        run_session=run_session,
        **kwargs,
    )
    return host, SimpleNamespace(surface=surface, settings=settings), runs


class TestTeams:
    async def test_the_advertised_model_command_is_answered_not_sent_to_the_agent(self) -> None:
        host, deps, runs = _teams_host()
        await host.handle(_activity("/model"))
        assert runs == []
        deps.surface.send_text.assert_awaited_once()
        assert "sonnet" in deps.surface.send_text.await_args.args[0]

    async def test_ordinary_text_and_paths_still_reach_the_agent(self) -> None:
        host, _deps, runs = _teams_host()
        await host.handle(_activity("/tmp/build.log is missing"))
        assert [r.prompt for r in runs] == ["/tmp/build.log is missing"]

    async def test_goal_runs_as_the_next_turn(self) -> None:
        host, deps, runs = _teams_host()
        await host.handle(_activity("/goal ship it"))
        assert [r.prompt for r in runs] == ["/goal ship it"]
        deps.surface.send_text.assert_awaited_once()

    async def test_a_restricted_deployment_refuses_privileged_commands_without_a_list(
        self,
    ) -> None:
        host, deps, runs = _teams_host(operator_restricted=True)
        await host.handle(_activity("/backend codex"))
        deps.settings.set_backend.assert_not_awaited()
        assert "permission" in deps.surface.send_text.await_args.args[0]
        assert runs == []

    async def test_the_teams_allowlist_admits_by_teams_or_entra_id(self) -> None:
        host, deps, _runs = _teams_host(
            operator_restricted=True, allowed_user_ids=frozenset({"entra-1"})
        )
        await host.handle(_activity("/backend codex", sender="29:x", aad="entra-1"))
        deps.settings.set_backend.assert_awaited_once_with("codex", thread_id=42)

        deps.settings.set_backend.reset_mock()
        await host.handle(_activity("/backend codex", sender="29:other"))
        deps.settings.set_backend.assert_not_awaited()

    def test_an_open_deployment_stays_open(self) -> None:
        host, _deps, _runs = _teams_host()
        assert host.is_authorized("anyone")

    def test_allowlist_parsing(self) -> None:
        assert parse_teams_user_ids("") is None
        assert parse_teams_user_ids(" a, b ,") == frozenset({"a", "b"})


# --- Discord ----------------------------------------------------------------


class TestGeneratedDiscordCommands:
    def _cog(self, allowed: set[int] | None = None) -> tuple[RegistryCommandCog, SimpleNamespace]:
        settings = SimpleNamespace(
            current_backend=AsyncMock(return_value="codex"),
            chosen_connection=AsyncMock(return_value=None),
        )
        bot = MagicMock()
        cog = RegistryCommandCog(
            bot,
            registry=default_registry(),
            services=SimpleNamespace(backend_settings=settings),
            allowed_user_ids=allowed,
        )
        return cog, settings

    def test_connection_is_generated_as_a_slash_command(self) -> None:
        cog, _settings = self._cog()
        assert [c.name for c in cog.generated] == ["anonymize", "connection"]
        assert [p.name for p in cog.generated[1].parameters] == ["args"]

    async def test_cog_load_adds_the_commands_to_the_tree(self) -> None:
        cog, _settings = self._cog()
        await cog.cog_load()
        added = [call.args[0] for call in cog.bot.tree.add_command.call_args_list]
        assert added == cog.generated

    async def test_running_it_follows_allowed_user_ids(self) -> None:
        cog, _settings = self._cog(allowed={1})
        interaction = MagicMock()
        interaction.channel = MagicMock(spec=discord.Thread)
        interaction.channel.id = 99
        interaction.user.id = 2
        interaction.response.send_message = AsyncMock()
        spec = default_registry().get("connection")
        assert spec is not None
        await cog.run(spec, interaction, "")
        text = interaction.response.send_message.await_args.args[0]
        assert "permission" in text
        assert interaction.response.send_message.await_args.kwargs["ephemeral"] is True

        interaction.user.id = 1
        await cog.run(spec, interaction, "")
        assert "Connection for `codex`" in interaction.response.send_message.await_args.args[0]


# --- Operator commands (stage 3b) ---------------------------------------------


class _Settings:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def set(self, key: str, value: str) -> None:
        self.values[key] = value

    async def delete(self, key: str) -> bool:
        return self.values.pop(key, None) is not None


class TestOperatorCommands:
    async def test_tools_set_only_accepts_known_tools(self) -> None:
        repo = _Settings()
        registry = default_registry()
        bad = await registry.dispatch("/tools set Bash,rm -rf", _ctx(settings_repo=repo))
        assert bad is not None and not bad.ok and repo.values == {}

        ok = await registry.dispatch("/tools set Bash, Read", _ctx(settings_repo=repo))
        assert ok is not None and ok.ok and repo.values == {"allowed_tools": "Bash,Read"}
        shown = await registry.dispatch("/tools", _ctx(settings_repo=repo))
        assert shown is not None and "`Bash`" in shown.text

        reset = await registry.dispatch("/tools reset", _ctx(settings_repo=repo))
        assert reset is not None and reset.ok and repo.values == {}

    async def test_tools_is_privileged_even_though_discord_never_checked(self) -> None:
        reply = await default_registry().dispatch(
            "/tools reset", _ctx(TEAMS, authorized=False, settings_repo=_Settings())
        )
        assert reply is not None and not reply.ok and "permission" in reply.text

    async def test_worktrees_list_and_cleanup_skip_active_sessions(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import claude_discord.worktree as worktree

        monkeypatch.setattr(worktree, "_is_clean", lambda _path: True)
        wt = SimpleNamespace(thread_id=5, branch="session/5", path="/wt-5")
        result = SimpleNamespace(removed=True, path="/wt-5", reason="")
        manager = SimpleNamespace(
            find_session_worktrees=lambda: [wt],
            cleanup_orphaned=MagicMock(return_value=[result]),
        )
        active = SimpleNamespace(list_active=lambda: [SimpleNamespace(thread_id=9)])
        ctx = _ctx()
        ctx.extras.update(worktree_manager=manager, session_registry=active)
        registry = default_registry()

        listed = await registry.dispatch("/worktrees", ctx)
        assert listed is not None and "`wt-5`" in listed.text
        done = await registry.dispatch("/worktrees cleanup", ctx)
        assert done is not None and "Removed 1" in done.text
        manager.cleanup_orphaned.assert_called_once_with({9})

    async def test_queue_without_a_limit_says_nothing_waits(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import claude_discord.session_slots as slots

        monkeypatch.setattr(slots, "get_session_slots", lambda: None)
        reply = await default_registry().dispatch("/queue", _ctx())
        assert reply is not None and "nothing ever waits" in reply.text

    async def test_search_lists_matches(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import claude_code_core.thread_search as thread_search

        hit = SimpleNamespace(
            thread_id=42, summary="Fix the CSP", last_used_at="2026-12-01", snippet=None
        )
        search = AsyncMock(return_value=[hit])
        monkeypatch.setattr(thread_search, "run_thread_search", search)
        reply = await default_registry().dispatch(
            "/search csp --body", _ctx(TEAMS, session_repo=object())
        )
        assert reply is not None and "`42` Fix the CSP" in reply.text
        assert search.await_args.kwargs["include_body"] is True
        assert search.await_args.kwargs["query"] == "csp"


class TestOllama:
    def _model(self, name: str, tools: bool = True) -> SimpleNamespace:
        return SimpleNamespace(
            name=name,
            size_gb=4.0,
            parameter_size="8B",
            supports_tools=tools,
            capabilities=["completion", "tools"] if tools else ["completion"],
        )

    def _ctx(self, **extras: Any) -> CommandContext:
        settings = SimpleNamespace(
            current_model=AsyncMock(return_value="qwen3:8b"), set_model=AsyncMock()
        )
        ctx = _ctx(backend_settings=settings)
        ctx.extras.update(local_config=SimpleNamespace(base_url="http://o/v1", model=None))
        ctx.extras.update(extras)
        return ctx

    async def test_use_selects_an_installed_model_for_this_conversation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import claude_code_core.ollama_client as client

        monkeypatch.setattr(client, "list_models", AsyncMock(return_value=[self._model("a:1b")]))
        ctx = self._ctx()
        reply = await default_registry().dispatch("/ollama use a:1b", ctx)
        assert reply is not None and reply.ok
        ctx.services.backend_settings.set_model.assert_awaited_once_with(
            "local", "a:1b", thread_id=7
        )

        missing = await default_registry().dispatch("/ollama use b:1b", ctx)
        assert missing is not None and not missing.ok

    async def test_rm_refuses_the_selected_model(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import claude_code_core.ollama_client as client

        delete = AsyncMock()
        monkeypatch.setattr(client, "delete_model", delete)
        reply = await default_registry().dispatch("/ollama rm qwen3:8b", self._ctx())
        assert reply is not None and not reply.ok
        delete.assert_not_awaited()

    async def test_a_bad_model_name_is_rejected_before_any_call(self) -> None:
        reply = await default_registry().dispatch("/ollama show ../etc", self._ctx())
        assert reply is not None and not reply.ok

    async def test_pull_reports_back_in_the_conversation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import asyncio

        import claude_code_core.ollama_client as client

        monkeypatch.setattr(client, "pull_model", AsyncMock())
        posted: list[str] = []

        async def post(text: str) -> None:
            posted.append(text)

        reply = await default_registry().dispatch("/ollama pull a:1b", self._ctx(post=post))
        assert reply is not None and reply.ok and "Pulling" in reply.text
        for _ in range(5):
            await asyncio.sleep(0)
        assert posted and posted[0].startswith("✅ Pulled `a:1b`")
