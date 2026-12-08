"""WebhookTriggerCog — Webhook message → Claude Code task execution.

Generic pattern for triggering Claude Code runs via Discord webhooks.
Useful for CI/CD pipelines (e.g. GitHub Actions → Discord → Claude Code).

Without Discord no webhook message can arrive. A trigger can instead be fired
by new upstream commits (``upstream_trigger``), which AutoUpgradeCog announces
when it polls a git checkout, or directly through :meth:`WebhookTriggerCog.fire`.
Those runs open a conversation on the deployment's primary frontend (the
Console when Discord is off).

Security design:
- Only processes messages with a webhook_id (ignores regular users and bots)
- Optional webhook_id allowlist for stricter access control
- Prompts are defined server-side (webhook payload only selects which trigger)
- Per-prefix asyncio.Lock prevents concurrent runs of the same trigger
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import aiohttp
import discord
from discord.ext import commands

from ..auto_close import KIND_TRIGGER, Closure, close_system_thread
from ..cogs._run_helper import run_claude_with_config
from ..cogs.headless_backend import build_headless_runner
from ..cogs.run_config import RunConfig
from ..concurrency import SessionRegistry
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

if TYPE_CHECKING:
    from claude_code_core.backend import SessionBackend
    from claude_code_core.frontend import SessionFrontend

    from ..backend_factory import BackendFactory
    from ..backend_settings import BackendSettings
    from .auto_upgrade import UpstreamAdvance

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WebhookTrigger:
    """Configuration for a single webhook trigger.

    Attributes:
        prompt: The Claude Code prompt to execute when triggered.
        working_dir: Override ClaudeRunner's working directory.
        timeout: Override ClaudeRunner's timeout in seconds.
        allowed_tools: Override ClaudeRunner's allowed tools list.
        dangerously_skip_permissions: Whether to skip Claude Code permission checks.
    """

    prompt: str
    working_dir: str | None = None
    timeout: int = 300
    allowed_tools: list[str] | None = None
    dangerously_skip_permissions: bool = True
    permission_mode: str | None = None


class WebhookTriggerCog(commands.Cog):
    """Cog that executes Claude Code tasks in response to Discord webhook messages.

    Each trigger is identified by a message prefix (e.g. "🔄 docs-sync").
    The prompt is defined server-side — the webhook only selects which trigger to fire.

    Args:
        bot: The Discord bot instance.
        runner: Base ClaudeRunner to clone for each trigger execution.
        triggers: Mapping of prefix string → WebhookTrigger configuration.
        allowed_webhook_ids: Optional set of allowed Discord webhook IDs.
            If None, all webhooks are accepted.
        channel_ids: Optional set of channel IDs to listen in.
            If None, listens in all channels.
        frontend: Where runs fired without a Discord message open their
            conversation (``components.frontend``). Needed for :meth:`fire`.
        upstream_trigger: Prefix of the trigger to fire when AutoUpgradeCog's
            poll reports new upstream commits. None (default) ignores that event.
        upstream_skip_prefixes: Commit subject prefixes that are not new work
            (e.g. ``"[docs-sync]"``, so docs-sync does not re-fire on its own
            merge). The trigger fires only when some new commit's subject
            starts with none of them.
    """

    def __init__(
        self,
        bot: commands.Bot,
        runner: SessionBackend,
        triggers: dict[str, WebhookTrigger],
        allowed_webhook_ids: set[int] | None = None,
        channel_ids: set[int] | None = None,
        registry: SessionRegistry | None = None,
        backend_factory: BackendFactory | None = None,
        backend_settings: BackendSettings | None = None,
        frontend: SessionFrontend | None = None,
        upstream_trigger: str | None = None,
        upstream_skip_prefixes: tuple[str, ...] = (),
    ) -> None:
        if upstream_trigger is not None and upstream_trigger not in triggers:
            raise ValueError(f"upstream_trigger {upstream_trigger!r} is not one of the triggers")
        self._frontend = frontend
        self._upstream_trigger = upstream_trigger
        self._upstream_skip_prefixes = upstream_skip_prefixes
        self.bot = bot
        self.runner = runner
        self.triggers = triggers
        self.allowed_webhook_ids = allowed_webhook_ids
        self.channel_ids = channel_ids
        self._registry = registry or getattr(bot, "session_registry", None)
        self._backend_factory = backend_factory
        self._backend_settings = backend_settings
        self._locks: dict[str, asyncio.Lock] = {prefix: asyncio.Lock() for prefix in triggers}
        self._active_count: int = 0

    async def cog_load(self) -> None:
        """Say which triggers can never fire in a deployment without Discord."""
        if getattr(self.bot, "headless", False) is not True:
            return
        if self._frontend is None:
            unreachable = list(self.triggers)
        else:
            unreachable = [p for p in self.triggers if p != self._upstream_trigger]
        if unreachable:
            logger.warning(
                "WebhookTriggerCog: running without Discord, so no webhook message can fire %s%s",
                ", ".join(repr(p) for p in unreachable),
                "" if self._frontend is None else " (only fire() can)",
            )

    @property
    def active_count(self) -> int:
        """Number of currently running webhook-triggered Claude sessions."""
        return self._active_count

    @commands.Cog.listener()
    async def on_ccdb_upstream_advanced(self, advance: UpstreamAdvance) -> None:
        """Fire ``upstream_trigger`` for new upstream commits that are not our own."""
        prefix = self._upstream_trigger
        if prefix is None:
            return
        skip = self._upstream_skip_prefixes
        work = [s for s in advance.subjects if not (skip and s.startswith(skip))]
        if not work:
            logger.info(
                "Upstream moved to %s with only skipped commits; %r not fired",
                advance.new_sha[:12],
                prefix,
            )
            return
        listed = "\n".join(f"- {s}" for s in work)
        context = (
            "\n\n## Commits merged since the last run\n\n"
            f"Range: `{advance.old_sha}..{advance.new_sha}`. Analyse this range "
            f"rather than only the last commit.\n{listed}\n"
        )
        await self.fire(prefix, context=context)

    async def fire(self, prefix: str, *, context: str | None = None) -> bool:
        """Run trigger *prefix* without a Discord message, in a new conversation.

        *context* is appended to the trigger's prompt. Returns False when the
        trigger is unknown, already running, or there is no frontend to open a
        conversation on; True once the run has finished (successfully or not).
        """
        trigger = self.triggers.get(prefix)
        if trigger is None:
            logger.warning("WebhookTriggerCog: no trigger %r to fire", prefix)
            return False
        if self._frontend is None:
            logger.warning("WebhookTriggerCog: cannot fire %r without a frontend", prefix)
            return False
        lock = self._locks[prefix]
        if lock.locked():
            logger.info("WebhookTriggerCog: %r is already running; skipped", prefix)
            return False
        async with lock:
            surface = await self._frontend.create_surface(parent_id="webhook-trigger", title=prefix)
            thread_key = surface.thread_key
            logger.info("WebhookTriggerCog: fired %r in conversation %s", prefix, thread_key)
            runner = await self._build_runner(thread_key, trigger)
            self._active_count += 1
            try:
                session_id = await run_claude_with_config(
                    RunConfig(
                        surface=surface,
                        runner=runner,
                        repo=None,
                        prompt=trigger.prompt + (context or ""),
                        session_id=None,
                        status=None,
                        registry=self._registry,
                        backend_settings=self._backend_settings,
                    )
                )
            finally:
                self._active_count -= 1
            if session_id:
                await _close_if_allowed(thread_key, prefix)
            else:
                logger.warning("WebhookTriggerCog: the %r run ended without a session", prefix)
        return True

    async def _build_runner(self, thread_id: int, trigger: WebhookTrigger) -> SessionBackend:
        return await build_headless_runner(
            self.runner,
            factory=self._backend_factory,
            settings=self._backend_settings,
            thread_id=thread_id,
            working_dir=trigger.working_dir,
            timeout_seconds=trigger.timeout,
            allowed_tools=trigger.allowed_tools,
            permission_mode=trigger.permission_mode,
            dangerously_skip_permissions=trigger.dangerously_skip_permissions,
        )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Handle incoming messages, filtering for webhook triggers."""
        if not message.webhook_id:
            return

        if (
            self.allowed_webhook_ids is not None
            and message.webhook_id not in self.allowed_webhook_ids
        ):
            return

        if self.channel_ids is not None and message.channel.id not in self.channel_ids:
            return

        content = message.content.strip()
        matched_prefix: str | None = None
        matched_trigger: WebhookTrigger | None = None

        for prefix, trigger in self.triggers.items():
            if content == prefix or content.startswith(prefix):
                matched_prefix = prefix
                matched_trigger = trigger
                break

        if matched_prefix is None or matched_trigger is None:
            return

        logger.info(
            "Webhook trigger matched: prefix=%r, webhook_id=%d",
            matched_prefix,
            message.webhook_id,
        )

        lock = self._locks[matched_prefix]
        if lock.locked():
            await message.reply(f"⏳ `{matched_prefix}` is already running. Skipping.")
            return

        async with lock:
            await self._execute_trigger(message, matched_prefix, matched_trigger)

    async def _execute_trigger(
        self,
        message: discord.Message,
        prefix: str,
        trigger: WebhookTrigger,
    ) -> None:
        """Execute a matched trigger via Claude Code."""
        thread = await message.create_thread(
            name=prefix[:100],
            auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
        )

        runner = await self._build_runner(thread.id, trigger)

        self._active_count += 1
        try:
            session_id = await run_claude_with_config(
                RunConfig(
                    thread=thread,
                    runner=runner,
                    repo=None,
                    prompt=trigger.prompt,
                    session_id=None,
                    status=None,
                    registry=self._registry,
                    backend_settings=self._backend_settings,
                )
            )

            if session_id:
                await _close_if_allowed(thread.id, prefix)
            reaction = "✅" if session_id else "❌"
            try:
                await message.add_reaction(reaction)
            except (discord.HTTPException, aiohttp.ClientError):
                logger.debug("Discord client closed before completion reaction", exc_info=True)
            except RuntimeError as exc:
                if str(exc) != "Session is closed":
                    raise
                logger.debug("Discord session closed before completion reaction", exc_info=True)
        finally:
            self._active_count -= 1


async def _close_if_allowed(thread_id: int, prefix: str) -> None:
    """Close a finished trigger thread when the operator enabled it (#1753).

    A trigger fires on every merge, so its threads would otherwise pile up as
    completion candidates. ccdb still keeps the thread open while it has an
    active wait or an open decision request; a failed run never gets here.
    """
    await close_system_thread(
        thread_id,
        Closure(kind=KIND_TRIGGER, reason=f"the `{prefix}` run finished"),
    )
