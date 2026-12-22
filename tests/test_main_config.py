"""Tests for claude_discord.main.load_config()."""

from __future__ import annotations

from unittest.mock import patch

import pytest


def _load_config(**env: str) -> dict[str, str]:
    """Use only the variables specified by the test, even when a .env exists."""
    from claude_discord.main import load_config

    with patch("claude_discord.main.load_dotenv"), patch.dict("os.environ", env, clear=True):
        return load_config()


class TestLoadConfig:
    """Tests for load_config() environment parsing."""

    def test_missing_token_exits(self) -> None:
        """Missing DISCORD_BOT_TOKEN causes sys.exit(1)."""
        with pytest.raises(SystemExit) as exc_info:
            _load_config(DISCORD_CHANNEL_ID="123")
        assert exc_info.value.code == 1

    def test_missing_channel_id_exits(self) -> None:
        """Missing DISCORD_CHANNEL_ID causes sys.exit(1)."""
        with pytest.raises(SystemExit) as exc_info:
            _load_config(DISCORD_BOT_TOKEN="fake-token")
        assert exc_info.value.code == 1

    def test_valid_config_returns_dict(self) -> None:
        """Valid token + channel returns a dict with all keys."""
        config = _load_config(DISCORD_BOT_TOKEN="fake-token", DISCORD_CHANNEL_ID="123456")

        assert config["token"] == "fake-token"
        assert config["channel_id"] == "123456"
        # "command" defaults to empty; backend-aware default is picked in main()
        assert config["command"] == ""
        assert config["model"] == "sonnet"
        assert config["permission_mode"] == "acceptEdits"
        assert config["backend"] == "claude"  # CCDB_BACKEND default
        assert config["max_concurrent"] == "3"
        assert config["timeout"] == "300"
        assert config["custom_cogs_dir"] == ""
        assert config["frontends"] == "discord"

    def test_discord_and_teams_frontends_are_loaded(self) -> None:
        config = _load_config(
            DISCORD_BOT_TOKEN="tok",
            DISCORD_CHANNEL_ID="111",
            CCDB_FRONTENDS="discord,teams",
        )

        assert config["frontends"] == "discord,teams"

    def test_invalid_frontend_selection_fails_before_startup(self) -> None:
        with pytest.raises(ValueError, match="CCDB_FRONTENDS"):
            _load_config(
                DISCORD_BOT_TOKEN="tok",
                DISCORD_CHANNEL_ID="111",
                CCDB_FRONTENDS="discord,email",
            )

    def test_all_optional_env_vars(self) -> None:
        """Optional env vars are correctly read."""
        config = _load_config(
            DISCORD_BOT_TOKEN="tok",
            DISCORD_CHANNEL_ID="111",
            CLAUDE_COMMAND="/usr/bin/claude",
            CLAUDE_MODEL="opus",
            CLAUDE_PERMISSION_MODE="bypassPermissions",
            CLAUDE_WORKING_DIR="/home/test",
            MAX_CONCURRENT_SESSIONS="5",
            SESSION_TIMEOUT_SECONDS="600",
            DISCORD_OWNER_ID="999",
            CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS="true",
            CLAUDE_CHANNEL_IDS="111,222,333",
            API_HOST="0.0.0.0",
            API_PORT="9000",
            CLAUDE_ALLOWED_TOOLS="Read,Write",
            CUSTOM_COGS_DIR="/my/cogs",
            CLI_SESSIONS_PATH="~/.claude/projects",
        )

        assert config["command"] == "/usr/bin/claude"
        assert config["model"] == "opus"
        assert config["working_dir"] == "/home/test"
        assert config["max_concurrent"] == "5"
        assert config["owner_id"] == "999"
        assert config["channel_ids"] == "111,222,333"
        assert config["api_host"] == "0.0.0.0"
        assert config["api_port"] == "9000"
        assert config["allowed_tools"] == "Read,Write"
        assert config["custom_cogs_dir"] == "/my/cogs"
        assert config["cli_sessions_path"] == "~/.claude/projects"

    def test_cli_sessions_path_defaults_to_empty(self) -> None:
        """CLI_SESSIONS_PATH defaults to empty string when not set."""
        config = _load_config(DISCORD_BOT_TOKEN="tok", DISCORD_CHANNEL_ID="111")

        assert config["cli_sessions_path"] == ""

    def test_dangerously_skip_permissions_is_string(self) -> None:
        """dangerously_skip_permissions is returned as string, not bool."""
        config = _load_config(
            DISCORD_BOT_TOKEN="tok",
            DISCORD_CHANNEL_ID="111",
            CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS="true",
        )

        # Must be str to satisfy dict[str, str] return type
        assert isinstance(config["dangerously_skip_permissions"], str)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Bash,Read,Write", ["Bash", "Read", "Write"]),
        ("Bash , Read , Write", ["Bash", "Read", "Write"]),
        ("", None),
        (",,,", None),
        ("Bash", ["Bash"]),
        ("Bash,Read,", ["Bash", "Read"]),
        (" Bash, Read Write, Bash ", ["Bash", "Read Write", "Bash"]),
    ],
)
async def test_allowed_tools_passed_to_backend(raw: str, expected: list[str] | None) -> None:
    """Check the actual launcher without starting a backend or connecting to Discord."""
    from claude_discord.main import main

    config = _load_config(
        DISCORD_BOT_TOKEN="tok", DISCORD_CHANNEL_ID="111", CLAUDE_ALLOWED_TOOLS=raw
    )
    with (
        patch("claude_discord.main.setup_logging"),
        patch("claude_discord.main.load_config", return_value=config),
        patch("claude_discord.backend_factory.BackendFactory", side_effect=SystemExit) as factory,
        pytest.raises(SystemExit),
    ):
        await main()
    factory.assert_called_once()
    assert factory.call_args.kwargs["allowed_tools"] == expected


def test_channel_ids_skip_invalid_items_and_collapse_duplicates() -> None:
    from claude_discord.setup import parse_channel_ids

    assert parse_channel_ids(" 001,2, 1, -3, x, ,0,") == {0, 1, 2}
    assert parse_channel_ids(", ,invalid,") is None
    assert parse_channel_ids("") is None


class TestExampleCogImports:
    """Verify that example cog files can be imported and have setup()."""

    @pytest.mark.parametrize(
        "cog_name",
        ["auto_upgrade", "docs_sync", "reminder"],
    )
    def test_example_cog_has_setup(self, cog_name: str) -> None:
        """Each example cog file exposes an async setup() function."""
        import importlib.util
        import sys
        from pathlib import Path

        cog_path = Path(__file__).parent.parent / "examples" / "ebibot" / "cogs" / f"{cog_name}.py"
        assert cog_path.exists(), f"{cog_path} does not exist"

        module_name = f"_test_example_{cog_name}"
        spec = importlib.util.spec_from_file_location(module_name, cog_path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)

        setup_fn = getattr(module, "setup", None)
        assert setup_fn is not None, f"{cog_name}.py missing setup() function"
        assert callable(setup_fn)

        del sys.modules[module_name]
