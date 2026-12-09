"""Commands that read or ask something without changing the conversation.

``/help``, ``/sessions``, ``/usage``, ``/attention``, ``/ask`` and ``/skill``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .registry import CommandContext, CommandReply

if TYPE_CHECKING:
    from .registry import CommandRegistry

logger = logging.getLogger(__name__)

__all__ = [
    "ask_available",
    "ask_command",
    "attention_command",
    "help_command",
    "sessions_command",
    "skill_command",
    "usage_command",
]

_MAX_ANSWER_CHARS = 6000
_USAGE_LABELS = {
    "five_hour": "⚡ 5-hour window",
    "seven_day": "📅 7-day window",
    "seven_day_sonnet": "📅 7-day (Sonnet)",
    "seven_day_opus": "📅 7-day (Opus)",
}


def help_command(registry: CommandRegistry):  # noqa: ANN201 - returns a registry handler
    async def handler(ctx: CommandContext, _args: str) -> CommandReply:
        lines = ["🤖 **Commands** — type them in the conversation:"]
        for spec in registry.for_frontend(ctx.frontend, ctx):
            usage = f" {spec.usage}" if spec.usage else ""
            lock = " 🔒" if spec.privileged and not ctx.authorized else ""
            lines.append(f"`/{spec.name}{usage}` — {spec.description}{lock}")
        lines.append("Anything else you type goes to the agent.")
        return CommandReply("\n".join(lines))

    return handler


async def sessions_command(ctx: CommandContext, _args: str) -> CommandReply:
    from .. import live_runs

    repo = ctx.service("session_repo")
    if repo is None:
        return CommandReply("This deployment has no session store.", ok=False)
    records = await repo.list_all(limit=15)
    if not records:
        return CommandReply("📋 No sessions yet.")
    lines = [f"📋 **Sessions** ({len(records)} most recent)"]
    for record in records:
        running = "▶️ " if live_runs.get(record.thread_id) is not None else ""
        summary = (record.summary or "(no summary)")[:60]
        backend = f" · {record.backend}" if record.backend else ""
        lines.append(
            f"{running}{summary} — `{record.session_id[:8]}` · {record.last_used_at}{backend}"
        )
    return CommandReply("\n".join(lines))


async def usage_command(ctx: CommandContext, _args: str) -> CommandReply:
    from ..cogs.session_manage import _format_countdown
    from .conversation import progress_bar

    repo = ctx.service("usage_repo")
    if repo is None:
        return CommandReply("ℹ️ Usage tracking is not enabled here.", ok=False)
    rows = await repo.get_latest()
    if not rows:
        return CommandReply("ℹ️ No usage data yet — it is recorded after the first turn.", ok=False)
    lines = ["📊 **Claude Code usage**"]
    for row in rows:
        label = _USAGE_LABELS.get(row.rate_limit_type, f"📊 {row.rate_limit_type}")
        warn = " ⚠️" if row.utilization >= 0.8 else ""
        lines.append(
            f"{label}{warn}: `{progress_bar(row.utilization)}` "
            f"**{round(row.utilization * 100)}%** — {_format_countdown(row.resets_at)}"
        )
    return CommandReply("\n".join(lines))


async def attention_command(ctx: CommandContext, _args: str) -> CommandReply:
    from claude_code_core.attention import AttentionParams

    from ..cogs.attention_command import attention_summary

    repo = ctx.service("attention_repo")
    if repo is None:
        return CommandReply("Attention metering is not enabled here.", ok=False)
    if not ctx.actor_id:
        return CommandReply("Cannot tell who you are on this screen.", ok=False)
    params = ctx.service("attention_params") or AttentionParams()
    return CommandReply(await attention_summary(repo, params, ctx.actor_id))


def ask_available(_ctx: CommandContext) -> bool:
    """``/ask`` exists only with an anonymization rules file, exactly as on Discord."""
    from claude_code_core.privacy import get_gateway

    return get_gateway() is not None


async def ask_command(ctx: CommandContext, args: str) -> CommandReply:
    """One anonymized, self-contained question to an external model (docs/escalation.md)."""
    from claude_code_core.escalation import ConsultChannel, Escalation, IsolationError
    from claude_code_core.privacy import get_gateway, get_judge

    question = args.strip()
    force = question.startswith("--force ")
    if force:
        question = question.removeprefix("--force ").strip()
    if not question:
        return CommandReply("Usage: `/ask [--force] <self-contained question>`", ok=False)
    gateway = get_gateway()
    if gateway is None:
        return CommandReply("`/ask` needs an anonymization rules file.", ok=False)
    escalation = Escalation(
        gateway=gateway,
        channel=ConsultChannel(model=ctx.extras.get("ask_model") or "sonnet"),
        judge=get_judge(),
    )
    try:
        outcome = await escalation.consult(
            question, force=force, thread_id=ctx.thread_key, user_id=ctx.actor_id or None
        )
    except IsolationError as exc:
        logger.warning("Escalation refused: %s", exc)
        return CommandReply(f"🛑 {exc}", ok=False)
    except Exception:
        logger.exception("Escalation failed")
        return CommandReply(
            "🛑 The external model could not be reached. Nothing was retried.", ok=False
        )
    if outcome.blocked:
        return CommandReply(f"🛑 {outcome.reason}", ok=False)
    parts: list[str] = []
    if outcome.warning:
        parts.append(f"⚠️ {outcome.warning}")
    parts.append(
        f"📤 **Sent** ({outcome.substitutions} replaced):\n> "
        + outcome.question_sent.replace("\n", "\n> ")
    )
    answer = outcome.answer
    if len(answer) > _MAX_ANSWER_CHARS:
        answer = answer[:_MAX_ANSWER_CHARS] + "\n…(truncated)"
    parts.append(answer)
    return CommandReply("\n\n".join(parts))


async def skill_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/skill <name> [args]`` — run a skill of the conversation's backend as the next turn."""
    from ..console.commands import default_skill_loader, skill_prompt

    name, _, rest = args.strip().partition(" ")
    settings = ctx.service("backend_settings")
    if settings is None:
        return CommandReply("This deployment has no backend settings.", ok=False)
    backend = await settings.current_backend(ctx.thread_key)
    loader = ctx.extras.get("skill_loader") or default_skill_loader()
    skills = {s["name"] for s in loader(backend)}
    if not name:
        shown = ", ".join(sorted(skills)[:40]) or "none"
        return CommandReply(f"Usage: `/skill <name> [args]`. Skills for `{backend}`: {shown}")
    if name not in skills:
        return CommandReply(f"Unknown skill `{name}` for `{backend}`.", ok=False)
    return CommandReply(f"🛠️ Running skill `{name}`…", prompt=skill_prompt(backend, name, rest))
