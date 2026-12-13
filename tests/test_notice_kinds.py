"""``POST /api/notify`` with a ``kind``: a card, an investigation thread or a daily digest.

Composed as a deployment without Discord (the Console is primary), where a notice with no
conversation of its own lands in the standing Notifications conversation.
"""

from __future__ import annotations

from datetime import datetime, time
from pathlib import Path
from typing import Any

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.database.decision_repo import DecisionRequestRepository
from claude_discord.database.frontend_thread_repo import FrontendThreadRepository
from claude_discord.database.lineage_repo import ThreadLineageRepository
from claude_discord.database.notice_repo import NoticeRepository
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.notice_kinds import (
    NOTICE_ORIGIN,
    Notice,
    NoticeConfig,
    NoticeError,
    action_spec,
    card_key,
    digest_due,
    parse_notice,
)
from tests.parity_rigs import ConsoleRig, build_rig

DISCORD_CHANNEL = 1_400_000_000_000_000_001


async def _rig(tmp_path: Path) -> ConsoleRig:
    rig = await build_rig("console", tmp_path)
    assert isinstance(rig, ConsoleRig)
    rig.bot.channel_id = 0
    return rig


async def _api(rig: ConsoleRig, config: NoticeConfig | None = None) -> ApiServer:
    notifications = NotificationRepository(rig.db_path)
    await notifications.init_db()
    api = ApiServer(
        repo=notifications, bot=rig.bot, session_repo=rig.sessions, host="127.0.0.1", port=0
    )
    api.console_conversations = rig.console_conversations
    api.components = type("C", (), {"frontend_threads": FrontendThreadRepository(rig.db_path)})()
    api.decision_repo = DecisionRequestRepository(rig.db_path)
    api.lineage_repo = ThreadLineageRepository(rig.db_path)
    notices = NoticeRepository(rig.db_path)
    await notices.init_db()
    api.notice_repo = notices
    if config is not None:
        api.notice_router.config = config
    return api


async def _notifications(rig: ConsoleRig) -> tuple[int, list[str]]:
    surface = await rig.router.standing_surface("standing:notifications", "notifications")
    assert surface is not None
    key = int(surface.thread_key)
    return key, await rig.visible_text(key)


async def _post(api: ApiServer, *bodies: dict[str, Any]) -> list[tuple[int, dict[str, Any]]]:
    out = []
    async with TestClient(TestServer(api.app)) as client:
        for body in bodies:
            response = await client.post("/api/notify", json=body)
            out.append((response.status, await response.json()))
    return out


# -- parsing ------------------------------------------------------------------------------


def test_no_kind_is_not_routed() -> None:
    assert parse_notice({"message": "x"}, "x") is None


def test_an_unknown_kind_is_refused() -> None:
    with pytest.raises(NoticeError):
        parse_notice({"kind": "urgent"}, "x")


@pytest.mark.parametrize("key", ["", "   ", 5, "x" * 201])
def test_a_bad_key_is_refused(key: object) -> None:
    with pytest.raises(NoticeError):
        parse_notice({"kind": "action", "key": key}, "x")


def test_a_missing_key_is_derived_from_the_title() -> None:
    one = parse_notice({"kind": "incident", "title": "Job X failed"}, "run 1")
    two = parse_notice({"kind": "incident", "title": "Job X failed"}, "run 2")
    assert one is not None and two is not None
    assert one.key == two.key


def test_a_long_key_becomes_a_stable_card_key() -> None:
    long = "teams-unreplied:19:abcdefghijklmnopqrstuvwxyz0123456789@thread.v2"
    assert card_key(long) == card_key(long)
    assert len(card_key(long)) <= 40
    assert card_key("job-failing:nightly") == "job-failing:nightly"


def test_an_action_card_fits_the_card_limits() -> None:
    notice = Notice("action", "k", "", "**Meeting in 21 minutes**\n" + "y" * 500)
    spec = action_spec(notice, "ja")
    assert spec.title == "Meeting in 21 minutes"
    assert len(spec.context) <= 140
    assert spec.detail["materials"].startswith("**Meeting")


def test_config_reads_the_environment() -> None:
    config = NoticeConfig.from_env(
        {
            "CCDB_NOTIFY_DIGEST_TIME": "07:30",
            "CCDB_NOTIFY_INCIDENT_COOLDOWN_SECONDS": "60",
            "CCDB_NOTIFY_INCIDENT_MAX_OPEN": "5",
            "CCDB_NOTIFY_LANG": "en",
        }
    )
    assert config == NoticeConfig(time(7, 30), 60, 5, "en")
    assert NoticeConfig.from_env({"CCDB_NOTIFY_DIGEST_TIME": "25:00"}).digest_at == time(8, 0)


def test_the_digest_is_due_once_a_day_after_its_time() -> None:
    at = time(8, 0)
    assert not digest_due(datetime(2026, 1, 2, 7, 59), at, None)
    assert digest_due(datetime(2026, 1, 2, 8, 0), at, "2026-01-01")
    assert not digest_due(datetime(2026, 1, 2, 9, 0), at, "2026-01-02")


# -- kind absent ----------------------------------------------------------------------------


async def test_without_kind_the_notice_is_posted_as_before(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    [(status, body)] = await _post(await _api(rig), {"message": "plain", "title": "T"})
    assert status == 200 and body["rerouted"] is True
    _, texts = await _notifications(rig)
    assert any("plain" in t for t in texts)


async def test_an_invalid_kind_is_a_400(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    [(status, _)] = await _post(await _api(rig), {"message": "m", "kind": "nope"})
    assert status == 400


# -- action ---------------------------------------------------------------------------------


async def test_an_action_becomes_one_card_replaced_by_key(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig)
    results = await _post(
        api,
        {"message": "Reply to A", "title": "Unreplied chat", "kind": "action", "key": "chat:1"},
        {"message": "Reply to A (2)", "title": "Unreplied chat", "kind": "action", "key": "chat:1"},
        {"message": "Meeting soon", "title": "Meeting in 21 min", "kind": "action", "key": "m:9"},
    )
    assert [s for s, _ in results] == [200, 200, 200]
    assert results[0][1]["status"] == "carded"
    assert api.decision_repo is not None
    open_cards = await api.decision_repo.list_open()
    assert sorted(c.key for c in open_cards) == ["chat:1", "m:9"]
    chat = next(c for c in open_cards if c.key == "chat:1")
    assert chat.kind == "action" and chat.origin == NOTICE_ORIGIN
    assert chat.detail["materials"] == "Reply to A (2)"
    key, texts = await _notifications(rig)
    assert chat.thread_id == key
    assert not any("Reply to A" in t for t in texts)  # a card, not a feed line


async def test_an_action_card_reaches_the_secretary_home(tmp_path: Path) -> None:
    from claude_discord.console.secretary import build_secretary

    rig = await _rig(tmp_path)
    api = await _api(rig)
    await _post(api, {"message": "Do it", "title": "Sign the form", "kind": "action"})
    key, _ = await _notifications(rig)
    assert api.decision_repo is not None
    requests = [r.as_dict() for r in await api.decision_repo.list_open()]
    item = {"id": f"t{key}", "thread_id": str(key), "status": "standing", "title": "🔔"}
    home = build_secretary([item], requests)
    assert [c["card"]["title"] for c in home["decide"]] == ["Sign the form"]


# -- incident -------------------------------------------------------------------------------


async def test_an_incident_opens_one_thread_and_adds_repeats_to_it(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig, NoticeConfig(cooldown_seconds=0))
    relayed: list[tuple[int, str]] = []

    async def relay(thread_id: int, *, from_thread: int, prompt: str) -> int:
        relayed.append((thread_id, prompt))
        return 202

    api.relay_notice = relay  # type: ignore[method-assign]
    incident = {"message": "job failed 3 times", "title": "Job X", "kind": "incident", "key": "j:x"}
    first, second = await _post(api, incident, {**incident, "message": "failed again"})
    assert first[0] == 201 and first[1]["status"] == "spawned"
    assert second[1]["status"] == "forwarded"
    assert second[1]["thread_id"] == first[1]["thread_id"]
    assert relayed and relayed[0][0] == int(first[1]["thread_id"])
    assert "failed again" in relayed[0][1]
    conversation = await rig.console_conversations.get(int(first[1]["thread_id"]))
    assert conversation is not None and "Job X" in conversation.name
    key, _ = await _notifications(rig)
    assert api.lineage_repo is not None
    assert await api.lineage_repo.parent_of(int(first[1]["thread_id"])) == key


async def test_repeats_within_the_cooldown_are_held(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig, NoticeConfig(cooldown_seconds=3600))
    incident = {"message": "disk 95%", "kind": "incident", "key": "disk:/"}
    results = await _post(api, incident, incident, incident)
    assert [b["status"] for _, b in results] == ["spawned", "held", "held"]
    assert api.notice_repo is not None
    record = await api.notice_repo.incident("disk:/")
    assert record is not None and record.held == 2


async def test_a_finished_thread_is_replaced_after_the_cooldown(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig, NoticeConfig(cooldown_seconds=0))
    incident = {"message": "svc down", "kind": "incident", "key": "svc"}
    [(_, first)] = await _post(api, incident)
    api.thread_finished = _always(True)  # type: ignore[method-assign]
    [(_, second)] = await _post(api, incident)
    assert second["status"] == "spawned"
    assert second["thread_id"] != first["thread_id"]


async def test_a_finished_thread_within_the_cooldown_does_not_respawn(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig, NoticeConfig(cooldown_seconds=3600))
    incident = {"message": "svc down", "kind": "incident", "key": "svc"}
    await _post(api, incident)
    api.thread_finished = _always(True)  # type: ignore[method-assign]
    [(_, second)] = await _post(api, incident)
    assert second["status"] == "held"


async def test_the_open_incident_cap_falls_back_to_a_line(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig, NoticeConfig(max_open_incidents=1))
    results = await _post(
        api,
        {"message": "a broke", "kind": "incident", "key": "a"},
        {"message": "b broke", "kind": "incident", "key": "b"},
    )
    assert results[0][1]["status"] == "spawned"
    assert results[1][1]["status"] == "sent" and results[1][1]["deferred"] is True
    _, texts = await _notifications(rig)
    assert any("b broke" in t for t in texts)


def _always(value: bool) -> Any:
    async def answer(_thread_id: int) -> bool:
        return value

    return answer


# -- fyi ------------------------------------------------------------------------------------


async def test_fyi_waits_for_one_daily_digest(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig, NoticeConfig(digest_at=time(8, 0)))
    results = await _post(
        api,
        {"message": "Video published", "kind": "fyi"},
        {"message": "Dependabot merged 3 PRs", "title": "Dependabot", "kind": "fyi"},
    )
    assert [b["status"] for _, b in results] == ["queued", "queued"]
    _, before = await _notifications(rig)
    assert not any("Video published" in t for t in before)

    router = api.notice_router
    assert await router.post_digest(datetime(2026, 1, 2, 7, 0).astimezone()) is False
    assert await router.post_digest(datetime(2026, 1, 2, 8, 1).astimezone()) is True
    _, after = await _notifications(rig)
    digest = [t for t in after if "Video published" in t]
    assert len(digest) == 1 and "Dependabot" in digest[0]
    # Once a day, and a day with nothing to tell posts nothing.
    assert await router.post_digest(datetime(2026, 1, 2, 9, 0).astimezone()) is False
    assert await router.post_digest(datetime(2026, 1, 3, 8, 5).astimezone()) is False
    _, last = await _notifications(rig)
    assert len(last) == len(after)


async def test_a_pending_fyi_with_the_same_key_is_replaced(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    api = await _api(rig)
    await _post(
        api,
        {"message": "status: 1 task", "kind": "fyi", "key": "automation"},
        {"message": "status: 2 tasks", "kind": "fyi", "key": "automation"},
    )
    assert api.notice_repo is not None
    assert [p.message for p in await api.notice_repo.pending_fyi()] == ["status: 2 tasks"]


# -- deployments with a reachable target ----------------------------------------------------


async def test_a_kind_does_not_change_a_notice_with_its_own_conversation(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    [(status, body)] = await _post(
        await _api(rig), {"message": "report", "thread_name": "Weekly", "kind": "fyi"}
    )
    assert status == 200 and body["thread_name"] == "Weekly"


async def test_a_gone_conversation_is_still_a_404_with_a_kind(tmp_path: Path) -> None:
    rig = await _rig(tmp_path)
    ledger = FrontendThreadRepository(rig.db_path)
    gone = await ledger.register("discord", str(DISCORD_CHANNEL + 5))
    [(status, _)] = await _post(
        await _api(rig), {"message": "hi", "channel_id": gone, "kind": "action"}
    )
    assert status == 404


# -- the same failure as an alert (POST /api/events) ----------------------------------------


def test_fingerprints_ignore_markup() -> None:
    from claude_discord.incident_ledger import fingerprint

    assert fingerprint("⚠️ **Job X** failed!\n\nexit 1") == fingerprint("🔎 Job X failed exit 1")
    assert fingerprint("Job X failed") != fingerprint("Job Y failed")


async def test_an_incident_joins_the_thread_of_the_same_alert(tmp_path: Path) -> None:
    from claude_discord.incident_ledger import incident_ledger

    rig = await _rig(tmp_path)
    api = await _api(rig)
    incident_ledger(rig.bot).note_alert("⚠️ nightly job failed: exit 1", 4242)
    api.thread_finished = _always(False)  # type: ignore[method-assign]
    [(status, body)] = await _post(
        api,
        {"message": "🔎 nightly job failed: exit 1", "kind": "incident", "key": "job:nightly"},
    )
    assert status == 200 and body["status"] == "merged" and body["thread_id"] == "4242"
    assert api.notice_repo is not None
    record = await api.notice_repo.incident("job:nightly")
    assert record is not None and record.thread_id == 4242


async def test_an_incident_notice_is_remembered_for_the_alert_path(tmp_path: Path) -> None:
    from claude_discord.incident_ledger import incident_ledger

    rig = await _rig(tmp_path)
    await _post(await _api(rig), {"message": "disk 97%", "kind": "incident", "key": "disk"})
    assert incident_ledger(rig.bot).incident_seen("⚠️ disk 97%")
