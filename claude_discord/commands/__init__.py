"""The command registry every frontend shares (ADR-0040, #1845).

``default_registry()`` is the one list: the Console's ``/`` completion, the
Teams text commands and the generated Discord commands all come from it.
"""

from __future__ import annotations

from .conversation import (
    clear_command,
    context_command,
    goal_command,
    rewind_command,
    stop_command,
)
from .info import (
    ask_available,
    ask_command,
    attention_command,
    help_command,
    sessions_command,
    skill_command,
    usage_command,
)
from .operations import (
    ollama_command,
    queue_command,
    search_command,
    tools_command,
    worktrees_command,
)
from .registry import (
    CONSOLE,
    DISCORD,
    FRONTENDS,
    TEAMS,
    CommandContext,
    CommandRegistry,
    CommandReply,
    CommandSpec,
    parse,
)
from .resume import (
    fork_command,
    resume_command,
    resume_info_command,
    sync_sessions_command,
    sync_settings_command,
)
from .settings import (
    SETTING_COMMANDS,
    anonymize_command,
    engine_status_command,
    sandbox_command,
    setting_command,
)

__all__ = [
    "CONSOLE",
    "DISCORD",
    "FRONTENDS",
    "SETTING_COMMANDS",
    "TEAMS",
    "CommandContext",
    "CommandReply",
    "CommandRegistry",
    "CommandSpec",
    "default_registry",
    "parse",
]

_TEAMS = frozenset({TEAMS})


def default_registry() -> CommandRegistry:
    """Every command ccdb offers outside its hand-written Discord Cogs."""
    registry = CommandRegistry()
    for spec in _specs(registry):
        registry.register(spec)
    return registry


def _specs(registry: CommandRegistry) -> list[CommandSpec]:
    return [
        # --- How the agent runs ----------------------------------------------
        CommandSpec(
            "backend",
            "Switch the AI backend for this conversation",
            setting_command("backend"),
            capability="switch-backend",
            usage="<backend>",
            discord_commands=("backend",),
            privileged=True,
        ),
        CommandSpec(
            "model",
            "Choose the model for the current backend",
            setting_command("model"),
            capability="switch-model",
            usage="<model id>",
            discord_commands=("model show", "model set"),
            privileged=True,
        ),
        CommandSpec(
            "effort",
            "Set the reasoning effort for the current backend",
            setting_command("effort"),
            capability="switch-effort",
            usage="<level>",
            discord_commands=("effort",),
            privileged=True,
        ),
        CommandSpec(
            "connection",
            "Subscription or provider (e.g. Foundry) for the current backend",
            setting_command("connection"),
            capability="switch-connection",
            usage="<connection id>",
            discord_generated=True,
            privileged=True,
        ),
        CommandSpec(
            "sandbox",
            "Show or choose where this conversation's agent runs",
            sandbox_command,
            capability="sandbox",
            usage="[mode|default]",
            discord_commands=("sandbox",),
            privileged=True,
        ),
        CommandSpec(
            "anonymize",
            "Show or choose whether real names are hidden from the model here",
            anonymize_command,
            capability="anonymize",
            usage="[on|off]",
            discord_generated=True,
            privileged=True,
            needs_conversation=True,
        ),
        CommandSpec(
            "engine-status",
            "Show or set whether the Codex usage line appears after each turn",
            engine_status_command,
            capability="engine-status",
            usage="[auto|on|off] [global]",
            discord_commands=("engine-status",),
            privileged=True,
        ),
        # --- This conversation -----------------------------------------------
        CommandSpec(
            "stop",
            "Stop the running turn (the session is kept)",
            stop_command,
            capability="stop",
            discord_commands=("stop",),
            needs_conversation=True,
        ),
        CommandSpec(
            "clear",
            "Reset the agent session for this conversation",
            clear_command,
            capability="clear",
            discord_commands=("clear",),
            needs_conversation=True,
        ),
        CommandSpec(
            "goal",
            "Set a completion condition; the agent works until it is met",
            goal_command,
            capability="goal",
            usage="[condition|clear]",
            discord_commands=("goal",),
            needs_conversation=True,
        ),
        CommandSpec(
            "rewind",
            "Go back to before an earlier turn",
            rewind_command,
            capability="rewind",
            usage="[turn number]",
            discord_commands=("rewind",),
            needs_conversation=True,
        ),
        CommandSpec(
            "context",
            "Show how much of the context window is in use",
            context_command,
            capability="context",
            # The Console offers the CLI's own /context as a built-in.
            frontends=_TEAMS,
            discord_commands=("context",),
            needs_conversation=True,
        ),
        CommandSpec(
            "skill",
            "Run a skill of the current backend",
            skill_command,
            capability="skill",
            usage="<name> [args]",
            # The Console completes each skill as its own /name.
            frontends=_TEAMS,
            discord_commands=("skill",),
            privileged=True,
            needs_conversation=True,
        ),
        # --- Sessions (#1870) ----------------------------------------------------
        CommandSpec(
            "fork",
            "Branch this conversation into a new one (this one is unchanged)",
            fork_command,
            capability="fork",
            discord_commands=("fork",),
            needs_conversation=True,
        ),
        CommandSpec(
            "resume",
            "List recent sessions, or continue one in a new conversation",
            resume_command,
            capability="resume-session",
            usage="[session id|words]",
            discord_commands=("resume",),
            # Lists and reopens any conversation's session, not just the caller's.
            privileged=True,
        ),
        CommandSpec(
            "resume-info",
            "Show the CLI command that continues this conversation's session",
            resume_info_command,
            capability="resume-session",
            discord_commands=("resume-info",),
            needs_conversation=True,
        ),
        CommandSpec(
            "sync-sessions",
            "Import CLI sessions as conversations here",
            sync_sessions_command,
            capability="session-sync",
            discord_commands=("sync-sessions",),
            privileged=True,
        ),
        CommandSpec(
            "sync-settings",
            "Show or change what /sync-sessions imports",
            sync_settings_command,
            capability="session-sync",
            usage="[since_hours=N] [min_results=N] [thread_style=channel|message]",
            discord_commands=("sync-settings",),
            privileged=True,
        ),
        # --- Operator ----------------------------------------------------------
        CommandSpec(
            "tools",
            "Show, restrict or reset the tools the agent may use",
            tools_command,
            capability="allowed-tools",
            usage="[show|set <tool,…>|reset]",
            discord_commands=("tools-show", "tools-set", "tools-reset"),
            privileged=True,
        ),
        CommandSpec(
            "worktrees",
            "List session worktrees, or remove the clean orphaned ones",
            worktrees_command,
            capability="worktrees",
            usage="[list|cleanup [dry-run]]",
            discord_commands=("worktree-list", "worktree-cleanup"),
            privileged=True,
        ),
        CommandSpec(
            "queue",
            "Show the session slot queue, or run a conversation next, later or pause it",
            queue_command,
            capability="queue",
            usage="[next|later|pause [key]]",
            discord_commands=("queue",),
            privileged=True,
        ),
        CommandSpec(
            "search",
            "Find a past conversation by keyword",
            search_command,
            capability="search",
            usage="<words> [--body]",
            # The Console has its own search box.
            frontends=_TEAMS,
            discord_commands=("search",),
            privileged=True,
        ),
        CommandSpec(
            "ollama",
            "Inspect and manage the local model runtime (Ollama)",
            ollama_command,
            capability="ollama",
            usage="[list|ps|show|pull|rm|use] [model]",
            discord_commands=(
                "ollama status",
                "ollama list",
                "ollama ps",
                "ollama show",
                "ollama pull",
                "ollama rm",
                "ollama use",
                "model install",
            ),
            privileged=True,
        ),
        # --- Information -----------------------------------------------------
        CommandSpec(
            "help",
            "Show the commands you can type here",
            help_command(registry),
            capability="help",
            discord_commands=("help",),
        ),
        CommandSpec(
            "sessions",
            "List the most recent sessions",
            sessions_command,
            capability="sessions",
            discord_commands=("sessions",),
            # Lists every conversation's summary, not just the caller's.
            privileged=True,
        ),
        CommandSpec(
            "usage",
            "Show Claude Code rate-limit usage",
            usage_command,
            capability="usage",
            discord_commands=("usage",),
        ),
        CommandSpec(
            "attention",
            "Estimate how much of your time threads took today and this week",
            attention_command,
            capability="attention",
            discord_commands=("attention",),
        ),
        CommandSpec(
            "ask",
            "Ask a strong external model one anonymized, self-contained question",
            ask_command,
            capability="ask",
            usage="[--force] <question>",
            discord_commands=("ask",),
            privileged=True,
            available=ask_available,
        ),
    ]
