"""Commands that act on the conversation they are typed in.

``/stop``, ``/clear``, ``/goal``, ``/rewind`` and ``/context`` for the Console
and Teams. Discord keeps its own versions of these (``ClaudeChatCog``,
``SessionManageCog``), which add pickers and embeds; the behaviour is the same.
"""

from __future__ import annotations

import contextlib
from typing import Any

from claude_code_core.rewind import find_session_jsonl, parse_user_turns, truncate_jsonl_at_line

from .. import live_runs
from .registry import CommandContext, CommandReply

__all__ = [
    "AUTOCOMPACT_THRESHOLD",
    "clear_command",
    "context_command",
    "goal_command",
    "progress_bar",
    "rewind_command",
    "stop_command",
]

AUTOCOMPACT_THRESHOLD = 0.835  # Claude Code's default autocompact threshold
_GOAL_CLEAR_WORDS = frozenset({"clear", "stop", "off", "reset", "none", "cancel"})


def progress_bar(ratio: float, width: int = 20) -> str:
    filled = max(0, min(width, round(ratio * width)))
    return "█" * filled + "░" * (width - filled)


def _key(ctx: CommandContext) -> int:
    assert ctx.thread_key is not None  # needs_conversation is checked by the registry
    return ctx.thread_key


async def _record(ctx: CommandContext) -> Any:
    repo = ctx.service("session_repo")
    return await repo.get(_key(ctx)) if repo is not None else None


def _running(ctx: CommandContext) -> bool:
    return live_runs.get(_key(ctx)) is not None


async def stop_command(ctx: CommandContext, _args: str) -> CommandReply:
    live = live_runs.get(_key(ctx))
    if live is None:
        return CommandReply("No turn is running in this conversation.", ok=False)
    await live.runner.interrupt()
    return CommandReply("⏹️ Stopped. The session is kept; send a message to continue.")


async def clear_command(ctx: CommandContext, _args: str) -> CommandReply:
    live = live_runs.get(_key(ctx))
    if live is not None:
        stop = getattr(live.runner, "kill", None) or live.runner.interrupt
        with contextlib.suppress(Exception):
            await stop()
    repo = ctx.service("session_repo")
    deleted = await repo.delete(_key(ctx)) if repo is not None else False
    if not deleted:
        return CommandReply("No agent session to clear in this conversation.", ok=False)
    return CommandReply("🔄 Session cleared. The next message starts a fresh session.")


async def goal_command(ctx: CommandContext, args: str) -> CommandReply:
    """Set, check or clear a goal through the Claude CLI's own ``/goal``."""
    record = await _record(ctx)
    if record is None:
        return CommandReply("No agent session yet. Send a message first.", ok=False)
    if record.backend and record.backend != "claude":
        return CommandReply(
            f"`/goal` is a Claude Code command; this is `{record.backend}`.", ok=False
        )
    if _running(ctx):
        return CommandReply("A turn is running. Stop it first, then set the goal.", ok=False)
    condition = args.strip()
    if not condition:
        label = "◎ Checking goal status…"
    elif condition.lower() in _GOAL_CLEAR_WORDS:
        label = "◎ Clearing goal…"
    else:
        label = f"◎ Setting goal: {condition[:80]}"
    return CommandReply(label, prompt=f"/goal {condition}".rstrip())


async def context_command(ctx: CommandContext, _args: str) -> CommandReply:
    record = await _record(ctx)
    if record is None or record.context_window is None or record.context_used is None:
        return CommandReply(
            "ℹ️ No context data yet — it is recorded after the first turn completes.", ok=False
        )
    ratio = record.context_used / record.context_window
    to_compact = max(0, round(AUTOCOMPACT_THRESHOLD * record.context_window) - record.context_used)
    lines = [
        f"📊 Context: `{progress_bar(ratio)}` **{round(ratio * 100)}%** "
        f"({record.context_used:,} / {record.context_window:,} tokens)",
        f"⚡ autocompact at {round(AUTOCOMPACT_THRESHOLD * 100, 1)}% ({to_compact:,} tokens away)",
    ]
    if ratio >= AUTOCOMPACT_THRESHOLD:
        lines.append("⚠️ Above the autocompact threshold; it may run on the next turn.")
    lines.append("💡 `/rewind` or `/compact` recovers headroom.")
    return CommandReply("\n".join(lines))


async def rewind_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/rewind`` lists the earlier turns; ``/rewind N`` goes back to before turn N."""
    record = await _record(ctx)
    if record is None:
        return CommandReply("No agent session yet. Send a message first.", ok=False)
    if record.backend and record.backend != "claude":
        return CommandReply(
            f"⏪ `/rewind` is not supported for `{record.backend}` sessions yet. "
            "Nothing was changed — use `/clear` to start over.",
            ok=False,
        )
    path = find_session_jsonl(record.session_id, record.working_dir)
    turns = parse_user_turns(path) if path is not None else []
    if path is None or not turns:
        return CommandReply(
            "⏪ No earlier turns found to rewind to. Nothing was changed.", ok=False
        )
    choice = args.strip()
    if not choice:
        lines = ["⏪ **Rewind** — run `/rewind N` to go back to before turn N:"]
        lines += [
            f"{i}. {turn.text[:90]}" + (f" ({turn.timestamp[:10]})" if turn.timestamp else "")
            for i, turn in enumerate(turns, start=1)
        ]
        return CommandReply("\n".join(lines))
    if not choice.isdigit() or not 1 <= int(choice) <= len(turns):
        return CommandReply(f"Give a turn number from 1 to {len(turns)}.", ok=False)
    if _running(ctx):
        return CommandReply("A turn is running. Stop it first, then rewind.", ok=False)
    turn = turns[int(choice) - 1]
    if not truncate_jsonl_at_line(path, turn.line_index):
        return CommandReply("⚠️ Rewind failed; the session was not modified.", ok=False)
    return CommandReply(
        f"⏪ Rewound — removed everything from: _{turn.text[:60]}_\n"
        "Send a message to continue from there."
    )
