"""Alerts, failed jobs, scheduled notifications and context links as core events (#1844)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from claude_discord.cogs.context_links import ContextLinksCog, build_context_markdown
from claude_discord.cogs.event_investigation import (
    EventInvestigationCog,
    Investigation,
    register_investigation,
)
from claude_discord.cogs.notification_dispatch import NotificationDispatchCog
from claude_discord.core_events import (
    KIND_ALERT,
    KIND_CONVERSATION_STARTED,
    KIND_JOB_FAILED,
    CoreEvent,
    event_bus,
)
from claude_discord.database.notification_repo import NotificationRepository

_PATCH_RUN = "claude_discord.cogs.event_investigation.run_claude_with_config"
_PATCH_RUNNER = "claude_discord.cogs.event_investigation.build_headless_runner"


class _Surface:
    def __init__(self, key: int, title: str, frontend: str = "console") -> None:
        self.thread_key = key
        self.title = title
        self.frontend = frontend
        self.sent: list[str] = []

    async def send_text(self, text: str) -> None:
        self.sent.append(text)


class _Router:
    def __init__(self) -> None:
        self.opened: list[_Surface] = []

    async def create_surface(self, *, parent_id: str, title: str) -> _Surface:
        surface = _Surface(7000 + len(self.opened), title)
        self.opened.append(surface)
        return surface

    async def resolve_surface(self, key: int) -> _Surface | None:
        return next((s for s in self.opened if s.thread_key == key), None)


def _host(*, headless: bool = True) -> Any:
    return SimpleNamespace(
        headless=headless,
        channel_id=0,
        frontend_router=_Router(),
        cogs={},
        get_channel=lambda _id: None,
        fetch_channel=AsyncMock(),
        get_cog=lambda _name: None,
        add_cog=AsyncMock(),
        wait_until_ready=AsyncMock(),
    )


ALERT = Investigation(
    kind=KIND_ALERT,
    title="🔍 Investigation: {short}",
    prompt="Investigate:\n{text}\nseverity={severity}",
    notice="🔍 investigating",
    discord_mention="<@1> ",
)


# ---------------------------------------------------------------------------
# EventInvestigationCog
# ---------------------------------------------------------------------------


class TestInvestigation:
    async def test_api_alert_opens_a_conversation_and_runs(self) -> None:
        host = _host()
        cog = EventInvestigationCog(host, runner=MagicMock())
        cog.register(ALERT)
        run = AsyncMock(return_value="s")
        with patch(_PATCH_RUN, run), patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())):
            taken = event_bus(host).publish(
                CoreEvent(kind=KIND_ALERT, text="disk full", data={"short": "disk"})
            )
            await event_bus(host).drain()
        assert taken == 1
        (surface,) = host.frontend_router.opened
        assert surface.title == "🔍 Investigation: disk"
        # The Discord mention is not shown where it would be raw markup.
        assert surface.sent == ["🔍 investigating"]
        config = run.await_args.args[0]
        assert config.surface is surface
        assert config.prompt == "Investigate:\ndisk full\nseverity=unknown"

    async def test_an_alert_covered_by_an_incident_notice_is_not_investigated(
        self, monkeypatch
    ) -> None:
        """#1947: the same failure sent as an incident notice is investigated there."""
        from claude_discord.incident_ledger import incident_ledger

        monkeypatch.setenv("CCDB_ALERT_NOTICE_GRACE_SECONDS", "0.01")
        host = _host()
        cog = EventInvestigationCog(host, runner=MagicMock())
        cog.register(ALERT)
        incident_ledger(host).note_incident("🔎 disk full on /var")
        run = AsyncMock()
        with patch(_PATCH_RUN, run), patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())):
            await cog.handle(CoreEvent(kind=KIND_ALERT, text="⚠️ disk full on /var"))
        run.assert_not_awaited()
        assert host.frontend_router.opened == []

    async def test_an_investigated_alert_records_its_thread(self) -> None:
        from claude_discord.incident_ledger import incident_ledger

        host = _host()
        cog = EventInvestigationCog(host, runner=MagicMock())
        cog.register(ALERT)
        with (
            patch(_PATCH_RUN, AsyncMock()),
            patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())),
        ):
            await cog.handle(CoreEvent(kind=KIND_ALERT, text="⚠️ service down"))
        (surface,) = host.frontend_router.opened
        assert incident_ledger(host).alert_thread("service down") == int(surface.thread_key)

    async def test_values_never_become_template(self) -> None:
        host = _host()
        cog = EventInvestigationCog(host, runner=MagicMock())
        cog.register(ALERT)
        run = AsyncMock()
        with patch(_PATCH_RUN, run), patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())):
            await cog.handle(CoreEvent(kind=KIND_ALERT, text="{severity} {__class__}"))
        assert "{severity} {__class__}" in run.await_args.args[0].prompt

    async def test_discord_message_keeps_its_thread(self) -> None:
        host = _host(headless=False)
        cog = EventInvestigationCog(host, runner=MagicMock())
        cog.register(ALERT)
        thread = MagicMock(spec=discord.Thread)
        thread.id = 555
        thread.send = AsyncMock()
        message = MagicMock(spec=discord.Message)
        message.id = 1
        message.channel = MagicMock(spec=discord.TextChannel)
        message.create_thread = AsyncMock(return_value=thread)
        run = AsyncMock()
        with patch(_PATCH_RUN, run), patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())):
            await cog.handle(
                CoreEvent(kind=KIND_ALERT, text="⚠️ x", data={"short": "x"}, origin=message)
            )
        message.create_thread.assert_awaited_once()
        thread.send.assert_awaited_once_with("<@1> 🔍 investigating")
        assert run.await_args.args[0].thread is thread
        assert host.frontend_router.opened == []

    async def test_same_event_is_not_investigated_twice_at_once(self) -> None:
        host = _host()
        cog = EventInvestigationCog(host, runner=MagicMock())
        cog.register(ALERT)
        event = CoreEvent(kind=KIND_ALERT, text="same")
        run = AsyncMock()

        async def again(config: Any) -> None:
            await cog.handle(event)  # raised again while the first run is going

        run.side_effect = again
        with patch(_PATCH_RUN, run), patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())):
            await cog.handle(event)
        assert run.await_count == 1
        assert cog.active_count == 0

    async def test_no_runner_no_run(self) -> None:
        host = _host()
        cog = EventInvestigationCog(host, runner=None)
        cog.register(ALERT)
        run = AsyncMock()
        with patch(_PATCH_RUN, run):
            await cog.handle(CoreEvent(kind=KIND_ALERT, text="x"))
        run.assert_not_awaited()
        assert host.frontend_router.opened == []

    async def test_a_failing_run_is_contained(self) -> None:
        host = _host()
        cog = EventInvestigationCog(host, runner=MagicMock())
        cog.register(ALERT)
        with (
            patch(_PATCH_RUN, AsyncMock(side_effect=RuntimeError("cli died"))),
            patch(_PATCH_RUNNER, AsyncMock(return_value=MagicMock())),
        ):
            await cog.handle(CoreEvent(kind=KIND_ALERT, text="x"))
        assert cog.active_count == 0

    async def test_register_investigation_shares_one_cog(self) -> None:
        host = _host()
        added: list[Any] = []

        async def add_cog(cog: Any) -> None:
            added.append(cog)
            host.get_cog = lambda name: cog

        host.add_cog = add_cog
        first = await register_investigation(host, MagicMock(), None, ALERT)
        second = await register_investigation(
            host, MagicMock(), None, Investigation(kind=KIND_JOB_FAILED, title="t", prompt="p")
        )
        assert first is second
        assert len(added) == 1
        assert event_bus(host).kinds() == {
            KIND_ALERT: ("EventInvestigationCog",),
            KIND_JOB_FAILED: ("EventInvestigationCog",),
        }
        await first.cog_unload()
        assert event_bus(host).kinds() == {}


# ---------------------------------------------------------------------------
# Scheduled notifications
# ---------------------------------------------------------------------------


@pytest.fixture
async def notifications(tmp_path: Path) -> NotificationRepository:
    repo = NotificationRepository(str(tmp_path / "n.db"))
    await repo.init_db()
    return repo


def _due() -> str:
    return (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S")


class TestScheduledNotifications:
    async def test_delivered_into_a_console_conversation(self, notifications) -> None:
        host = _host(headless=False)
        surface = await host.frontend_router.create_surface(parent_id="0", title="work")
        nid = await notifications.create(
            message="stand up", scheduled_at=_due(), channel_id=surface.thread_key
        )
        await NotificationDispatchCog(host, repo=notifications).dispatch_due()
        assert surface.sent == ["**⏰ Reminder**\n\nstand up"]
        assert (await notifications.get_pending(before=_due())) == []
        assert nid

    async def test_without_discord_a_row_with_no_target_opens_a_conversation(
        self, notifications
    ) -> None:
        host = _host()
        await notifications.create(message="drink water", scheduled_at=_due(), title="💧")
        await NotificationDispatchCog(host, repo=notifications).dispatch_due()
        (surface,) = host.frontend_router.opened
        assert surface.title == "💧"
        assert surface.sent == ["**💧**\n\ndrink water"]

    async def test_without_discord_an_old_discord_id_still_reaches_someone(
        self, notifications
    ) -> None:
        host = _host()
        await notifications.create(message="m", scheduled_at=_due(), channel_id=123456789)
        await NotificationDispatchCog(host, repo=notifications).dispatch_due()
        assert host.frontend_router.opened[0].sent == ["**⏰ Reminder**\n\nm"]

    async def test_discord_channel_still_gets_the_embed(self, notifications) -> None:
        host = _host(headless=False)
        channel = MagicMock()
        channel.send = AsyncMock()
        host.get_channel = lambda _id: channel
        await notifications.create(message="m", scheduled_at=_due(), channel_id=42)
        await NotificationDispatchCog(host, repo=notifications).dispatch_due()
        embed = channel.send.await_args.kwargs["embed"]
        assert embed.description == "m"
        assert host.frontend_router.opened == []

    async def test_discord_deployment_without_target_still_fails_loudly(
        self, notifications
    ) -> None:
        host = _host(headless=False)
        await notifications.create(message="m", scheduled_at=_due())
        repo = MagicMock(wraps=notifications)
        repo.get_pending = notifications.get_pending
        repo.mark_failed = AsyncMock()
        await NotificationDispatchCog(host, repo=repo).dispatch_due()
        repo.mark_failed.assert_awaited_once()
        assert host.frontend_router.opened == []


# ---------------------------------------------------------------------------
# Context links
# ---------------------------------------------------------------------------


def _links_config(tmp_path: Path) -> str:
    path = tmp_path / "links.json"
    path.write_text(
        '{"obsidian_vault": "v", "projects": [{"match": ["ccdb"], "links": ['
        '{"label": "Repo", "url": "https://example.com/repo"},'
        '{"label": "Notes", "obsidian": "Projects/ccdb.md"}]}]}'
    )
    return str(path)


class TestContextLinks:
    async def test_console_conversation_gets_links(self, tmp_path: Path) -> None:
        host = _host()
        surface = await host.frontend_router.create_surface(parent_id="0", title="ccdb work")
        cog = ContextLinksCog(host, config_path=_links_config(tmp_path), public_api_url="")
        await cog.cog_load()
        taken = event_bus(host).publish(
            CoreEvent(
                kind=KIND_CONVERSATION_STARTED,
                name="ccdb: fix the relay",
                data={"thread_key": surface.thread_key, "frontend": "console"},
            )
        )
        await event_bus(host).drain()
        assert taken == 1
        (text,) = surface.sent
        assert "- [Repo](https://example.com/repo)" in text
        assert "Projects/ccdb.md" in text

    async def test_discord_announcements_are_left_to_thread_create(self, tmp_path: Path) -> None:
        host = _host()
        cog = ContextLinksCog(host, config_path=_links_config(tmp_path))
        await cog.cog_load()
        event = CoreEvent(
            kind=KIND_CONVERSATION_STARTED,
            name="ccdb",
            data={"thread_key": 1, "frontend": "discord"},
        )
        assert event_bus(host).publish(event) == 0

    async def test_no_config_no_subscription(self) -> None:
        host = _host()
        await ContextLinksCog(host, config_path="/nonexistent.json").cog_load()
        assert event_bus(host).kinds() == {}

    async def test_unmatched_title_posts_nothing(self, tmp_path: Path) -> None:
        host = _host()
        surface = await host.frontend_router.create_surface(parent_id="0", title="other")
        cog = ContextLinksCog(host, config_path=_links_config(tmp_path))
        await cog.handle_conversation_started(
            CoreEvent(
                kind=KIND_CONVERSATION_STARTED,
                name="unrelated",
                data={"thread_key": surface.thread_key, "frontend": "console"},
            )
        )
        assert surface.sent == []

    def test_markdown_rendering(self) -> None:
        text = build_context_markdown(
            [
                {"label": "A", "_resolved": "https://a"},
                {"label": "B", "obsidian": "x.md", "_resolved": "obsidian://open?x"},
                {"label": "C", "_resolved": "ftp://c"},
            ]
        )
        assert text.splitlines() == [
            "\U0001f4ce **Context Links**",
            "- [A](https://a)",
            "- B — `x.md`",
            "- C — `ftp://c`",
        ]


class TestConsoleAnnouncesConversations:
    async def test_start_and_spawn_publish_conversation_started(self, tmp_path: Path) -> None:
        from tests.parity_rigs import build_rig

        rig = await build_rig("console", tmp_path)
        bus = event_bus(SimpleNamespace())
        seen: list[CoreEvent] = []

        async def record(event: CoreEvent) -> None:
            seen.append(event)

        bus.subscribe(KIND_CONVERSATION_STARTED, record, owner="test")
        rig.host._events = bus  # type: ignore[attr-defined]
        key = await rig.host.start(
            external_id="owner:1", title="ccdb: plan", prompt="hi", author="owner"
        )
        child = await rig.host.spawn(title="child work", prompt="go", auto_start=False)
        await bus.drain()
        await rig.drain()
        assert [(e.name, e.data["thread_key"], e.data["frontend"]) for e in seen] == [
            ("ccdb: plan", key, "console"),
            ("child work", child, "console"),
        ]
