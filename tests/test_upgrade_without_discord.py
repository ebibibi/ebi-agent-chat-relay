"""Auto-upgrade and webhook triggers in a deployment without Discord.

Without Discord no post-merge webhook can arrive, so AutoUpgradeCog polls the
upstream branch of its git checkout and announces new commits as a bot event,
which a WebhookTriggerCog (docs-sync) can turn into a Console run.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from discord.ext import commands

from claude_discord.cog_loader import skip_without_discord
from claude_discord.cogs.auto_upgrade import (
    DEFAULT_POLL_SECONDS,
    POLL_SECONDS_ENV,
    UPSTREAM_ADVANCED_EVENT,
    AutoUpgradeCog,
    UpgradeConfig,
    UpstreamAdvance,
)
from claude_discord.cogs.webhook_trigger import WebhookTrigger, WebhookTriggerCog
from claude_discord.restart_reservation import get_restart_reservation, set_restart_reservation
from claude_discord.session_slots import (
    SessionSlotScheduler,
    get_session_slots,
    set_session_slots,
)

_PATCH_RUN = "claude_discord.cogs.webhook_trigger.run_claude_with_config"
_PATCH_CLOSE = "claude_discord.cogs.webhook_trigger._close_if_allowed"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, path: str, text: str, subject: str | None = None) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", subject or f"change {path}")


@pytest.fixture
def repos(tmp_path: Path) -> tuple[Path, Path]:
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    _git(upstream, "init", "-q", "-b", "main")
    _git(upstream, "config", "user.email", "t@example.com")
    _git(upstream, "config", "user.name", "t")
    _commit(upstream, "claude_discord/bot.py", "v1\n")
    checkout = tmp_path / "checkout"
    _git(tmp_path, "clone", "-q", str(upstream), str(checkout))
    return upstream, checkout


@pytest.fixture
def slots():
    original_slots, original_res = get_session_slots(), get_restart_reservation()
    set_session_slots(SessionSlotScheduler(2))
    set_restart_reservation(None)
    yield
    reservation = get_restart_reservation()
    if reservation is not None and reservation.reserved:
        reservation.cancel()
    set_session_slots(original_slots)
    set_restart_reservation(original_res)


def _bot(*, headless: bool) -> MagicMock:
    bot = MagicMock(spec=commands.Bot)
    bot.headless = headless
    bot.resume_repo = None
    return bot


def _upgrade_cog(
    bot: MagicMock, checkout: Path | str = ".", *, git_checkout: bool = True, **kw: object
) -> AutoUpgradeCog:
    config = UpgradeConfig(
        package_name="pkg",
        trigger_prefix="🔄 ebibot-upgrade",
        working_dir=str(checkout),
        restart_command=["true"],
        git_checkout=git_checkout,
        **kw,  # type: ignore[arg-type]
    )
    return AutoUpgradeCog(bot=bot, config=config)


# ---------------------------------------------------------------------------
# When AutoUpgradeCog polls
# ---------------------------------------------------------------------------


class TestPollInterval:
    def test_discord_deployment_does_not_poll_by_default(self) -> None:
        assert _upgrade_cog(_bot(headless=False)).poll_interval() == 0

    def test_headless_deployment_polls_at_the_default(self, monkeypatch) -> None:
        monkeypatch.delenv(POLL_SECONDS_ENV, raising=False)
        assert _upgrade_cog(_bot(headless=True)).poll_interval() == DEFAULT_POLL_SECONDS

    def test_env_overrides_and_zero_turns_it_off(self, monkeypatch) -> None:
        cog = _upgrade_cog(_bot(headless=True))
        monkeypatch.setenv(POLL_SECONDS_ENV, "120")
        assert cog.poll_interval() == 120
        monkeypatch.setenv(POLL_SECONDS_ENV, "0")
        assert cog.poll_interval() == 0

    def test_too_short_or_invalid_env_is_not_trusted(self, monkeypatch) -> None:
        cog = _upgrade_cog(_bot(headless=True))
        monkeypatch.setenv(POLL_SECONDS_ENV, "1")
        assert cog.poll_interval() == 30
        monkeypatch.setenv(POLL_SECONDS_ENV, "soon")
        assert cog.poll_interval() == DEFAULT_POLL_SECONDS

    def test_explicit_config_wins_in_both_modes(self) -> None:
        assert _upgrade_cog(_bot(headless=False), poll_seconds=60).poll_interval() == 60
        assert _upgrade_cog(_bot(headless=True), poll_seconds=0).poll_interval() == 0

    def test_package_mode_never_polls(self) -> None:
        cog = _upgrade_cog(_bot(headless=True), git_checkout=False, poll_seconds=60)
        assert cog.poll_interval() == 0

    async def test_headless_without_polling_says_upgrades_stop(self, caplog) -> None:
        cog = _upgrade_cog(_bot(headless=True), git_checkout=False)
        with caplog.at_level(logging.WARNING):
            await cog.cog_load()
        await cog.cog_unload()
        assert "Updates must be applied by hand" in caplog.text

    async def test_headless_cog_load_starts_and_unload_stops_the_poll(self, monkeypatch) -> None:
        cog = _upgrade_cog(_bot(headless=True))
        monkeypatch.setattr(cog, "poll_once", AsyncMock(return_value=None))
        await cog.cog_load()
        await asyncio.sleep(0)
        task = cog._poll_task
        assert task is not None and not task.done()
        await cog.cog_unload()
        await asyncio.sleep(0)
        assert task.cancelled()
        cog.poll_once.assert_awaited()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# What a poll does
# ---------------------------------------------------------------------------


class TestPollOnce:
    async def test_first_poll_sets_the_baseline_without_an_event(self, repos, slots) -> None:
        _, checkout = repos
        bot = _bot(headless=True)
        cog = _upgrade_cog(bot, checkout)

        outcome = await cog.poll_once()

        assert outcome == "✅ Already up to date."
        bot.dispatch.assert_not_called()
        # Nothing moved since: the next poll does nothing at all.
        assert await cog.poll_once() is None

    async def test_new_static_commit_is_applied_and_announced(self, repos, slots) -> None:
        upstream, checkout = repos
        bot = _bot(headless=True)
        cog = _upgrade_cog(bot, checkout)
        await cog.poll_once()
        before = _git(checkout, "rev-parse", "HEAD")
        _commit(upstream, "claude_discord/console/static/app.js", "ui\n", "feat: new ui (#1)")
        _commit(upstream, "README.md", "docs\n", "[docs-sync] Update documentation (#2)")

        outcome = await cog.poll_once()

        assert outcome is not None and "without a restart" in outcome
        head = _git(checkout, "rev-parse", "HEAD")
        assert head == _git(upstream, "rev-parse", "HEAD")
        bot.dispatch.assert_called_once()
        event, advance = bot.dispatch.call_args.args
        assert event == UPSTREAM_ADVANCED_EVENT
        assert advance == UpstreamAdvance(
            old_sha=before,
            new_sha=head,
            subjects=("[docs-sync] Update documentation (#2)", "feat: new ui (#1)"),
        )

    async def test_python_change_reserves_a_restart_once(self, repos) -> None:
        upstream, checkout = repos
        bot = _bot(headless=True)
        cog = _upgrade_cog(bot, checkout)
        await cog.poll_once()
        _commit(upstream, "claude_discord/bot.py", "v2\n", "fix: bot (#3)")

        reservation = MagicMock(quiet_seconds=900)
        reservation.reserve.return_value = True
        with patch(
            "claude_discord.cogs.auto_upgrade.ensure_restart_reservation",
            return_value=reservation,
        ):
            outcome = await cog.poll_once()
            assert outcome is not None and "Restart reserved" in outcome
            assert await cog.poll_once() is None
        reservation.reserve.assert_called_once()
        assert _git(checkout, "rev-parse", "HEAD") != _git(upstream, "rev-parse", "HEAD")
        # The checkout is left for pre-start.sh; the same commit is not acted on twice.
        assert bot.dispatch.call_count == 1

    async def test_failed_fetch_is_retried_next_time(self, tmp_path, slots) -> None:
        not_a_repo = tmp_path / "plain"
        not_a_repo.mkdir()
        bot = _bot(headless=True)
        cog = _upgrade_cog(bot, not_a_repo)

        assert await cog.poll_once() is None
        assert cog._seen_upstream is None
        bot.dispatch.assert_not_called()

    async def test_skips_while_another_upgrade_runs(self, repos, slots) -> None:
        _, checkout = repos
        cog = _upgrade_cog(_bot(headless=True), checkout)
        async with cog._lock:
            assert await cog.poll_once() is None


async def test_headless_restart_notice_is_logged_not_posted(caplog) -> None:
    bot = _bot(headless=True)
    settings = MagicMock()
    settings.get = AsyncMock(return_value="123")
    settings.delete = AsyncMock()
    bot.settings_repo = settings
    cog = _upgrade_cog(bot)

    with caplog.at_level(logging.INFO):
        await cog.announce_restart()

    settings.delete.assert_awaited_once()
    bot.fetch_channel.assert_not_called()
    assert "not posted" in caplog.text


# ---------------------------------------------------------------------------
# WebhookTriggerCog fired by new upstream commits
# ---------------------------------------------------------------------------


@pytest.fixture
def runner() -> MagicMock:
    r = MagicMock()
    r.clone.return_value = MagicMock()
    return r


@pytest.fixture
def frontend() -> MagicMock:
    surface = MagicMock()
    surface.thread_key = 4242
    fe = MagicMock()
    fe.create_surface = AsyncMock(return_value=surface)
    return fe


_TRIGGERS = {
    "🔄 docs-sync": WebhookTrigger(prompt="Sync docs", working_dir="/repo", timeout=300),
    "🔄 deploy": WebhookTrigger(prompt="Deploy"),
}


def _trigger_cog(bot: object, runner: MagicMock, frontend: object | None) -> WebhookTriggerCog:
    return WebhookTriggerCog(
        bot=bot,  # type: ignore[arg-type]
        runner=runner,
        triggers=_TRIGGERS,
        frontend=frontend,  # type: ignore[arg-type]
        upstream_trigger="🔄 docs-sync",
        upstream_skip_prefixes=("[docs-sync]", "chore: bump version"),
    )


def _advance(*subjects: str) -> UpstreamAdvance:
    return UpstreamAdvance(old_sha="a" * 40, new_sha="b" * 40, subjects=subjects)


class TestUpstreamTrigger:
    def test_unknown_upstream_trigger_is_refused(self, runner) -> None:
        with pytest.raises(ValueError, match="not one of the triggers"):
            WebhookTriggerCog(
                bot=MagicMock(), runner=runner, triggers=_TRIGGERS, upstream_trigger="🔄 nope"
            )

    async def test_new_work_fires_docs_sync_in_a_new_conversation(self, runner, frontend) -> None:
        cog = _trigger_cog(_bot(headless=True), runner, frontend)
        with (
            patch(_PATCH_RUN, new_callable=AsyncMock, return_value="sess-1") as run,
            patch(_PATCH_CLOSE, new_callable=AsyncMock) as close,
        ):
            await cog.on_ccdb_upstream_advanced(
                _advance("chore: bump version to 1.0.1 (#5)", "feat: x (#4)")
            )

        frontend.create_surface.assert_awaited_once_with(
            parent_id="webhook-trigger", title="🔄 docs-sync"
        )
        config = run.call_args.args[0]
        assert config.surface is frontend.create_surface.return_value
        assert config.prompt.startswith("Sync docs")
        assert f"{'a' * 40}..{'b' * 40}" in config.prompt
        assert "- feat: x (#4)" in config.prompt
        assert "bump version" not in config.prompt
        runner.clone.assert_called_once()
        assert runner.clone.call_args.kwargs["thread_id"] == 4242
        close.assert_awaited_once_with(4242, "🔄 docs-sync")
        assert cog.active_count == 0

    async def test_only_own_commits_do_not_fire(self, runner, frontend) -> None:
        cog = _trigger_cog(_bot(headless=True), runner, frontend)
        with patch(_PATCH_RUN, new_callable=AsyncMock) as run:
            await cog.on_ccdb_upstream_advanced(
                _advance("[docs-sync] Update documentation (#6)", "chore: bump version (#7)")
            )
        run.assert_not_called()
        frontend.create_surface.assert_not_called()

    async def test_without_upstream_trigger_the_event_is_ignored(self, runner, frontend) -> None:
        cog = WebhookTriggerCog(
            bot=MagicMock(), runner=runner, triggers=_TRIGGERS, frontend=frontend
        )
        with patch(_PATCH_RUN, new_callable=AsyncMock) as run:
            await cog.on_ccdb_upstream_advanced(_advance("feat: x"))
        run.assert_not_called()

    async def test_fire_without_frontend_or_unknown_prefix_is_refused(self, runner) -> None:
        cog = WebhookTriggerCog(bot=MagicMock(), runner=runner, triggers=_TRIGGERS)
        with patch(_PATCH_RUN, new_callable=AsyncMock) as run:
            assert await cog.fire("🔄 docs-sync") is False
            assert await cog.fire("🔄 nope") is False
        run.assert_not_called()

    async def test_fire_skips_a_trigger_already_running(self, runner, frontend) -> None:
        cog = _trigger_cog(_bot(headless=True), runner, frontend)
        async with cog._locks["🔄 docs-sync"]:
            assert await cog.fire("🔄 docs-sync") is False
        frontend.create_surface.assert_not_called()

    async def test_failed_run_is_not_closed(self, runner, frontend) -> None:
        cog = _trigger_cog(_bot(headless=True), runner, frontend)
        with (
            patch(_PATCH_RUN, new_callable=AsyncMock, return_value=None),
            patch(_PATCH_CLOSE, new_callable=AsyncMock) as close,
        ):
            assert await cog.fire("🔄 docs-sync") is True
        close.assert_not_called()

    async def test_headless_load_names_the_triggers_no_webhook_can_fire(
        self, runner, frontend, caplog
    ) -> None:
        cog = _trigger_cog(_bot(headless=True), runner, frontend)
        with caplog.at_level(logging.WARNING):
            await cog.cog_load()
        assert "'🔄 deploy'" in caplog.text
        assert "'🔄 docs-sync'" not in caplog.text

    async def test_discord_load_says_nothing(self, runner, frontend, caplog) -> None:
        cog = _trigger_cog(_bot(headless=False), runner, frontend)
        with caplog.at_level(logging.WARNING):
            await cog.cog_load()
        assert caplog.text == ""


async def test_bot_dispatch_reaches_the_trigger_without_a_login(runner, frontend) -> None:
    """The event travels through discord.py's own dispatch, which needs no gateway."""
    bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
    async with bot:
        cog = _trigger_cog(bot, runner, frontend)
        await bot.add_cog(cog)
        with (
            patch(_PATCH_RUN, new_callable=AsyncMock, return_value="s") as run,
            patch(_PATCH_CLOSE, new_callable=AsyncMock),
        ):
            bot.dispatch(UPSTREAM_ADVANCED_EVENT, _advance("feat: y (#8)"))
            for _ in range(20):
                await asyncio.sleep(0)
                if run.await_count:
                    break
        run.assert_awaited_once()


# ---------------------------------------------------------------------------
# Discord-only custom Cogs
# ---------------------------------------------------------------------------


def test_skip_without_discord(caplog) -> None:
    assert skip_without_discord(_bot(headless=False), "XCog", "x") is False
    with caplog.at_level(logging.WARNING):
        assert skip_without_discord(_bot(headless=True), "XCog", "alert investigations") is True
    assert "XCog not loaded" in caplog.text
    assert "alert investigations stop" in caplog.text
