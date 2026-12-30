"""AutoUpgradeCog — Webhook-triggered package upgrade + optional restart.

Generic pattern for auto-upgrading a pip/uv package when a webhook fires.
Typical use: upstream library pushes a new release → CI sends webhook → bot upgrades itself.

The upgrade is a core event (ADR-0040): ``upgrade.requested`` on the
:mod:`claude_discord.core_events` bus. The Discord webhook message is one way to
raise it; ``POST /api/events`` is another, and a deployment running from a git
checkout also checks the upstream branch itself (:attr:`UpgradeConfig.poll_seconds`;
on by default when the bot runs without Discord). A new upstream range is then
published as ``upstream.advanced`` so other handlers (docs-sync) react to merges
without a webhook either. Progress goes to a conversation on the primary
frontend, so the Ebi AI Console shows it when Discord is off.

Security design:
- Only processes messages with a webhook_id
- Optional webhook_id allowlist
- All commands are hardcoded or from UpgradeConfig — no user input in subprocess args
- Uses create_subprocess_exec (never shell=True)
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version

import discord
from discord import app_commands
from discord.ext import commands

from claude_code_core.async_tasks import cancel_and_wait

from ..auto_close import KIND_UPGRADE, Closure, close_system_thread
from ..core_events import (
    KIND_UPGRADE_REQUESTED,
    KIND_UPSTREAM_ADVANCED,
    CoreEvent,
    event_bus,
    open_event_surface,
)
from ..deploy_policy import restart_paths
from ..message_actions import STYLE_SUCCESS, MessageAction, message_actions
from ..protocols import DrainAware
from ..restart_reservation import ensure_restart_reservation
from ..resumption import forget_after_restart, hold_until_restart
from ..thread_marker import OUTCOME_ACTION, OUTCOME_DONE, OUTCOME_ERROR
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES
from ..thread_status import request_thread_outcome

logger = logging.getLogger(__name__)

# Default timeout for each subprocess step (seconds).
_STEP_TIMEOUT = 120

# Posted when the bot shuts down while a prompt is still waiting for approval.
#: How long a final title change may hold up a restart or shutdown. A rename can
#: sit in a rate-limit sleep for minutes; the restart must not wait for it.
_FINAL_OUTCOME_TIMEOUT = 5.0
#: How the outcome of a run that left a reserved restart behind begins.
_RESTART_RESERVED = "🕒"


async def _mark_outcome(thread: object, outcome: str, *, wait: bool = False) -> None:
    """Show where the upgrade stands in the thread title, the way agent threads do.

    Every upgrade thread has the same name, so without the marker the Console
    cannot tell the one waiting for approval from the finished ones. With
    *wait*, give the rename a moment to land before the process goes away.
    """
    if isinstance(thread, _SurfaceProgress):
        await thread.set_outcome(outcome)
        return
    if not isinstance(thread, discord.Thread):
        return
    task = request_thread_outcome(thread, outcome)
    if wait:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(asyncio.shield(task), _FINAL_OUTCOME_TIMEOUT)


async def _close_if_allowed(thread_id: int, outcome: str) -> bool:
    """Close a finished upgrade thread when the operator enabled it (#1490); True if closed.

    Only outcomes that need nothing from a human qualify; a warning or a
    failure keeps the thread on the human's list.
    """
    if not outcome.startswith(("✅", _RESTART_RESERVED)):
        return False
    verdict = await close_system_thread(
        thread_id,
        Closure(kind=KIND_UPGRADE, reason="the upgrade finished", summary=outcome[:300]),
    )
    return verdict is not None and verdict.close


#: Seconds between upstream checks when polling is on and nothing overrides it.
DEFAULT_POLL_SECONDS = 300
#: The shortest interval accepted, so a typo cannot hammer the git remote.
_MIN_POLL_SECONDS = 30
#: Environment override of the polling interval; ``0`` turns polling off.
POLL_SECONDS_ENV = "CCDB_UPGRADE_POLL_SECONDS"
#: Most commit subjects carried by one ``upstream.advanced`` event.
_MAX_SUBJECTS = 50


class _LogProgress:
    """Stands in for the upgrade thread when there is no conversation to post to."""

    id = 0

    async def send(self, content: str) -> None:
        logger.info("Auto-upgrade: %s", content)


class _SurfaceProgress:
    """Posts upgrade progress into a conversation on any frontend."""

    def __init__(self, surface: object) -> None:
        self._surface = surface
        self.id = int(getattr(surface, "thread_key", 0))

    async def send(self, content: str) -> None:
        await self._surface.send_text(content)  # type: ignore[attr-defined]

    async def set_outcome(self, outcome: str) -> None:
        """Mark the conversation, on a frontend whose conversations can show it."""
        show = getattr(self._surface, "set_outcome", None)
        if show is None:
            return
        try:
            await show(outcome)
        except Exception:
            logger.warning("Could not mark upgrade conversation %d", self.id, exc_info=True)


#: Where upgrade progress goes: a Discord thread, any frontend's conversation, or the log.
_Sink = discord.Thread | _SurfaceProgress | _LogProgress


def _env_poll_seconds() -> int:
    """The interval from :data:`POLL_SECONDS_ENV`, or the default; 0 means off."""
    raw = os.getenv(POLL_SECONDS_ENV, "").strip()
    if not raw:
        return DEFAULT_POLL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        logger.warning(
            "%s=%r is not an integer; polling every %ds",
            POLL_SECONDS_ENV,
            raw,
            DEFAULT_POLL_SECONDS,
        )
        return DEFAULT_POLL_SECONDS
    return _clamp_poll_seconds(value)


def _clamp_poll_seconds(value: int) -> int:
    if value <= 0:
        return 0
    return max(value, _MIN_POLL_SECONDS)


def _thread_ids(raw: str | None) -> list[int]:
    return [int(part) for part in (raw or "").split(",") if part.strip().isdigit()]


def _is_headless(bot: object) -> bool:
    return getattr(bot, "headless", False) is True


#: Settings key holding the thread that asked for the restart now under way. The
#: next process reads it once at startup to say the restart actually happened.
_RESTART_THREAD_KEY = "auto_upgrade.restart_thread_id"
#: Settings key holding the conversations (comma-separated) whose release waits for a
#: reserved restart. They are finished by the process that restart brings up (#2789).
_RESTART_WAITING_KEY = "auto_upgrade.restart_waiting"


_ABANDONED_NOTE = (
    "⏹️ The bot restarted before this was approved, so this request is no longer "
    "waiting — reacting ✅ above does nothing now. Run `/upgrade` if the new release "
    "still needs to be applied."
)


class UpgradeApprovalView(discord.ui.View):
    """A Discord View with a single approval button for upgrade/restart gates.

    Posts to the parent channel (not the upgrade thread) so users can approve
    from the bottom of the channel without scrolling up to find the thread.

    Usage::

        approved = asyncio.Event()
        content = "🔔 Approve restart?"
        view = UpgradeApprovalView(approved_event=approved, bot_id=bot.user.id, content=content)
        channel_msg = await channel.send(content, view=view)
        view.set_message(channel_msg)
        await approved.wait()           # blocks until button clicked

    The same ``approved`` event can be watched in parallel with a reaction loop
    so that *either* a reaction on the thread message *or* clicking this button
    grants approval.

    Call ``bump(channel)`` periodically to re-post the button at the bottom of
    the channel so it stays visible as other messages arrive above it.
    """

    def __init__(
        self,
        *,
        approved_event: asyncio.Event,
        bot_id: int | None = None,
        label: str = "✅ Approve",
        content: str = "",
    ) -> None:
        super().__init__(timeout=None)
        self._event = approved_event
        self._bot_id = bot_id
        self._content = content
        self._message: discord.Message | None = None
        # Override the default label set by the decorator
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.label = label
                break

    def set_message(self, message: discord.Message | None) -> None:
        """Store the message this view is attached to for use by bump()."""
        self._message = message

    async def bump(self, channel: discord.abc.Messageable) -> None:
        """Re-post the approval button as the latest message in the channel.

        Deletes the old button message and sends a new one so the button stays
        accessible as other messages push it up. No-op if already approved.
        """
        if self._event.is_set():
            return
        old_message = self._message
        with contextlib.suppress(discord.HTTPException):
            new_message = await channel.send(self._content, view=self)
            self._message = new_message
        if old_message:
            with contextlib.suppress(discord.HTTPException):
                await old_message.delete()

    @discord.ui.button(label="✅ Approve", style=discord.ButtonStyle.green)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        """Grant approval when any non-bot user clicks the button."""
        if self._bot_id is not None and interaction.user.id == self._bot_id:
            await interaction.response.defer()
            return
        button.disabled = True
        button.label = "✅ Approved"
        await interaction.response.edit_message(view=self)
        self._event.set()
        self.stop()


@dataclass(frozen=True)
class _PendingApproval:
    """An approval prompt whose waiter has not returned yet."""

    thread: discord.Thread
    offered: list[int]
    button: Callable[[], discord.Message | None]


@dataclass(frozen=True)
class UpgradeConfig:
    """Configuration for auto-upgrade behaviour.

    Attributes:
        package_name: The pip/uv package name to upgrade.
        trigger_prefix: Webhook message prefix that triggers the upgrade.
        working_dir: Directory to run upgrade commands in.
        upgrade_command: Custom upgrade command as arg list.
            Defaults to ["uv", "lock", "--upgrade-package", <package_name>].
        sync_command: Custom sync command as arg list.
            Defaults to ["uv", "sync"].
        restart_command: Optional restart command
            (e.g. ["sudo", "systemctl", "restart", "my.service"]).
        allowed_webhook_ids: Optional set of allowed webhook IDs.
        channel_ids: Optional set of channel IDs to listen in.
        step_timeout: Timeout in seconds for each subprocess step.
        restart_approval: If True, wait for a user to react with ✅ before
            restarting. Useful when the bot is updated from within its own
            Discord sessions (self-update pattern). Default: False.
    """

    package_name: str
    trigger_prefix: str = "🔄 upgrade"
    working_dir: str = "."
    upgrade_command: list[str] | None = None
    sync_command: list[str] | None = None
    restart_command: list[str] | None = None
    allowed_webhook_ids: set[int] | None = None
    channel_ids: set[int] | None = None
    step_timeout: int = _STEP_TIMEOUT
    restart_approval: bool = False
    upgrade_approval: bool = False
    """If True, wait for a user to react with ✅ before running any upgrade
    commands. Useful when you want manual control over when updates are applied.
    When False (default), upgrade steps run automatically on webhook trigger."""
    slash_command_enabled: bool = False
    """If True, register a /upgrade slash command that manually triggers the upgrade
    pipeline. Defaults to False so existing bots are unaffected until explicitly opted in.
    When enabled, the command respects upgrade_approval and restart_approval flags."""
    git_checkout: bool = False
    """If True, the bot runs from a git checkout of ``git_branch`` in ``working_dir``.
    The upgrade fetches it and looks at the changed files instead of running the
    upgrade/sync/restart commands: a change that needs no restart (Console static
    files, docs, tests) is fast-forwarded in place and takes effect at once; any
    other change reserves a restart that waits until nobody is using the bot
    (:mod:`claude_discord.restart_reservation`), whose startup script pulls it."""
    git_remote: str = "origin"
    git_branch: str = "main"
    poll_seconds: int | None = None
    """How often the core checks ``git_remote/git_branch`` for new commits (git_checkout only).

    ``None`` (default): only when the bot runs without Discord, where no webhook
    can arrive, every :data:`POLL_SECONDS_ENV` seconds (default
    :data:`DEFAULT_POLL_SECONDS`). ``0``: never. A positive value: always, at
    that interval (at least 30s), alongside the webhook."""


class AutoUpgradeCog(commands.Cog):
    """Cog that auto-upgrades a package when triggered by a Discord webhook.

    Usage::

        config = UpgradeConfig(
            package_name="claude-code-discord-bridge",
            trigger_prefix="🔄 ebibot-upgrade",
            working_dir="/home/user/my-bot",
            restart_command=["sudo", "systemctl", "restart", "my-bot.service"],
        )
        await bot.add_cog(AutoUpgradeCog(bot, config, drain_check=lambda: not active_sessions))

    Args:
        bot: The Discord bot instance.
        config: Upgrade configuration.
        drain_check: Optional callable that returns True when it is safe to restart
            (e.g. no active user sessions). Called repeatedly until True or timeout.
        drain_timeout: Maximum seconds to wait for drain_check to return True.
            After this, the restart proceeds regardless. Default: 300s.
        drain_poll_interval: Seconds between drain_check polls. Default: 10s.
    """

    def __init__(
        self,
        bot: commands.Bot,
        config: UpgradeConfig,
        drain_check: Callable[[], bool] | None = None,
        drain_timeout: int = 300,
        drain_poll_interval: int = 10,
    ) -> None:
        self.bot = bot
        self.config = config
        self._drain_check = drain_check
        self._drain_timeout = drain_timeout
        self._drain_poll_interval = drain_poll_interval
        self._lock = asyncio.Lock()
        # Approval prompts still waiting, by thread id. Lives in memory like the
        # wait itself, so cog_unload can say the prompt is dead before it is.
        self._pending: dict[int, _PendingApproval] = {}
        self._announce_task: asyncio.Task[None] | None = None
        self._poll_task: asyncio.Task[None] | None = None
        self._unsubscribe: Callable[[], None] | None = None
        # The upstream commit the last successful check acted on. None until the
        # first check, which only sets the baseline: a restart must not replay
        # merges that were already handled before it.
        self._seen_upstream: str | None = None

    async def cog_load(self) -> None:
        """Report a restart this cog started in the previous process, once ready.

        Also take ``upgrade.requested`` core events, and check upstream on a
        timer when no webhook can reach this bot.
        """
        self._announce_task = asyncio.create_task(self._announce_when_ready())
        self._unsubscribe = event_bus(self.bot).subscribe(
            KIND_UPGRADE_REQUESTED, self.handle_upgrade_request, owner="AutoUpgradeCog"
        )
        interval = self.poll_interval()
        if interval:
            logger.info(
                "Auto-upgrade: checking %s/%s for new commits every %ds",
                self.config.git_remote,
                self.config.git_branch,
                interval,
            )
            self._poll_task = asyncio.create_task(self._poll_loop(interval))
        elif _is_headless(self.bot):
            logger.warning(
                "Auto-upgrade: running without Discord and %s, so only POST /api/events "
                "(kind %s) can start an upgrade.",
                f"{POLL_SECONDS_ENV}=0 or poll_seconds=0"
                if self.config.git_checkout
                else "not from a git checkout (git_checkout=False)",
                KIND_UPGRADE_REQUESTED,
            )

    def poll_interval(self) -> int:
        """Seconds between upstream checks; 0 when this Cog does not check."""
        if not self.config.git_checkout:
            return 0
        if self.config.poll_seconds is not None:
            return _clamp_poll_seconds(self.config.poll_seconds)
        if not _is_headless(self.bot):
            return 0
        return _env_poll_seconds()

    async def _poll_loop(self, interval: int) -> None:
        await self.bot.wait_until_ready()
        while True:
            try:
                await self.check_upstream()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Auto-upgrade: upstream check failed")
            await asyncio.sleep(interval)

    async def check_upstream(self) -> str | None:
        """Fetch upstream; if it moved since the last check, apply it.

        The core's own source of the upgrade event. The first check after
        startup only records the baseline (and quietly applies anything the
        checkout is behind by). Each later range opens a conversation on the
        primary frontend, runs the checkout pipeline there, and is published as
        ``upstream.advanced``. Returns the outcome, or None when nothing was
        done (no new commit, another upgrade running, a git step failed: the
        next check retries).
        """
        if self._lock.locked():
            return None
        remote, branch = self.config.git_remote, self.config.git_branch
        upstream = f"{remote}/{branch}"
        async with self._lock:
            if await self._git_lines("fetch", "--quiet", remote, branch) is None:
                return None
            head = await self._git_lines("rev-parse", upstream)
            if not head or head[0] == self._seen_upstream:
                return None
            sha, previous = head[0], self._seen_upstream
            if previous is None:
                outcome = await self._update_checkout(_LogProgress())
                if outcome is None:
                    return None  # only the log heard; retry on the next check
            else:
                # A failure here was reported in a conversation; retrying every
                # interval would open one per check. The next merge, or an
                # upgrade.requested event, tries again.
                outcome = await self._run_checkout_pipeline(await self._open_progress(), None)
            self._seen_upstream = sha
        logger.info("Auto-upgrade: %s is now %s: %s", upstream, sha[:12], outcome)
        if previous is not None:
            subjects = await self._git_lines(
                "log", f"--max-count={_MAX_SUBJECTS}", "--format=%s", f"{previous}..{sha}"
            )
            event_bus(self.bot).publish(
                CoreEvent(
                    kind=KIND_UPSTREAM_ADVANCED,
                    name=upstream,
                    data={"old_sha": previous, "new_sha": sha, "subjects": list(subjects or ())},
                    source="upstream-check",
                )
            )
        return outcome

    async def handle_upgrade_request(self, event: CoreEvent) -> None:
        """Apply upstream now: the ``upgrade.requested`` core event.

        A Discord webhook message (``event.origin``) keeps its old behaviour:
        the thread opens under it and it gets the ✅/❌ reaction. Any other
        source gets a conversation on the primary frontend.
        """
        origin = event.origin if isinstance(event.origin, discord.Message) else None
        if self._lock.locked():
            if origin is not None:
                await origin.reply("⏳ Upgrade is already running. Skipping.")
            else:
                logger.info("Auto-upgrade already running; %s request skipped", event.source)
            return
        async with self._lock:
            if origin is not None:
                await self._run_upgrade(origin)
                return
            progress = await self._open_progress()
            if self.config.git_checkout:
                await self._run_checkout_pipeline(progress, None)
            else:
                await self._run_pipeline(progress, None)

    async def _open_progress(self) -> _SurfaceProgress | _LogProgress:
        surface = await open_event_surface(self.bot, self.config.trigger_prefix)
        return _LogProgress() if surface is None else _SurfaceProgress(surface)

    async def _announce_when_ready(self) -> None:
        await self.bot.wait_until_ready()
        await self.announce_restart()

    async def announce_restart(self) -> None:
        """Post "restarted" in the upgrade thread whose restart brought this process up.

        Without it the thread ends at "🔄 Restarting..." and nobody can tell
        from the thread whether the new process ever came back. The key is
        removed before posting so a reconnect never repeats the notice.
        """
        settings = getattr(self.bot, "settings_repo", None)
        if settings is None:
            return
        thread_ids: list[int] = []
        for key in (_RESTART_THREAD_KEY, _RESTART_WAITING_KEY):
            try:
                raw = await settings.get(key)
                if raw is not None:
                    await settings.delete(key)
                    thread_ids += _thread_ids(raw)
            except Exception:
                logger.warning("Could not read the pending restart notice", exc_info=True)
        for thread_id in dict.fromkeys(thread_ids):
            forget_after_restart(thread_id)
            try:
                await self._announce_in(thread_id, self._restarted_text())
            except Exception:
                logger.warning("Restart notice for %d failed", thread_id, exc_info=True)

    async def _announce_in(self, thread_id: int, text: str) -> None:
        if _is_headless(self.bot):
            await self._announce_on_surface(thread_id, text)
            return
        try:
            channel = self.bot.get_channel(thread_id) or await self.bot.fetch_channel(thread_id)
            await channel.send(text)  # type: ignore[union-attr]
        except discord.HTTPException:
            logger.info("Could not post the restart notice to thread %d", thread_id)
            return
        logger.info("Restart notice posted to thread %d", thread_id)
        await _mark_outcome(channel, OUTCOME_DONE)
        await _close_if_allowed(thread_id, text)

    async def _announce_on_surface(self, thread_id: int, text: str) -> None:
        """Post the restart notice through the router (no Discord login here)."""
        router = getattr(self.bot, "frontend_router", None)
        surface = None
        if router is not None:
            try:
                surface = await router.resolve_surface(thread_id)
            except Exception:
                logger.debug("Could not resolve conversation %d", thread_id, exc_info=True)
        if surface is None:
            logger.info("%s (conversation %d is not reachable)", text, thread_id)
            return
        await surface.send_text(text)
        logger.info("Restart notice posted to conversation %d", thread_id)
        await _SurfaceProgress(surface).set_outcome(OUTCOME_DONE)
        await _close_if_allowed(thread_id, text)

    def _restarted_text(self) -> str:
        name = self.config.package_name
        try:
            return f"✅ Restarted — now running {name} v{package_version(name)}."
        except PackageNotFoundError:
            return "✅ Restarted."

    async def _remember_restart(self, thread: _Sink) -> None:
        settings = getattr(self.bot, "settings_repo", None)
        if settings is None:
            return
        try:
            await settings.set(_RESTART_THREAD_KEY, str(thread.id))
        except Exception:
            # The notice is a courtesy; it must never stand in the way of the restart.
            logger.warning("Could not record the restart thread", exc_info=True)

    async def cog_unload(self) -> None:
        """Close every approval prompt that the shutdown is about to orphan.

        The wait is an in-memory coroutine: once the process exits, the ✅
        reaction, the channel button and the console action all lead nowhere,
        while the thread still reads as if it is waiting.
        """
        if self._announce_task is not None:
            self._announce_task.cancel()
        if self._poll_task is not None:
            self._poll_task.cancel()
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        pending, self._pending = list(self._pending.values()), {}
        for entry in pending:
            message_actions.clear(*entry.offered)
            button = entry.button()
            if button is not None:
                with contextlib.suppress(discord.HTTPException):
                    await button.delete()
            try:
                await entry.thread.send(_ABANDONED_NOTE)
            except discord.HTTPException:
                logger.info("Could not close approval prompt in thread %d", entry.thread.id)
            # Nothing is left to approve; the next release opens a new thread.
            await _mark_outcome(entry.thread, OUTCOME_DONE, wait=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Handle upgrade trigger messages."""
        if not message.webhook_id:
            return

        if (
            self.config.allowed_webhook_ids is not None
            and message.webhook_id not in self.config.allowed_webhook_ids
        ):
            return

        if (
            self.config.channel_ids is not None
            and message.channel.id not in self.config.channel_ids
        ):
            return

        if message.content.strip() != self.config.trigger_prefix:
            return

        logger.info("Auto-upgrade trigger received: %r", self.config.trigger_prefix)
        # The webhook is one way to raise the core event; handled in place so the
        # thread opens under the message and the reaction lands on it.
        await self.handle_upgrade_request(
            CoreEvent(
                kind=KIND_UPGRADE_REQUESTED,
                name=self.config.trigger_prefix,
                source="discord",
                origin=message,
            )
        )

    @app_commands.command(name="upgrade", description="Manually trigger a package upgrade")
    async def upgrade_command(self, interaction: discord.Interaction) -> None:
        """Slash command entry point for manual upgrades.

        Only active when config.slash_command_enabled=True. Requires no webhook —
        any authorised user can trigger the upgrade from Discord directly.
        The same upgrade_approval / restart_approval safety gates apply.
        """
        if not self.config.slash_command_enabled:
            await interaction.response.send_message(
                "⚠️ Slash command upgrades are not enabled for this bot.",
                ephemeral=True,
            )
            return

        if self._lock.locked():
            await interaction.response.send_message(
                "⏳ Upgrade is already running. Please wait.",
                ephemeral=True,
            )
            return

        channel = interaction.channel
        # Resolve the text channel to create the upgrade thread in.
        # Works from both a TextChannel and a Thread (use the thread's parent).
        if isinstance(channel, discord.TextChannel):
            text_channel: discord.TextChannel = channel
        elif isinstance(channel, discord.Thread) and isinstance(
            channel.parent, discord.TextChannel
        ):
            text_channel = channel.parent
        else:
            await interaction.response.send_message(
                "⚠️ This command can only be used in a text channel or thread.",
                ephemeral=True,
            )
            return

        await interaction.response.defer()

        async with self._lock:
            thread = await text_channel.create_thread(
                name=self.config.trigger_prefix[:100],
                auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
            )
            await self._run_pipeline(thread, status_target=None)

    async def _run_upgrade(self, trigger_message: discord.Message) -> None:
        """Execute the upgrade pipeline triggered by a webhook message."""
        thread = await trigger_message.create_thread(
            name=self.config.trigger_prefix[:100],
            auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
        )
        await self._run_pipeline(thread, status_target=trigger_message)

    async def _run_pipeline(
        self,
        thread: _Sink,
        status_target: discord.Message | None,
    ) -> None:
        """Core upgrade pipeline: approve → upgrade → sync → restart.

        Args:
            thread: Discord thread to post progress updates into.
            status_target: Message to add ✅/❌ reaction to on completion/failure.
                           None when triggered via slash command (no message to react to).
        """
        if self.config.git_checkout:
            await self._run_checkout_pipeline(thread, status_target)
            return
        if (self.config.upgrade_approval or self.config.restart_approval) and not isinstance(
            thread, discord.Thread
        ):
            # Approval is a Discord reaction or button today; without one the
            # pipeline would wait forever (#1845 brings commands to every frontend).
            await thread.send(
                "⏸️ This upgrade needs approval, which can only be given in Discord. "
                "Run `/upgrade` there, or turn off upgrade_approval/restart_approval."
            )
            return
        try:
            # Step 0: Optional upgrade approval before any subprocess runs
            if self.config.upgrade_approval and isinstance(thread, discord.Thread):
                await self._wait_for_approval(
                    status_target,
                    thread,
                    prompt=(
                        f"📦 New release of **{self.config.package_name}** detected. "
                        "React ✅ on this message to start the upgrade."
                    ),
                )

            # Step 1: Upgrade package
            upgrade_cmd = self.config.upgrade_command or [
                "uv",
                "lock",
                "--upgrade-package",
                self.config.package_name,
            ]
            ok = await self._run_step(thread, "upgrade", upgrade_cmd)
            if not ok:
                if status_target is not None:
                    await status_target.add_reaction("❌")
                await _mark_outcome(thread, OUTCOME_ERROR)
                return

            # Step 2: Sync dependencies
            sync_cmd = self.config.sync_command or ["uv", "sync"]
            ok = await self._run_step(thread, "sync", sync_cmd)
            if not ok:
                if status_target is not None:
                    await status_target.add_reaction("❌")
                await _mark_outcome(thread, OUTCOME_ERROR)
                return

            # Step 3: Optional restart
            if self.config.restart_command:
                if self.config.restart_approval and isinstance(thread, discord.Thread):
                    await self._wait_for_approval(status_target, thread)
                # Snapshot active sessions BEFORE drain so we can resume them after restart.
                active_thread_ids = self._collect_active_thread_ids()
                await self._drain(thread)
                await self._mark_sessions_for_resume(active_thread_ids, thread)
                await self._restart(status_target, thread)
            else:
                if status_target is not None:
                    await status_target.add_reaction("✅")
                done_text = "✅ Upgrade complete (no restart configured)."
                await thread.send(done_text)
                await _mark_outcome(thread, OUTCOME_DONE)
                await _close_if_allowed(thread.id, done_text)

        except discord.NotFound:
            # The thread was deleted mid-pipeline (e.g. swept while awaiting approval).
            logger.info("Upgrade thread %d no longer exists; aborting pipeline", thread.id)
        except TimeoutError:
            await self._report_failure(thread, status_target, "❌ Step timed out.")
        except Exception:
            logger.exception("Auto-upgrade error")
            await self._report_failure(
                thread, status_target, "❌ Upgrade failed with an unexpected error."
            )

    async def _run_checkout_pipeline(
        self,
        thread: _Sink,
        status_target: discord.Message | None,
    ) -> str | None:
        """Fetch the checkout; apply restart-free changes now, reserve a quiet restart otherwise.

        Returns the outcome posted, or None when the pipeline failed (reported).
        """
        try:
            outcome = await self._update_checkout(thread)
        except discord.NotFound:
            logger.info("Upgrade thread %d no longer exists; aborting pipeline", thread.id)
            return None
        except TimeoutError:
            await self._report_failure(thread, status_target, "❌ Step timed out.")
            return None
        except Exception:
            logger.exception("Auto-upgrade error")
            await self._report_failure(
                thread, status_target, "❌ Upgrade failed with an unexpected error."
            )
            return None
        if outcome is None:
            await self._report_failure(thread, status_target, "❌ Could not update the checkout.")
            return None
        await thread.send(outcome)
        if status_target is not None:
            await status_target.add_reaction("✅")
        closed = not isinstance(thread, _LogProgress) and await _close_if_allowed(
            thread.id, outcome
        )
        waits = outcome.startswith(_RESTART_RESERVED) and not closed
        if not (waits and await self._finish_after_restart(thread)):
            await _mark_outcome(thread, OUTCOME_DONE)
        return outcome

    async def _finish_after_restart(self, thread: _Sink) -> bool:
        """Leave *thread* open until the reserved restart; False when that cannot be recorded."""
        settings = getattr(self.bot, "settings_repo", None)
        if settings is None or isinstance(thread, _LogProgress):
            return False
        try:
            waiting = _thread_ids(await settings.get(_RESTART_WAITING_KEY))
            if thread.id not in waiting:
                ids = ",".join(str(i) for i in [*waiting, thread.id])
                await settings.set(_RESTART_WAITING_KEY, ids)
        except Exception:
            logger.warning("Could not record the thread waiting for a restart", exc_info=True)
            return False
        hold_until_restart(thread.id)
        return True

    async def _update_checkout(self, thread: _Sink) -> str | None:
        """The message to post, or None when a git step failed (already reported)."""
        remote, branch = self.config.git_remote, self.config.git_branch
        upstream = f"{remote}/{branch}"
        if not await self._run_step(thread, "fetch", ["git", "fetch", remote, branch]):
            return None
        changed = await self._git_lines("diff", "--name-only", f"HEAD...{upstream}")
        if changed is None:
            return None
        if not changed:
            return "✅ Already up to date."
        needed = restart_paths(changed)
        if not needed:
            return await self._fast_forward(thread, upstream, changed)
        return self._reserve_quiet_restart(needed, len(changed))

    async def _fast_forward(self, thread: _Sink, upstream: str, changed: list[str]) -> str | None:
        branch = await self._git_lines("branch", "--show-current")
        local = await self._git_lines("status", "--porcelain", "--untracked-files=no")
        if branch != [self.config.git_branch] or local:
            # A development checkout: leave it alone; the next restart's pull decides.
            logger.info("Auto-upgrade: checkout is not a clean %s; not fast-forwarding", branch)
            return "⏭️ The checkout has local work, so it was left as is."
        if not await self._run_step(
            thread, "fast-forward", ["git", "merge", "--ff-only", upstream]
        ):
            return None
        logger.info("Auto-upgrade: applied %d file(s) without a restart", len(changed))
        return f"✅ Applied {len(changed)} file(s) without a restart (no Python changed)."

    def _reserve_quiet_restart(self, needed: list[str], total: int) -> str:
        reservation = ensure_restart_reservation(self.bot, getattr(self.bot, "resume_repo", None))
        shown = ", ".join(needed[:3]) + (" …" if len(needed) > 3 else "")
        if reservation is None:
            return (
                f"⚠️ {total} file(s) changed and need a restart ({shown}), "
                "but no restart can be reserved (no session limit is configured)."
            )
        created = reservation.reserve(
            idle_only=os.getenv("CCDB_AUTO_UPGRADE_IDLE_ONLY") == "1",
            requested_by="auto-upgrade",
            reason=f"{len(needed)} file(s) need a restart: {shown}",
        )
        minutes = reservation.quiet_seconds / 60
        verb = "Restart reserved" if created else "Joined the restart already waiting"
        when = (
            "when running, finishing and queued work reach zero"
            if reservation.idle_only
            else f"once nobody has used the bot for {minutes:.0f} min"
        )
        return (
            f"{_RESTART_RESERVED} {verb}: it happens {when} "
            f"({len(needed)} of {total} changed file(s) need it: {shown}). "
            "The Ebi AI Console shows it and can restart now or later."
        )

    async def _git_lines(self, *args: str) -> list[str] | None:
        """``git <args>`` in the checkout, as non-empty output lines; None on failure."""
        proc = await asyncio.create_subprocess_exec(
            "git",
            *args,
            cwd=self.config.working_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(), timeout=self.config.step_timeout
        )
        if proc.returncode != 0:
            logger.warning(
                "Auto-upgrade: git %s failed: %s", args[0], stderr.decode(errors="replace")[:500]
            )
            return None
        return [line for line in stdout.decode(errors="replace").splitlines() if line.strip()]

    async def _report_failure(
        self,
        thread: _Sink,
        status_target: discord.Message | None,
        text: str,
    ) -> None:
        """Post *text* and mark the trigger ❌; a deleted thread/message is not an error."""
        try:
            await thread.send(text)
            if status_target is not None:
                await status_target.add_reaction("❌")
            await _mark_outcome(thread, OUTCOME_ERROR)
        except discord.NotFound:
            logger.info("Upgrade thread %d vanished before failure was reported", thread.id)

    def _collect_active_thread_ids(self) -> frozenset[int]:
        """Return the IDs of threads with currently-running Claude sessions.

        Iterates all Cogs looking for ``_active_runners`` dicts (duck-typed to
        avoid a hard import dependency on ``ClaudeChatCog``).  Call this
        *before* :meth:`_drain` so you capture sessions that are mid-run.
        """
        thread_ids: set[int] = set()
        for cog in self.bot.cogs.values():
            if cog is self:
                continue
            active_runners = getattr(cog, "_active_runners", None)
            if isinstance(active_runners, dict):
                thread_ids.update(active_runners.keys())
        return frozenset(thread_ids)

    async def _mark_sessions_for_resume(
        self,
        thread_ids: frozenset[int],
        status_thread: _Sink,
    ) -> None:
        """Mark *thread_ids* in the pending-resumes table.

        Called just before the restart command so that Claude sessions which
        were active at upgrade time are automatically resumed on the next bot
        startup.  No-op when ``bot.resume_repo`` is not configured.

        ``session_id`` is auto-resolved from ``bot.session_repo`` when
        available, enabling ``--resume`` continuity.
        """
        if not thread_ids:
            return

        resume_repo = getattr(self.bot, "resume_repo", None)
        if resume_repo is None:
            return

        session_repo = getattr(self.bot, "session_repo", None)
        marked = 0

        for tid in thread_ids:
            try:
                session_id: str | None = None
                if session_repo is not None:
                    record = await session_repo.get(tid)
                    if record is not None:
                        session_id = record.session_id

                await resume_repo.mark(
                    tid,
                    session_id=session_id,
                    reason="bot_upgrade",
                    resume_prompt=(
                        "The bot restarted after a package upgrade. "
                        "Please report what you were working on before resuming. "
                        "⚠️ Context may have been compressed, which means the approval status of "
                        "planned tasks could be lost. "
                        "Before making any code changes, commits, or PRs, "
                        "re-confirm with the user that they want you to proceed."
                    ),
                )
                marked += 1
            except Exception:
                logger.warning("Failed to mark thread %d for resume", tid, exc_info=True)

        if marked:
            await status_thread.send(
                f"📌 {marked} active session(s) marked for auto-resume after restart."
            )

    def _auto_drain_check(self) -> bool:
        """Check all DrainAware Cogs registered on the bot.

        Returns True when every DrainAware Cog has ``active_count == 0``.
        If no DrainAware Cogs are found, returns True (safe to restart).
        """
        return all(
            cog.active_count == 0
            for cog in self.bot.cogs.values()
            if isinstance(cog, DrainAware) and cog is not self
        )

    async def _drain(self, thread: _Sink) -> None:
        """Wait until drain_check returns True or drain_timeout elapses.

        If an explicit drain_check was provided, uses that.
        Otherwise, auto-discovers all DrainAware Cogs on the bot.
        Posts status updates to the Discord thread while waiting.
        """
        check = self._drain_check or self._auto_drain_check
        if check():
            return

        await thread.send(
            f"⏳ Upgrade ready — waiting for active sessions to finish "
            f"(max {self._drain_timeout}s)..."
        )
        elapsed = 0
        while elapsed < self._drain_timeout:
            await asyncio.sleep(self._drain_poll_interval)
            elapsed += self._drain_poll_interval
            if check():
                await thread.send(f"✅ Sessions finished ({elapsed}s). Restarting now...")
                return

        await thread.send(f"⚠️ Drain timeout ({self._drain_timeout}s elapsed) — restarting anyway.")

    async def _wait_for_approval(
        self,
        status_target: discord.Message | None,
        thread: discord.Thread,
        *,
        prompt: str | None = None,
    ) -> None:
        """Wait for a user to approve by reacting with ✅ or clicking a button.

        Posts a notification with a ✅ reaction in the upgrade thread, AND posts
        a button message in the parent channel so users can approve without
        scrolling up to find the thread. Either action grants approval.
        Sends periodic reminders every ``_drain_timeout`` seconds while waiting.

        Args:
            status_target: Message to watch for reactions. When None (slash command
                           flow), approval is collected via the thread message itself.
            thread: The thread to post status messages in.
            prompt: Custom prompt text. Defaults to a restart-approval message.
        """
        text = prompt or "📦 Update installed. React ✅ on this message to restart."
        approval_msg = await thread.send(text)
        await approval_msg.add_reaction("✅")
        await _mark_outcome(thread, OUTCOME_ACTION)

        # Shared event — set by either the reaction loop or the button callback.
        approved = asyncio.Event()

        # The Ebi AI Console reads the thread but cannot react or click, so the
        # approval message (and every reminder) also offers an approve action.
        async def _approve_from_console(who: str) -> None:
            logger.info("Restart approved from the console by %s", who)
            approved.set()

        offered: list[int] = []

        def _offer(message: discord.Message) -> None:
            message_actions.register(
                thread.id,
                message.id,
                [MessageAction("✅ Approve", _approve_from_console, STYLE_SUCCESS)],
            )
            offered.append(message.id)

        _offer(approval_msg)

        # Post a button in the parent channel so approval is always one click
        # away at the bottom of the channel (no need to scroll up to the thread).
        channel_msg: discord.Message | None = None
        view: UpgradeApprovalView | None = None
        parent = getattr(thread, "parent", None)
        if parent is not None:
            bot_id = self.bot.user.id if self.bot.user else None
            msg_content = (
                f"🔔 **Approval needed** — {text}\n"
                "(React ✅ in the upgrade thread above, or click here ↓)"
            )
            view = UpgradeApprovalView(approved_event=approved, bot_id=bot_id, content=msg_content)
            try:
                channel_msg = await parent.send(msg_content, view=view)
                view.set_message(channel_msg)
            except Exception:
                logger.debug("Could not post approval button to parent channel", exc_info=True)
                view = None

        # Task 1: watch for the ✅ reaction on the thread message.
        async def _watch_reaction() -> None:
            while not approved.is_set():
                try:
                    event = await self.bot.wait_for(
                        "raw_reaction_add",
                        check=lambda e: (
                            e.message_id == approval_msg.id
                            and str(e.emoji) == "✅"
                            and (self.bot.user is None or e.user_id != self.bot.user.id)
                        ),
                        timeout=float(self._drain_timeout),
                    )
                    logger.info("Restart approved by user %s", event.user_id)
                    approved.set()
                except TimeoutError:
                    if not approved.is_set():
                        reminder = await thread.send(
                            "⏳ Still waiting for restart approval... "
                            "React ✅ above or click the button in the channel."
                        )
                        _offer(reminder)
                        # Re-post the button at the bottom so it stays visible.
                        if view is not None and parent is not None:
                            await view.bump(parent)

        # Task 2: resolve as soon as the button (or reaction) sets the event.
        async def _watch_button() -> None:
            await approved.wait()

        reaction_task = asyncio.create_task(_watch_reaction())
        button_task = asyncio.create_task(_watch_button())
        self._pending[thread.id] = _PendingApproval(
            thread=thread,
            offered=offered,
            button=lambda: (view._message if view is not None else None) or channel_msg,
        )

        try:
            done, pending = await asyncio.wait(
                {reaction_task, button_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            self._pending.pop(thread.id, None)
            message_actions.clear(*offered)

        for task in pending:
            await cancel_and_wait(task)

        # Propagate unexpected exceptions from finished tasks.
        for task in done:
            task.result()

        # Remove the channel button — it's no longer needed.
        # view._message tracks the latest button post (may have been bumped).
        final_msg = (view._message if view is not None else None) or channel_msg
        if final_msg is not None:
            with contextlib.suppress(discord.NotFound):
                await final_msg.delete()

        await thread.send("👍 Restart approved!")

    async def _restart(
        self,
        status_target: discord.Message | None,
        thread: _Sink,
    ) -> None:
        """Execute the restart command (fire-and-forget).

        Uses create_subprocess_exec (not shell=True) — all args are from
        UpgradeConfig, not user input. Safe by construction.
        """
        await thread.send("🔄 Restarting...")
        if status_target is not None:
            await status_target.add_reaction("✅")
        await _mark_outcome(thread, OUTCOME_DONE, wait=True)
        await self._remember_restart(thread)
        await asyncio.sleep(1)
        assert self.config.restart_command is not None  # Caller checks this
        await asyncio.create_subprocess_exec(
            *self.config.restart_command,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

    async def _run_step(
        self,
        thread: _Sink,
        step_name: str,
        command: list[str],
    ) -> bool:
        """Run a single subprocess step, posting output to the thread.

        All command args come from UpgradeConfig (server-side config),
        not from user/webhook input. Uses create_subprocess_exec for safety.

        Returns True on success, False on failure.
        """
        cmd_str = " ".join(command)
        await thread.send(f"⚙️ `{cmd_str}`")

        proc = await asyncio.create_subprocess_exec(
            *command,
            cwd=self.config.working_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=self.config.step_timeout)
        output = stdout.decode("utf-8", errors="replace").strip()

        if output:
            # Truncate to fit Discord message limit
            truncated = output[:1800]
            await thread.send(f"```\n{truncated}\n```")

        if proc.returncode != 0:
            await thread.send(f"❌ `{step_name}` failed (exit code {proc.returncode}).")
            return False

        return True
