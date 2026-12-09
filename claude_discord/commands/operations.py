"""Operator commands: allowed tools, worktrees, the slot queue, search and Ollama.

Text versions of ``/tools-show|set|reset``, ``/worktree-list|cleanup``,
``/queue``, ``/search`` and ``/ollama``. Discord keeps its own Cogs for these,
with select menus and autocomplete; here every argument is typed and checked.
All but ``/search`` are privileged, including the ones whose Discord versions
predate per-command checks (#1845 does not loosen what a frontend allows).
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from typing import Any

from .registry import CommandContext, CommandReply

logger = logging.getLogger(__name__)

__all__ = [
    "ollama_command",
    "queue_command",
    "search_command",
    "tools_command",
    "worktrees_command",
]

Post = Callable[[str], Awaitable[Any]]
_LOCAL = "local"
_SEARCH_LIMIT = 10


# --- /tools ------------------------------------------------------------------


def _default_tools() -> list[str]:
    raw = os.environ.get("CCDB_ALLOWED_TOOLS") or os.environ.get("CLAUDE_ALLOWED_TOOLS") or ""
    return [t.strip() for t in raw.split(",") if t.strip()]


async def tools_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/tools`` shows, ``/tools set Bash,Read`` restricts, ``/tools reset`` reverts."""
    from ..cogs.session_manage import KNOWN_TOOLS, SETTING_ALLOWED_TOOLS

    repo = ctx.service("settings_repo")
    if repo is None:
        return CommandReply("This deployment has no settings store.", ok=False)
    action, _, rest = args.strip().partition(" ")
    action = action.lower()
    if action in ("", "show"):
        stored = await repo.get(SETTING_ALLOWED_TOOLS)
        if stored is not None:
            tools = [t.strip() for t in stored.split(",") if t.strip()]
            source = "set with /tools set"
        else:
            tools = _default_tools()
            source = "deployment default (CCDB_ALLOWED_TOOLS)"
        shown = ", ".join(f"`{t}`" for t in tools) if tools else "**no restrictions**"
        return CommandReply(f"🔧 Allowed tools: {shown} — {source}.")
    if action == "reset":
        deleted = await repo.delete(SETTING_ALLOWED_TOOLS)
        if not deleted:
            return CommandReply("🔧 No override was set — already using the deployment default.")
        return CommandReply("🔧 Reverted to the deployment default.")
    if action == "set":
        tools = [t.strip() for t in rest.replace(" ", ",").split(",") if t.strip()]
        unknown = [t for t in tools if t not in KNOWN_TOOLS]
        if not tools or unknown:
            return CommandReply(
                f"Choose from: {', '.join(KNOWN_TOOLS)}"
                + (f" (unknown: {', '.join(unknown)})" if unknown else ""),
                ok=False,
            )
        await repo.set(SETTING_ALLOWED_TOOLS, ",".join(dict.fromkeys(tools)))
        return CommandReply(f"🔧 Allowed tools set to {', '.join(f'`{t}`' for t in tools)}.")
    return CommandReply("Usage: `/tools [show|set <tool,…>|reset]`", ok=False)


# --- /worktrees --------------------------------------------------------------


def _active_ids(ctx: CommandContext) -> set[int]:
    registry = ctx.service("session_registry")
    if registry is None:
        return set()
    return {s.thread_id for s in registry.list_active()}


async def worktrees_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/worktrees`` lists; ``/worktrees cleanup [dry-run]`` removes the clean orphaned ones."""
    from ..worktree import _is_clean

    manager = ctx.service("worktree_manager")
    if manager is None:
        return CommandReply("Worktree management is not configured here.", ok=False)
    words = args.lower().split()
    if not words or words == ["list"]:
        found = await asyncio.to_thread(manager.find_session_worktrees)
        if not found:
            return CommandReply("🌲 No session worktrees.")
        lines = [f"🌲 **Session worktrees** ({len(found)})"]
        for wt in found:
            clean = await asyncio.to_thread(_is_clean, wt.path)
            state = "clean" if clean else "⚠️ dirty"
            lines.append(f"`wt-{wt.thread_id}` `{wt.branch}` — {state}")
        return CommandReply("\n".join(lines))
    if words[0] != "cleanup" or any(w not in ("dry-run", "--dry-run") for w in words[1:]):
        return CommandReply("Usage: `/worktrees [list|cleanup [dry-run]]`", ok=False)
    active = _active_ids(ctx)
    if len(words) > 1:
        found = await asyncio.to_thread(manager.find_session_worktrees)
        would: list[str] = []
        for wt in found:
            if wt.thread_id in active:
                continue
            if await asyncio.to_thread(_is_clean, wt.path):
                would.append(f"`{wt.path}`")
        body = "\n".join(would) or "nothing"
        return CommandReply(f"🌲 Dry run — would remove:\n{body}")
    results = await asyncio.to_thread(manager.cleanup_orphaned, active)
    removed = [r for r in results if r.removed]
    kept = [r for r in results if not r.removed and r.reason != "session is still active"]
    lines = [f"🌲 Removed {len(removed)} worktree(s)."]
    lines += [f"✅ `{r.path}`" for r in removed]
    lines += [f"⏭️ `{r.path}` — {r.reason}" for r in kept]
    return CommandReply("\n".join(lines))


# --- /queue ------------------------------------------------------------------


async def queue_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/queue`` shows the slot queue; ``/queue next|later|pause [key]`` steers it."""
    from ..session_slots import SlotActionError, get_session_slots

    slots = get_session_slots()
    if slots is None:
        return CommandReply("No session limit is configured, so nothing ever waits.")
    action, _, target = args.strip().lower().partition(" ")
    if not action:
        snapshot = slots.snapshot()
        running = [i for i in snapshot if i.running]
        lines = [f"🚦 **Session slots** — {len(running)}/{slots.max_slots} running"]
        for info in snapshot:
            where = "▶️" if info.running else f"{info.position}."
            lines.append(f"{where} {info.label or info.thread_key} (`{info.thread_key}`)")
        lines.append("Steer with `/queue next|later|pause [key]` (default: this conversation).")
        return CommandReply("\n".join(lines))
    key_text = target.strip() or (str(ctx.thread_key) if ctx.thread_key is not None else "")
    if action not in ("next", "later", "pause") or not key_text.isdigit():
        return CommandReply("Usage: `/queue [next|later|pause [conversation key]]`", ok=False)
    key = int(key_text)
    try:
        if action == "next":
            slots.prioritize(key)
            return CommandReply(f"⏫ `{key}` will start next.")
        if action == "later":
            slots.defer(key)
            return CommandReply(f"⏬ `{key}` will let the others go first.")
        await slots.pause(key)
    except SlotActionError as exc:
        return CommandReply(f"⚠️ {exc}", ok=False)
    return CommandReply(f"⏸️ Pausing `{key}`; it resumes once the waiting ones are through.")


# --- /search -----------------------------------------------------------------


async def search_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/search <words> [--body]`` — find a past conversation by summary or transcript."""
    from claude_code_core.thread_search import run_thread_search
    from claude_code_core.transcript_search import default_transcripts_root

    repo = ctx.service("session_repo")
    if repo is None:
        return CommandReply("This deployment has no session store.", ok=False)
    words = args.split()
    body = "--body" in words
    query = " ".join(w for w in words if w != "--body").strip()
    if not query:
        return CommandReply("Usage: `/search <words> [--body]`", ok=False)
    results = await run_thread_search(
        session_repo=repo,
        query=query,
        limit=_SEARCH_LIMIT,
        include_body=body,
        transcripts_root=default_transcripts_root(),
    )
    if not results:
        hint = "" if body else " Add `--body` to search whole conversations."
        return CommandReply(f"🔎 Nothing found for “{query}”.{hint}")
    lines = [f"🔎 **{len(results)} match(es)** for “{query}”"]
    for hit in results:
        title = (hit.summary or "(no summary)")[:70]
        snippet = f" — …{hit.snippet[:80]}…" if hit.snippet else ""
        lines.append(f"`{hit.thread_id}` {title} · {hit.last_used_at or '?'}{snippet}")
    return CommandReply("\n".join(lines))


# --- /ollama -----------------------------------------------------------------


def _caps(model: Any) -> str:
    from ..cogs.ollama_command import _caps as caps

    return caps(model)


async def ollama_command(ctx: CommandContext, args: str) -> CommandReply:
    """``/ollama [list|ps|show <m>|pull <m>|rm <m>|use <m>]`` for the ``local`` backend."""
    from claude_code_core.local_backend import LocalModelConfig, validate_ollama_model_name
    from claude_code_core.ollama_client import (
        OllamaError,
        list_models,
        running_models,
        server_version,
        show_model,
    )

    config = ctx.extras.get("local_config") or LocalModelConfig.from_env()
    base = config.base_url
    action, _, rest = args.strip().partition(" ")
    action = action.lower() or "status"
    model = rest.strip()
    try:
        if action == "status":
            version = await server_version(base)
            loaded = await running_models(base)
            names = ", ".join(m.name for m in loaded) or "nothing loaded"
            return CommandReply(f"🦙 Ollama {version} at `{base}` — {names}.")
        if action == "list":
            models = await list_models(base)
            if not models:
                return CommandReply("No models installed. `/ollama pull <model>` installs one.")
            lines = ["🦙 **Installed models**"]
            lines += [
                f"`{m.name}` {m.size_gb:.1f}G {m.parameter_size} — {_caps(m)}" for m in models
            ]
            return CommandReply("\n".join(lines))
        if action == "ps":
            loaded = await running_models(base)
            if not loaded:
                return CommandReply("Nothing is loaded; the next local turn pays the load time.")
            lines = ["🦙 **Loaded now**"]
            lines += [f"`{m.name}` {m.size_gb:.1f}G, {m.gpu_percent}% on GPU" for m in loaded]
            return CommandReply("\n".join(lines))
        if action not in ("show", "pull", "rm", "use"):
            return CommandReply("Usage: `/ollama [list|ps|show|pull|rm|use] [model]`", ok=False)
        name = validate_ollama_model_name(model)
        if action == "show":
            detail = await show_model(base, name)
            tools = "" if detail.supports_tools else " ⚠️ no tool calling (Codex needs it)"
            return CommandReply(
                f"🔎 `{detail.name}` — {detail.family or '?'}, {detail.parameter_size or '?'}, "
                f"{detail.quantization or '?'}; capabilities: "
                f"{', '.join(detail.capabilities) or 'none'}{tools}"
            )
        if action == "pull":
            return await _pull(ctx, base, name)
        if action == "rm":
            return await _remove(ctx, base, name, config)
        return await _use(ctx, base, name)
    except (OllamaError, ValueError) as exc:
        return CommandReply(f"❌ {exc}", ok=False)


async def _selected(ctx: CommandContext, config: Any) -> str | None:
    settings = ctx.service("backend_settings")
    if settings is None:
        return config.model
    return await settings.current_model(_LOCAL, ctx.thread_key) or config.model


async def _remove(ctx: CommandContext, base: str, name: str, config: Any) -> CommandReply:
    from claude_code_core.ollama_client import delete_model

    if name == await _selected(ctx, config):
        return CommandReply(
            f"❌ `{name}` is the model the `local` backend uses. Choose another first.", ok=False
        )
    await delete_model(base, name)
    return CommandReply(f"🗑️ Deleted `{name}`.")


async def _use(ctx: CommandContext, base: str, name: str) -> CommandReply:
    """Select an installed model for the ``local`` backend in this conversation."""
    from claude_code_core.ollama_client import list_models

    settings = ctx.service("backend_settings")
    if settings is None or ctx.thread_key is None:
        return CommandReply("Run `/ollama use` inside a conversation.", ok=False)
    installed = await list_models(base)
    match = next((m for m in installed if m.name == name), None)
    if match is None:
        return CommandReply(f"❌ `{name}` is not installed. `/ollama pull {name}` first.", ok=False)
    await settings.set_model(_LOCAL, name, thread_id=ctx.thread_key)
    warn = "" if match.supports_tools else "\n⚠️ It does not advertise tool calling."
    return CommandReply(f"🧠 `local` uses `{name}` in this conversation from the next turn.{warn}")


async def _pull(ctx: CommandContext, base: str, name: str) -> CommandReply:
    """Download in the background and report in the conversation when it ends."""
    from claude_code_core.ollama_client import pull_model

    post: Post | None = ctx.extras.get("post")
    if post is None:
        return CommandReply("This screen cannot report a long download back.", ok=False)

    async def run() -> None:
        try:
            await pull_model(base, name)
            text = f"✅ Pulled `{name}`. Select it with `/ollama use {name}`."
        except Exception as exc:  # noqa: BLE001 - reported to the person, logged
            logger.warning("Ollama pull failed for %s", name, exc_info=True)
            text = f"❌ Pull failed for `{name}`: {str(exc)[:300] or type(exc).__name__}"
        try:
            await post(text)
        except Exception:
            logger.exception("Could not report the Ollama pull result")

    task = asyncio.create_task(run(), name=f"ollama-pull-{name}")
    _BACKGROUND.add(task)
    task.add_done_callback(_BACKGROUND.discard)
    return CommandReply(f"📦 Pulling `{name}`. I'll post here when it finishes.")


_BACKGROUND: set[asyncio.Task[None]] = set()
