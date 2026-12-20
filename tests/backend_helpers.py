"""Real backend factories with test defaults and a stand-in for the chat cog."""

from unittest.mock import MagicMock

from claude_discord.backend_factory import BackendFactory
from claude_discord.backend_settings import BackendSettings
from claude_discord.cogs.backend_command import BackendCommandCog


def make_backend_factory(
    *,
    api_port: int | None = None,
    api_secret: str | None = None,
    append_system_prompt: str | None = None,
    effort: str | None = None,
) -> BackendFactory:
    return BackendFactory(
        claude_command="claude",
        codex_command="codex",
        permission_mode="acceptEdits",
        working_dir=None,
        timeout_seconds=300,
        dangerously_skip_permissions=False,
        allowed_tools=None,
        append_system_prompt=append_system_prompt,
        effort=effort,
        api_port=api_port,
        api_secret=api_secret,
    )


def make_backend_command(settings: BackendSettings) -> tuple[BackendCommandCog, MagicMock]:
    chat_cog = MagicMock()
    chat_cog.runner = MagicMock()
    cog = BackendCommandCog(
        MagicMock(), settings=settings, factory=make_backend_factory(), chat_cog=chat_cog
    )
    return cog, chat_cog
