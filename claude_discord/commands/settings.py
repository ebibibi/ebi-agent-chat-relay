"""Commands that choose how a conversation's agent runs.

``/backend``, ``/model``, ``/effort``, ``/connection``, ``/sandbox`` and
``/engine-status``. They write through the same ``BackendSettings`` and
``ExecutionSettings`` the Discord commands use, keyed by the conversation's
thread key, so a conversation switched on one screen is switched everywhere.
"""

from __future__ import annotations

from typing import Any

from ..backend_settings import CODEX_STATUS_DEFAULT, CODEX_STATUS_MODES
from ..console.commands import CommandError, run_command
from .registry import CommandContext, CommandReply

__all__ = [
    "SETTING_COMMANDS",
    "engine_status_command",
    "sandbox_command",
    "setting_command",
]

#: The four settings the Console's AI picker and defaults pages also change.
SETTING_COMMANDS: frozenset[str] = frozenset({"backend", "model", "effort", "connection"})


def setting_command(name: str):  # noqa: ANN201 - returns a registry handler
    """A handler for one of :data:`SETTING_COMMANDS`; no argument shows the current value."""

    async def handler(ctx: CommandContext, args: str) -> CommandReply:
        settings = ctx.service("backend_settings")
        if settings is None:
            return CommandReply("This deployment has no backend settings.", ok=False)
        if not args.strip():
            return CommandReply(await _current(settings, ctx.thread_key, name))
        try:
            result = await run_command(settings, ctx.thread_key, name, args)
        except CommandError as exc:
            return CommandReply(str(exc), ok=False)
        return CommandReply(result.message)

    return handler


async def _current(settings: Any, key: int | None, name: str) -> str:
    backend = await settings.current_backend(key)
    if name == "backend":
        return f"Backend: `{backend}`. Change it with `/backend <name>`."
    if name == "model":
        model = await settings.current_model(backend, key)
        shown = f"`{model}`" if model else "the CLI default"
        return f"Model for `{backend}`: {shown}. Change it with `/model <id>`."
    if name == "effort":
        effort = await settings.current_effort(backend, key)
        shown = f"`{effort}`" if effort else "the CLI default"
        return f"Effort for `{backend}`: {shown}. Change it with `/effort <level>`."
    getter: Any = getattr(settings, "chosen_connection", None)
    chosen = await getter(backend, key) if getter is not None else None
    shown = f"`{chosen}`" if chosen else "the subscription (default)"
    return f"Connection for `{backend}`: {shown}. Change it with `/connection <id>`."


async def sandbox_command(ctx: CommandContext, args: str) -> CommandReply:
    from ..cogs.sandbox_command import sandbox_reply
    from ..execution_settings import ExecutionSettings

    repo = ctx.service("settings_repo")
    if repo is None:
        return CommandReply("This deployment has no settings store.", ok=False)
    mode = args.strip().lower() or None
    text, _ephemeral = await sandbox_reply(ExecutionSettings(repo), ctx.thread_key, mode)
    return CommandReply(text, ok=not text.startswith(("⚠️", "🚫")))


async def engine_status_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/engine-status [auto|on|off] [global]`` — the Codex usage line after each turn."""
    settings = ctx.service("backend_settings")
    if settings is None:
        return CommandReply("This deployment has no backend settings.", ok=False)
    words = args.lower().split()
    is_global = "global" in words
    words = [w for w in words if w != "global"]
    key = None if is_global else ctx.thread_key
    if not words:
        current = await settings.codex_status_mode(key)
        where = "Global default" if key is None else "This conversation"
        return CommandReply(
            f"🧠 {where}: Codex status `{current}` (default `{CODEX_STATUS_DEFAULT}`). "
            "Change it with `/engine-status auto|on|off [global]`."
        )
    mode = words[0]
    if mode not in CODEX_STATUS_MODES or len(words) > 1:
        return CommandReply(f"Choose one of: {', '.join(CODEX_STATUS_MODES)}.", ok=False)
    await settings.set_codex_status_mode(mode, thread_id=key)
    where = "globally" if key is None else "for this conversation"
    return CommandReply(f"🌀 Codex status set to `{mode}` {where}.")
