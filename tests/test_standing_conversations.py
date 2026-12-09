"""A deployment without Discord loses no notice (#1868).

Composed as ``CCDB_FRONTENDS=console,teams``: the Console is primary, Teams is
added, and there is no Discord login. Every notice that used to address a
Discord channel must land somewhere a person reads.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.cogs.collision_watch import CollisionWatchCog
from claude_discord.database.conversation_label_repo import ConversationLabelRepository
from claude_discord.database.frontend_thread_repo import FrontendThreadRepository
from claude_discord.database.lounge_repo import LoungeRepository
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.teams_integration import TeamsSessionHost
from claude_teams.frontend import TeamsFrontend
from tests.parity_rigs import TEAMS_CHANNEL, ConsoleRig, build_rig
from tests.test_teams_frontend import SERVICE_URL, Creator, FakeLedger, NullConnector

DISCORD_CHANNEL = 1_400_000_000_000_000_001


async def _deployment(tmp_path: Path) -> ConsoleRig:
    rig = await build_rig("console", tmp_path)
    assert isinstance(rig, ConsoleRig)
    teams = TeamsFrontend(
        NullConnector(),
        FakeLedger(),
        create_conversation=Creator(),
        default_service_url=SERVICE_URL,
    )
    rig.router.add(teams)
    rig.router.attach_host(
        teams.name,
        TeamsSessionHost(
            app_id="bot",
            frontend=teams,
            ledger=FakeLedger(),
            session_repo=rig.sessions,
            backend_factory=None,
            backend_settings=None,
            labels=ConversationLabelRepository(rig.db_path),
        ),
    )
    rig.bot.channel_id = 0
    return rig


async def _api(rig: ConsoleRig, **kwargs: Any) -> ApiServer:
    notifications = NotificationRepository(rig.db_path)
    await notifications.init_db()
    api = ApiServer(
        repo=notifications,
        bot=rig.bot,
        session_repo=rig.sessions,
        host="127.0.0.1",
        port=0,
        **kwargs,
    )
    api.console_conversations = rig.console_conversations
    api.components = type("C", (), {"frontend_threads": FrontendThreadRepository(rig.db_path)})()
    return api


async def _standing(rig: ConsoleRig, purpose: str) -> list[str]:
    surface = await rig.router.standing_surface(f"standing:{purpose}", purpose)
    assert surface is not None
    return await rig.visible_text(int(surface.thread_key))


@pytest.mark.parametrize("target", [None, DISCORD_CHANNEL])
async def test_a_notice_without_a_reachable_target_lands_in_notifications(
    tmp_path: Path, target: int | None
) -> None:
    rig = await _deployment(tmp_path)
    body: dict[str, Any] = {"message": "nightly job failed", "title": "Scheduler"}
    if target is not None:
        body["channel_id"] = target
    async with TestClient(TestServer((await _api(rig)).app)) as client:
        response = await client.post("/api/notify", json=body)
        payload = await response.json()
    assert response.status == 200, payload
    assert payload["rerouted"] is True
    assert payload["frontend"] == "console"
    assert any("nightly job failed" in t for t in await _standing(rig, "notifications"))


async def test_the_notifications_conversation_is_reused(tmp_path: Path) -> None:
    rig = await _deployment(tmp_path)
    async with TestClient(TestServer((await _api(rig)).app)) as client:
        first = await (await client.post("/api/notify", json={"message": "one"})).json()
        second = await (await client.post("/api/notify", json={"message": "two"})).json()
    assert first["thread_id"] == second["thread_id"]


async def test_a_gone_conversation_is_still_a_404(tmp_path: Path) -> None:
    """#1861: a sender that keeps one conversation recreates it on 404."""
    rig = await _deployment(tmp_path)
    ledger = FrontendThreadRepository(rig.db_path)
    gone = await ledger.register("discord", str(DISCORD_CHANNEL + 5))
    async with TestClient(TestServer((await _api(rig)).app)) as client:
        response = await client.post("/api/notify", json={"message": "hi", "channel_id": gone})
    assert response.status == 404


async def test_a_thread_name_opens_its_own_conversation(tmp_path: Path) -> None:
    rig = await _deployment(tmp_path)
    async with TestClient(TestServer((await _api(rig)).app)) as client:
        response = await client.post(
            "/api/notify", json={"message": "report body", "thread_name": "Weekly report"}
        )
        payload = await response.json()
    assert response.status == 200, payload
    key = int(payload["thread_id"])
    assert (await rig.title(key)) == "Weekly report"
    assert any("report body" in t for t in await rig.visible_text(key))


async def test_the_lounge_echo_reaches_the_console(tmp_path: Path) -> None:
    rig = await _deployment(tmp_path)
    lounge = LoungeRepository(rig.db_path)
    api = await _api(rig, lounge_repo=lounge, lounge_channel_id=DISCORD_CHANNEL)
    async with TestClient(TestServer(api.app)) as client:
        response = await client.post(
            "/api/lounge", json={"message": "starting the deploy", "label": "night-shift"}
        )
    assert response.status in (200, 201)
    assert any("starting the deploy" in t for t in await _standing(rig, "lounge"))


async def test_the_collision_echo_reaches_the_console(tmp_path: Path) -> None:
    rig = await _deployment(tmp_path)
    cog = CollisionWatchCog(rig.bot, tracker=None, registry=None, lounge_channel_id=DISCORD_CHANNEL)
    await cog._mirror_to_lounge_channel("two sessions edit shared.py")
    assert any("shared.py" in t for t in await _standing(rig, "lounge"))


async def test_automation_opens_where_the_deployment_says(tmp_path: Path) -> None:
    from claude_discord.core_events import open_event_surface

    rig = await _deployment(tmp_path)
    assert (await open_event_surface(rig.bot, "alert")).frontend == "console"  # type: ignore[union-attr]
    rig.bot.event_parent_id = TEAMS_CHANNEL
    assert (await open_event_surface(rig.bot, "alert")).frontend == "teams"  # type: ignore[union-attr]
