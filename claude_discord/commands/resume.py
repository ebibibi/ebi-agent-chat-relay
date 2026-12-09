"""Commands that open a conversation on an existing session (ADR-0040, #1870).

Text versions of ``/fork``, ``/resume``, ``/resume-info``, ``/sync-sessions``
and ``/sync-settings``. Discord keeps its Cogs (a select menu for ``/resume``,
choices for ``/sync-settings``); here the session is named by its id or found
by a keyword, and the new conversation opens on the frontend the command was
typed in, through its session host's ``open_session``
(:class:`~claude_discord.conversation_reach.SessionOpener`).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any

from ..conversation_reach import ResumeSession, SessionOpener
from ..turn_ai import TurnAI
from .registry import CONSOLE, CommandContext, CommandReply

logger = logging.getLogger(__name__)

__all__ = [
    "fork_command",
    "resume_command",
    "resume_info_command",
    "sync_sessions_command",
    "sync_settings_command",
]

_TITLE_LIMIT = 100
_LIST_LIMIT = 10
#: How far back a session id prefix is looked up (``/resume 1a2b3c4d``).
_PREFIX_SCAN = 200
_SESSION_ID = re.compile(r"^[0-9a-f][0-9a-f-]{7,35}$")

FORK_PROMPT = "This conversation is a fork of the previous one. Continue from where we left off."
RESUME_PROMPT = "Resuming previous session. Continue from where we left off."


def _opener(ctx: CommandContext) -> SessionOpener | None:
    host = ctx.service("session_host")
    return host if isinstance(host, SessionOpener) else None


def _link(ctx: CommandContext, key: int, name: str) -> str:
    """How the reply names the new conversation: a link where the frontend has one."""
    if ctx.frontend == CONSOLE:
        return f"[{name}](/#focus/t{key})"
    return f"**{name}**"


async def _source_ai(ctx: CommandContext, thread_key: int) -> TurnAI | None:
    """The AI the conversation runs on, so a fork continues on the same one."""
    settings = ctx.service("backend_settings")
    if settings is None:
        return None
    backend = await settings.current_backend(thread_key)
    return TurnAI(
        backend=backend,
        model=await settings.current_model(backend, thread_key),
        effort=await settings.current_effort(backend, thread_key),
    )


# --- /fork -------------------------------------------------------------------


async def fork_command(ctx: CommandContext, _args: str) -> CommandReply:
    """Branch this conversation: a new one resumes the same session with ``fork_session``."""
    repo = ctx.service("session_repo")
    opener = _opener(ctx)
    if ctx.thread_key is None or repo is None or opener is None:
        return CommandReply("Forking is not available in this deployment.", ok=False)
    record = await repo.get(ctx.thread_key)
    if record is None:
        return CommandReply(
            "No session for this conversation yet. Talk to the agent first, then /fork it.",
            ok=False,
        )
    title = f"🔀 Fork of {record.summary or 'this conversation'}"[:_TITLE_LIMIT]
    try:
        key, name = await opener.open_session(
            near=ctx.thread_key,
            title=title,
            prompt=FORK_PROMPT,
            resume=ResumeSession(
                session_id=record.session_id,
                origin=ctx.frontend,
                fork=True,
                working_dir=record.working_dir,
                backend=record.backend,
                summary=record.summary,
            ),
            ai=await _source_ai(ctx, ctx.thread_key),
        )
    except LookupError as exc:
        return CommandReply(f"Cannot fork here: {exc}", ok=False)
    return CommandReply(
        f"🔀 Forked! Continue in {_link(ctx, key, name)} — this conversation is unchanged."
    )


# --- /resume -----------------------------------------------------------------


def _listing(header: str, records: list[Any]) -> str:
    lines = [header]
    for record in records:
        summary = (record.summary or "(no summary)")[:60]
        backend = f" · {record.backend}" if record.backend else ""
        lines.append(f"`{record.session_id[:8]}` {summary} — {record.last_used_at}{backend}")
    lines.append("Resume one with `/resume <id>`.")
    return "\n".join(lines)


async def _by_id(repo: Any, ref: str) -> list[Any]:
    """Records whose session id is *ref* or starts with it."""
    exact = await repo.get_by_session_id(ref)
    if exact is not None:
        return [exact]
    return [r for r in await repo.list_all(limit=_PREFIX_SCAN) if r.session_id.startswith(ref)]


async def resume_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/resume`` lists; ``/resume <id|words>`` opens a conversation on that session."""
    repo = ctx.service("session_repo")
    opener = _opener(ctx)
    if repo is None or opener is None:
        return CommandReply("Resuming is not available in this deployment.", ok=False)
    ref = args.strip()
    if not ref:
        records = await repo.list_all(limit=_LIST_LIMIT)
        if not records:
            return CommandReply("No sessions yet. Start a conversation first!")
        return CommandReply(_listing("🔄 **Resume** — recent sessions:", records))
    found = await _by_id(repo, ref.lower()) if _SESSION_ID.match(ref.lower()) else []
    if not found:
        found = await repo.search(query=ref, limit=_LIST_LIMIT)
    if not found:
        return CommandReply("No sessions found matching that.", ok=False)
    if len(found) > 1:
        return CommandReply(_listing(f"🔄 **Resume** — {len(found)} sessions match:", found))
    record = found[0]
    title = f"▶ {record.summary or 'Resumed session'}"[:_TITLE_LIMIT]
    try:
        key, name = await opener.open_session(
            near=ctx.thread_key,
            title=title,
            prompt=RESUME_PROMPT,
            resume=ResumeSession(
                session_id=record.session_id,
                origin=record.origin or ctx.frontend,
                working_dir=record.working_dir,
                backend=record.backend,
                summary=record.summary,
            ),
            # Run it on the CLI that minted it; a different one cannot resume it.
            ai=TurnAI(backend=record.backend) if record.backend else None,
        )
    except LookupError as exc:
        return CommandReply(f"Cannot resume here: {exc}", ok=False)
    return CommandReply(f"🔄 Resumed in {_link(ctx, key, name)}.")


async def resume_info_command(ctx: CommandContext, _args: str) -> CommandReply:
    """The CLI command that continues this conversation's session in a terminal."""
    repo = ctx.service("session_repo")
    if ctx.thread_key is None or repo is None:
        return CommandReply("This deployment has no session store.", ok=False)
    record = await repo.get(ctx.thread_key)
    if record is None:
        return CommandReply("No session for this conversation yet.", ok=False)
    lines = [
        "🔗 **Resume from CLI**",
        f"```\nclaude --resume {record.session_id}\n```",
        "Run this in your terminal to continue this session.",
    ]
    if record.working_dir:
        lines.append(f"Working directory: `{record.working_dir}`")
    if record.model:
        lines.append(f"Model: {record.model}")
    return CommandReply("\n".join(lines))


# --- /sync-sessions and /sync-settings ---------------------------------------


async def _sync_numbers(repo: Any) -> tuple[int, int]:
    from ..cogs.session_manage import (
        _DEFAULT_MIN_RESULTS,
        _DEFAULT_SINCE_HOURS,
        SETTING_SYNC_MIN_RESULTS,
        SETTING_SYNC_SINCE_HOURS,
    )

    async def number(key: str, default: int) -> int:
        raw = await repo.get(key) if repo is not None else None
        return int(raw) if raw is not None and raw.isdigit() else default

    return (
        await number(SETTING_SYNC_SINCE_HOURS, _DEFAULT_SINCE_HOURS),
        await number(SETTING_SYNC_MIN_RESULTS, _DEFAULT_MIN_RESULTS),
    )


def _cli_sessions_path(ctx: CommandContext) -> str | None:
    configured = ctx.service("cli_sessions_path")
    if isinstance(configured, str) and configured:
        return configured
    return os.environ.get("CLI_SESSIONS_PATH") or None


async def _transcript(path: str, session_id: str) -> str:
    from ..session_sync import extract_recent_messages

    recent = await asyncio.to_thread(
        extract_recent_messages, path, session_id, count=6, max_content_len=500
    )
    who = {"user": "You", "assistant": "Claude"}
    return "\n\n".join(f"**{who.get(m.role, m.role)}:** {m.content}" for m in recent)


async def sync_sessions_command(ctx: CommandContext, _args: str) -> CommandReply:
    """Open a conversation here for each CLI session ccdb does not know yet."""
    from ..session_sync import scan_cli_sessions

    repo = ctx.service("session_repo")
    opener = _opener(ctx)
    if repo is None or opener is None:
        return CommandReply("Session sync is not available in this deployment.", ok=False)
    path = _cli_sessions_path(ctx)
    if path is None:
        return CommandReply(
            "The CLI sessions path is not configured (`CLI_SESSIONS_PATH`).", ok=False
        )
    since_hours, min_results = await _sync_numbers(ctx.service("settings_repo"))
    found = await asyncio.to_thread(
        scan_cli_sessions, path, since_hours=since_hours, min_results=min_results
    )
    imported = skipped = 0
    for cli in found:
        if await repo.get_by_session_id(cli.session_id) is not None:
            skipped += 1
            continue
        intro = (
            "🖥️ Imported CLI session. Reply here to continue it.\n"
            f"```\nclaude --resume {cli.session_id}\n```"
        )
        if cli.working_dir:
            intro += f"\nWorking directory: `{cli.working_dir}`"
        recent = await _transcript(path, cli.session_id)
        try:
            await opener.open_session(
                near=ctx.thread_key,
                title=(cli.summary or cli.session_id)[:_TITLE_LIMIT],
                prompt=f"{intro}\n\n{recent}" if recent else intro,
                resume=ResumeSession(
                    session_id=cli.session_id,
                    origin="cli",
                    working_dir=cli.working_dir,
                    backend="claude",
                    summary=cli.summary,
                ),
                ai=TurnAI(backend="claude"),
                auto_start=False,
            )
        except LookupError as exc:
            return CommandReply(f"Cannot import sessions here: {exc}", ok=False)
        imported += 1
    return CommandReply(
        f"🔄 **Session sync complete** — found {len(found)} CLI session(s): "
        f"imported {imported}, already synced {skipped}."
    )


_SYNC_USAGE = (
    "Usage: `/sync-settings [since_hours=N] [min_results=N] [thread_style=channel|message]`"
)


def _parse_sync_settings(args: str) -> dict[str, str] | None:
    """``key=value`` words; None when one is not understood."""
    from ..cogs.session_manage import _VALID_THREAD_STYLES

    wanted: dict[str, str] = {}
    for word in args.split():
        key, sep, value = word.partition("=")
        key = key.lower().replace("-", "_")
        if not sep or not value:
            return None
        if key in ("since_hours", "min_results") and value.isdigit():
            wanted[key] = value
        elif key == "thread_style" and value.lower() in _VALID_THREAD_STYLES:
            wanted[key] = value.lower()
        else:
            return None
    return wanted


async def sync_settings_command(ctx: CommandContext, args: str) -> CommandReply:
    """Show or change what ``/sync-sessions`` imports."""
    from ..cogs.session_manage import (
        SETTING_SYNC_MIN_RESULTS,
        SETTING_SYNC_SINCE_HOURS,
        SETTING_SYNC_THREAD_STYLE,
        THREAD_STYLE_CHANNEL,
    )

    repo = ctx.service("settings_repo")
    wanted = _parse_sync_settings(args)
    if wanted is None:
        return CommandReply(_SYNC_USAGE, ok=False)
    if wanted and repo is None:
        return CommandReply("This deployment has no settings store.", ok=False)
    keys = {
        "since_hours": SETTING_SYNC_SINCE_HOURS,
        "min_results": SETTING_SYNC_MIN_RESULTS,
        "thread_style": SETTING_SYNC_THREAD_STYLE,
    }
    for name, value in wanted.items():
        await repo.set(keys[name], value)
    since_hours, min_results = await _sync_numbers(repo)
    style = (await repo.get(SETTING_SYNC_THREAD_STYLE) if repo is not None else None) or (
        THREAD_STYLE_CHANNEL
    )
    hours = f"{since_hours}h" if since_hours > 0 else "no time filter"
    lines = [
        "⚙️ **Sync settings**" + (" — updated" if wanted else ""),
        f"Since hours: **{hours}** — import sessions active in that window",
        f"Min results: **{min_results}** — fill up to this many from the most recent",
        f"Thread style: **{style}** — how imports appear on Discord only",
    ]
    return CommandReply("\n".join(lines))
