"""Reaching a conversation through the FrontendRouter (#1846).

The parity scenarios prove the end-to-end behaviour on each frontend; these
pin the pieces a scenario cannot see: which frontend a parent id opens on,
that a Teams mark is said once and cleared by a reply, and that a bad
``/api/tasks`` parent is the caller's 400.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from claude_discord.conversation_reach import Located, locate_conversation
from claude_discord.teams_integration import FrontendRouter
from claude_teams.frontend import TeamsFrontend
from tests.parity_rigs import TEAMS_CHANNEL, build_rig
from tests.test_teams_frontend import SERVICE_URL, Creator, FakeLedger, NullConnector


def _teams() -> TeamsFrontend:
    return TeamsFrontend(
        NullConnector(),
        FakeLedger(),
        create_conversation=Creator(),
        default_service_url=SERVICE_URL,
    )


@pytest.mark.parametrize(
    ("parent_id", "claimed"),
    [
        ("19:abc@thread.tacv2", True),
        ("a:1xyz", True),
        ("4001", False),
        ("", False),
        (":nohead", False),
        ("19:", False),
    ],
)
def test_teams_claims_only_its_own_ids(parent_id: str, claimed: bool) -> None:
    assert _teams().claims_parent(parent_id) is claimed


async def test_router_opens_a_teams_parent_on_teams_and_the_rest_on_the_primary(
    tmp_path: Path,
) -> None:
    rig = await build_rig("teams", tmp_path)
    router = rig.router

    assert router.frontend_for_parent(TEAMS_CHANNEL) == "teams"
    assert router.frontend_for_parent("4001") is None
    assert router.frontend_for_parent(4001) is None

    surface = await router.create_surface(parent_id=TEAMS_CHANNEL, title="t")
    assert surface.frontend == "teams"


def test_attach_host_needs_a_registered_frontend() -> None:
    router = FrontendRouter(_teams())
    with pytest.raises(ValueError):
        router.attach_host("console", object())


async def test_locate_finds_a_teams_conversation_and_not_an_unknown_key(tmp_path: Path) -> None:
    rig = await build_rig("teams", tmp_path)
    key = await rig.open_conversation()

    located = await locate_conversation(rig.bot, key)
    assert isinstance(located, Located)
    assert located.frontend == "teams"
    assert located.host is rig.host
    assert await locate_conversation(rig.bot, 123456789) is None
    assert await locate_conversation(rig.bot, "not a key") is None


async def test_a_teams_mark_is_said_once_and_a_reply_clears_it(tmp_path: Path) -> None:
    rig = await build_rig("teams", tmp_path)
    key = await rig.open_conversation()

    first = await rig.host.set_outcome(key, "waiting")
    again = await rig.host.set_outcome(key, "waiting")
    said = [t for t in await rig.visible_text(key) if "Waiting for your reply" in t]

    assert first.changed and not again.changed
    assert first.name.startswith("❓")
    assert len(said) == 1, said

    await rig.reply(key, "here is my answer")
    await rig.drain()
    cleared = await rig.host.set_outcome(key, None)
    assert not cleared.changed, "the reply should already have cleared the marker"


async def test_inject_into_an_unknown_teams_key_is_a_lookup_error(tmp_path: Path) -> None:
    rig = await build_rig("teams", tmp_path)
    with pytest.raises(LookupError):
        await rig.host.inject(987654321, "hello", author="wait", interrupt=False)


async def test_a_bad_task_parent_is_a_400_not_a_name_clash(tmp_path: Path) -> None:
    from tests.parity_scenarios import _control_plane

    rig = await build_rig("teams", tmp_path)
    async with _control_plane(rig) as (client, _):
        response = await client.post(
            "/api/tasks",
            json={
                "name": "bad parent",
                "prompt": "p",
                "interval_seconds": 60,
                "channel_id": "not-a-channel",
            },
        )
        body = await response.json()
    assert response.status == 400
    assert "channel_id" in body["error"]
