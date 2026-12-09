"""Triggers as core events (ADR-0040 stage 2, #1844).

Auto-upgrade and webhook triggers are raised as core events. A Discord webhook
message is one source; ``POST /api/events`` and the auto-upgrade's own check of
the upstream branch are others, and those runs open their conversation on the
primary frontend instead of a Discord channel.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer
from discord.ext import commands

from claude_discord.cogs.auto_upgrade import (
    DEFAULT_POLL_SECONDS,
    POLL_SECONDS_ENV,
    AutoUpgradeCog,
    UpgradeConfig,
)
from claude_discord.cogs.webhook_trigger import WebhookTrigger, WebhookTriggerCog
from claude_discord.core_events import (
    KIND_TRIGGER,
    KIND_UPGRADE_REQUESTED,
    KIND_UPSTREAM_ADVANCED,
    CoreEvent,
    CoreEventBus,
    event_bus,
    open_event_surface,
    valid_kind,
)
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.restart_reservation import get_restart_reservation, set_restart_reservation
from claude_discord.session_slots import (
    SessionSlotScheduler,
    get_session_slots,
    set_session_slots,
)

_PATCH_RUN = "claude_discord.cogs.webhook_trigger.run_claude_with_config"
_PATCH_RUNNER = "claude_discord.cogs.webhook_trigger.build_headless_runner"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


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


class _Surface:
    """A conversation on some frontend, remembering what it was sent."""

    frontend = "console"

    def __init__(self, key: int, title: str) -> None:
        self.thread_key = key
        self.title = title
        self.sent: list[str] = []

    async def send_text(self, text: str) -> None:
        self.sent.append(text)


class _Router:
    def __init__(self) -> None:
        self.opened: list[_Surface] = []

    async def create_surface(self, *, parent_id: str, title: str) -> _Surface:
        surface = _Surface(9000 + len(self.opened), title)
        self.opened.append(surface)
        return surface

    async def resolve_surface(self, key: int) -> _Surface | None:
        return next((s for s in self.opened if s.thread_key == key), None)


def _host(*, headless: bool = True) -> Any:
    """A process host with a router, as setup_bridge leaves it."""
    return SimpleNamespace(
        headless=headless,
        channel_id=0,
        frontend_router=_Router(),
        resume_repo=None,
        settings_repo=None,
        cogs={},
        wait_until_ready=AsyncMock(),
        get_channel=lambda _id: None,
        fetch_channel=AsyncMock(),
    )


def _upgrade_cog(bot: Any, checkout: Path | str = ".", **kw: Any) -> AutoUpgradeCog:
    config = UpgradeConfig(
        package_name="pkg",
        trigger_prefix="🔄 ebibot-upgrade",
        working_dir=str(checkout),
        restart_command=["true"],
        git_checkout=kw.pop("git_checkout", True),
        **kw,
    )
    return AutoUpgradeCog(bot=bot, config=config)


# ---------------------------------------------------------------------------
# The bus
# ---------------------------------------------------------------------------


class TestBus:
    async def test_publish_runs_every_handler_that_takes_the_event(self) -> None:
        bus = CoreEventBus()
        seen: list[str] = []

        async def first(event: CoreEvent) -> None:
            seen.append(f"first:{event.name}")

        async def picky(event: CoreEvent) -> None:
            seen.append("picky")

        bus.subscribe("trigger", first, owner="first")
        bus.subscribe("trigger", picky, owner="picky", accepts=lambda e: e.name == "other")

        assert bus.publish(CoreEvent(kind="trigger", name="docs")) == 1
        await bus.drain()
        assert seen == ["first:docs"]

    async def test_no_handler_means_zero(self) -> None:
        assert CoreEventBus().publish(CoreEvent(kind="alert")) == 0

    async def test_a_failing_handler_does_not_stop_the_others(self) -> None:
        bus = CoreEventBus()
        seen: list[str] = []

        async def broken(event: CoreEvent) -> None:
            raise RuntimeError("boom")

        async def fine(event: CoreEvent) -> None:
            seen.append("fine")

        bus.subscribe("alert", broken, owner="broken")
        bus.subscribe("alert", fine, owner="fine")
        assert bus.publish(CoreEvent(kind="alert")) == 2
        await bus.drain()
        assert seen == ["fine"]

    async def test_unsubscribe(self) -> None:
        bus = CoreEventBus()

        async def handler(event: CoreEvent) -> None:
            return None

        unsubscribe = bus.subscribe("alert", handler, owner="h")
        assert bus.kinds() == {"alert": ("h",)}
        unsubscribe()
        assert bus.publish(CoreEvent(kind="alert")) == 0

    def test_kind_names(self) -> None:
        assert valid_kind("upgrade.requested")
        assert valid_kind("job.failed")
        assert not valid_kind("Upgrade")
        assert not valid_kind("a..b")
        assert not valid_kind("")
        assert not valid_kind(3)
        with pytest.raises(ValueError):
            CoreEventBus().subscribe("bad kind", AsyncMock(), owner="x")

    def test_one_bus_per_host(self) -> None:
        host = SimpleNamespace()
        assert event_bus(host) is event_bus(host)

    async def test_open_event_surface_uses_the_router(self) -> None:
        host = _host()
        surface = await open_event_surface(host, "🔄 docs-sync")
        assert surface is host.frontend_router.opened[0]
        assert surface.title == "🔄 docs-sync"

    async def test_open_event_surface_without_router_is_none(self) -> None:
        assert await open_event_surface(SimpleNamespace(), "x") is None

    async def test_open_event_surface_failure_is_none(self) -> None:
        host = _host()
        host.frontend_router.create_surface = AsyncMock(side_effect=LookupError("no parent"))
        assert await open_event_surface(host, "x") is None


# ---------------------------------------------------------------------------
# POST /api/events
# ---------------------------------------------------------------------------


@pytest.fixture
async def api(tmp_path: Path):
    repo = NotificationRepository(str(tmp_path / "n.db"))
    await repo.init_db()
    host = _host()
    server = ApiServer(repo=repo, bot=host, host="127.0.0.1", port=0)
    client = TestClient(TestServer(server.app))
    await client.start_server()
    try:
        yield client, host
    finally:
        await client.close()


class TestEventsApi:
    async def test_accepted_by_a_handler(self, api) -> None:
        client, host = api
        seen: list[CoreEvent] = []

        async def handler(event: CoreEvent) -> None:
            seen.append(event)

        event_bus(host).subscribe("trigger", handler, owner="t")
        response = await client.post(
            "/api/events",
            json={"kind": "trigger", "name": "🔄 docs-sync", "text": "why", "data": {"a": 1}},
        )
        assert response.status == 202
        assert (await response.json()) == {"status": "accepted", "handlers": 1}
        await event_bus(host).drain()
        assert seen[0].name == "🔄 docs-sync"
        assert seen[0].text == "why"
        assert seen[0].data == {"a": 1}
        assert seen[0].source == "api"

    async def test_nobody_handles_it_is_404_not_silence(self, api) -> None:
        client, _ = api
        response = await client.post("/api/events", json={"kind": "alert", "text": "disk full"})
        assert response.status == 404
        assert "alert" in (await response.json())["error"]

    @pytest.mark.parametrize(
        "body",
        [
            {"name": "x"},
            {"kind": "Not A Kind"},
            {"kind": "alert", "text": 5},
            {"kind": "alert", "name": "x" * 201},
            {"kind": "alert", "data": [1]},
            [1, 2],
        ],
    )
    async def test_rejects_malformed(self, api, body: Any) -> None:
        client, _ = api
        response = await client.post("/api/events", json=body)
        assert response.status == 400

    async def test_lists_what_is_handled(self, api) -> None:
        client, host = api
        event_bus(host).subscribe("upgrade.requested", AsyncMock(), owner="AutoUpgradeCog")
        response = await client.get("/api/events")
        assert (await response.json()) == {"kinds": {"upgrade.requested": ["AutoUpgradeCog"]}}


# ---------------------------------------------------------------------------
# Auto-upgrade
# ---------------------------------------------------------------------------


class TestUpgradeInterval:
    def test_discord_deployment_does_not_check_by_default(self) -> None:
        assert _upgrade_cog(_host(headless=False)).poll_interval() == 0

    def test_headless_deployment_checks_at_the_default(self, monkeypatch) -> None:
        monkeypatch.delenv(POLL_SECONDS_ENV, raising=False)
        assert _upgrade_cog(_host()).poll_interval() == DEFAULT_POLL_SECONDS

    def test_env_overrides_clamps_and_turns_off(self, monkeypatch) -> None:
        cog = _upgrade_cog(_host())
        monkeypatch.setenv(POLL_SECONDS_ENV, "120")
        assert cog.poll_interval() == 120
        monkeypatch.setenv(POLL_SECONDS_ENV, "5")
        assert cog.poll_interval() == 30
        monkeypatch.setenv(POLL_SECONDS_ENV, "0")
        assert cog.poll_interval() == 0
        monkeypatch.setenv(POLL_SECONDS_ENV, "soon")
        assert cog.poll_interval() == DEFAULT_POLL_SECONDS

    def test_explicit_config_wins(self) -> None:
        assert _upgrade_cog(_host(headless=False), poll_seconds=60).poll_interval() == 60
        assert _upgrade_cog(_host(), poll_seconds=0).poll_interval() == 0

    def test_package_upgrades_never_check(self) -> None:
        assert _upgrade_cog(_host(), git_checkout=False).poll_interval() == 0


class TestUpgradeSubscription:
    async def test_cog_load_subscribes_and_unload_releases(self, monkeypatch) -> None:
        monkeypatch.setenv(POLL_SECONDS_ENV, "0")
        host = _host()
        cog = _upgrade_cog(host)
        await cog.cog_load()
        assert event_bus(host).subscribers(KIND_UPGRADE_REQUESTED) == ("AutoUpgradeCog",)
        await cog.cog_unload()
        assert event_bus(host).subscribers(KIND_UPGRADE_REQUESTED) == ()


class TestCheckUpstream:
    async def test_first_check_is_the_baseline(self, repos, slots) -> None:
        _, checkout = repos
        host = _host()
        cog = _upgrade_cog(host, checkout)
        assert await cog.check_upstream() == "✅ Already up to date."
        assert host.frontend_router.opened == []

    async def test_a_merge_is_applied_in_a_conversation_and_published(self, repos, slots) -> None:
        upstream, checkout = repos
        host = _host()
        seen: list[CoreEvent] = []

        async def on_advance(event: CoreEvent) -> None:
            seen.append(event)

        event_bus(host).subscribe(KIND_UPSTREAM_ADVANCED, on_advance, owner="test")
        cog = _upgrade_cog(host, checkout)
        await cog.check_upstream()
        _commit(upstream, "docs/a.md", "doc\n", subject="docs: explain")

        outcome = await cog.check_upstream()
        await event_bus(host).drain()

        assert outcome is not None and outcome.startswith("✅ Applied 1 file(s)")
        assert _git(checkout, "rev-parse", "HEAD") == _git(upstream, "rev-parse", "HEAD")
        (surface,) = host.frontend_router.opened
        assert surface.title == "🔄 ebibot-upgrade"
        assert surface.sent[-1] == outcome
        assert seen[0].data["subjects"] == ["docs: explain"]
        assert seen[0].source == "upstream-check"
        # Nothing new: no second conversation.
        assert await cog.check_upstream() is None
        assert len(host.frontend_router.opened) == 1

    async def test_python_change_reserves_a_restart(self, repos, slots) -> None:
        upstream, checkout = repos
        host = _host()
        cog = _upgrade_cog(host, checkout)
        await cog.check_upstream()
        _commit(upstream, "claude_discord/bot.py", "v2\n")
        outcome = await cog.check_upstream()
        assert outcome is not None and "Restart reserved" in outcome
        assert get_restart_reservation() is not None

    async def test_failed_fetch_is_retried(self, tmp_path: Path, slots) -> None:
        cog = _upgrade_cog(_host(), tmp_path)  # not a git repository
        assert await cog.check_upstream() is None
        assert cog._seen_upstream is None

    async def test_upgrade_requested_without_discord(self, repos, slots) -> None:
        upstream, checkout = repos
        host = _host()
        cog = _upgrade_cog(host, checkout)
        _commit(upstream, "docs/b.md", "b\n")
        await cog.handle_upgrade_request(CoreEvent(kind=KIND_UPGRADE_REQUESTED, source="api"))
        (surface,) = host.frontend_router.opened
        assert surface.sent[-1].startswith("✅ Applied 1 file(s)")
        assert _git(checkout, "rev-parse", "HEAD") == _git(upstream, "rev-parse", "HEAD")

    async def test_approval_needs_discord_and_says_so(self, slots) -> None:
        host = _host()
        cog = _upgrade_cog(host, git_checkout=False, upgrade_approval=True)
        with patch.object(cog, "_run_step", AsyncMock()) as step:
            await cog.handle_upgrade_request(CoreEvent(kind=KIND_UPGRADE_REQUESTED))
        step.assert_not_awaited()
        assert "approval" in host.frontend_router.opened[0].sent[-1]

    async def test_restart_notice_goes_through_the_router(self) -> None:
        host = _host()
        surface = await host.frontend_router.create_surface(parent_id="0", title="up")
        host.settings_repo = MagicMock()
        host.settings_repo.get = AsyncMock(return_value=str(surface.thread_key))
        host.settings_repo.delete = AsyncMock()
        await _upgrade_cog(host).announce_restart()
        assert surface.sent and surface.sent[-1].startswith("✅ Restarted")

    async def test_discord_webhook_keeps_its_thread(self, slots) -> None:
        bot = MagicMock(spec=commands.Bot)
        bot.resume_repo = None
        cog = _upgrade_cog(bot)
        message = MagicMock(spec=discord.Message)
        message.webhook_id = 1
        message.content = "🔄 ebibot-upgrade"
        message.channel = MagicMock()
        message.channel.id = 5
        with patch.object(cog, "_run_upgrade", AsyncMock()) as run:
            await cog.on_message(message)
        run.assert_awaited_once_with(message)


# ---------------------------------------------------------------------------
# Webhook triggers
# ---------------------------------------------------------------------------


def _trigger_cog(host: Any, **kw: Any) -> WebhookTriggerCog:
    return WebhookTriggerCog(
        bot=host,
        runner=MagicMock(),
        triggers={
            "🔄 docs-sync": WebhookTrigger(prompt="sync the docs"),
            "🔄 docs-sync-translate": WebhookTrigger(prompt="translate"),
        },
        **kw,
    )


class TestTriggerEvents:
    async def test_api_event_runs_the_trigger_in_a_conversation(self) -> None:
        host = _host()
        cog = _trigger_cog(host)
        await cog.cog_load()
        run = AsyncMock(return_value="session-1")
        with (
            patch(_PATCH_RUN, run),
            patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())),
        ):
            taken = event_bus(host).publish(
                CoreEvent(kind=KIND_TRIGGER, name="🔄 docs-sync", text="v2 released", source="api")
            )
            await event_bus(host).drain()
        assert taken == 1
        config = run.await_args.args[0]
        (surface,) = host.frontend_router.opened
        assert config.surface is surface
        assert config.prompt.startswith("sync the docs")
        assert "v2 released" in config.prompt

    async def test_unknown_trigger_is_not_taken(self) -> None:
        host = _host()
        await _trigger_cog(host).cog_load()
        assert event_bus(host).publish(CoreEvent(kind=KIND_TRIGGER, name="🔄 nope")) == 0

    async def test_upstream_advance_fires_the_upstream_trigger(self) -> None:
        host = _host()
        cog = _trigger_cog(host, upstream_trigger="🔄 docs-sync")
        await cog.cog_load()
        run = AsyncMock(return_value="s")
        with (
            patch(_PATCH_RUN, run),
            patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())),
        ):
            event_bus(host).publish(
                CoreEvent(
                    kind=KIND_UPSTREAM_ADVANCED,
                    data={"old_sha": "a1", "new_sha": "b2", "subjects": ["feat: x"]},
                    source="upstream-check",
                )
            )
            await event_bus(host).drain()
        prompt = run.await_args.args[0].prompt
        assert "a1..b2" in prompt
        assert "- feat: x" in prompt

    async def test_upstream_advance_of_only_its_own_commits_is_skipped(self) -> None:
        host = _host()
        cog = _trigger_cog(host, upstream_trigger="🔄 docs-sync")
        run = AsyncMock()
        with patch(_PATCH_RUN, run):
            await cog.handle_upstream_advanced(
                CoreEvent(
                    kind=KIND_UPSTREAM_ADVANCED,
                    data={"subjects": ["[docs-sync] docs", "chore: bump version to 1.2"]},
                )
            )
        run.assert_not_awaited()

    def test_upstream_trigger_must_exist(self) -> None:
        with pytest.raises(ValueError):
            _trigger_cog(_host(), upstream_trigger="🔄 missing")

    async def test_running_trigger_is_skipped(self) -> None:
        host = _host()
        cog = _trigger_cog(host)
        run = AsyncMock()
        async with cog._locks["🔄 docs-sync"]:
            with patch(_PATCH_RUN, run):
                await cog.handle_trigger_event(CoreEvent(kind=KIND_TRIGGER, name="🔄 docs-sync"))
        run.assert_not_awaited()

    async def test_no_conversation_no_run(self) -> None:
        host = _host()
        host.frontend_router = None
        run = AsyncMock()
        with patch(_PATCH_RUN, run):
            await _trigger_cog(host).handle_trigger_event(
                CoreEvent(kind=KIND_TRIGGER, name="🔄 docs-sync")
            )
        run.assert_not_awaited()
