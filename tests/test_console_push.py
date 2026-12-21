"""Web Push to subscribed devices for the moments that need the person (#1812)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.console_state import ConsoleStateRepository
from claude_discord.console.night import NightSettings
from claude_discord.console.push import (
    ENV_KEY_FILE,
    EVENT_ALERT,
    EVENT_DECISION,
    PushError,
    PushEvent,
    PushNotifier,
    PushSubscriptions,
    audible,
    clean_subscription,
    detect,
    generate_key,
    load_vapid,
    payload,
)
from tests.console_http import console_api, console_http

FCM = "https://fcm.googleapis.com/fcm/send/abc"
APPLE = "https://web.push.apple.com/QGx"
KEYS = {"p256dh": "BNc" + "a" * 60, "auth": "c2VjcmV0"}


def _item(n: int, status: str = "idle", **extra: Any) -> dict[str, Any]:
    return {"id": f"t{n}", "thread_id": str(n), "title": f"Thread {n}", "status": status, **extra}


# -- what is pushed ------------------------------------------------------------------


def test_the_first_pass_is_a_baseline_not_news() -> None:
    events, memory = detect(None, [_item(1, "waiting")], [{"id": 5, "thread_id": "1"}])
    assert events == []
    assert memory.statuses == {"t1": "waiting"} and memory.requests == {"5"}


def test_entering_a_status_that_needs_the_person_is_pushed_once() -> None:
    _, memory = detect(None, [_item(1, "running"), _item(2, "idle"), _item(3, "waiting")], [])
    items = [_item(1, "review"), _item(2, "idle"), _item(3, "waiting")]
    events, memory = detect(memory, items, [])
    assert [(e.item_id, e.kind) for e in events] == [("t1", "review")]
    again, _ = detect(memory, items, [])
    assert again == []


def test_a_finished_turn_is_not_pushed() -> None:
    _, memory = detect(None, [_item(1, "running"), _item(2, "running")], [])
    events, _ = detect(memory, [_item(1, "idle"), _item(2, "candidate")], [])
    assert events == []


def test_each_needing_status_and_a_new_thread_are_pushed_but_snoozed_is_not() -> None:
    _, memory = detect(None, [_item(n, "running") for n in range(1, 5)], [])
    items = [
        _item(1, "waiting"),
        _item(2, "action"),
        _item(3, "error"),
        _item(4, "review", bucket="snoozed"),
        _item(9, "waiting"),
    ]
    events, _ = detect(memory, items, [])
    assert sorted(e.item_id for e in events) == ["t1", "t2", "t3", "t9"]


def test_a_new_card_is_one_message_about_the_card() -> None:
    _, memory = detect(None, [_item(1, "running")], [{"id": 1, "thread_id": "1"}])
    events, _ = detect(
        memory,
        [_item(1, "waiting")],
        [{"id": 1, "thread_id": "1"}, {"id": 2, "thread_id": "1"}, {"id": 3, "thread_id": "77"}],
    )
    assert [(e.item_id, e.kind, e.status) for e in events] == [("t1", EVENT_DECISION, "waiting")]


def test_quiet_hours_keep_only_the_urgent() -> None:
    settings = NightSettings(
        quiet_start="23:00",
        quiet_end="07:00",
        urgent_statuses=("error",),
        urgent_keywords=("本番",),
    )
    events = [
        PushEvent("t1", "a", "waiting", status="waiting"),
        PushEvent("t2", "b", "error", status="error"),
        PushEvent("t3", "本番障害", EVENT_DECISION, status="waiting"),
        PushEvent("t4", "c", EVENT_ALERT, urgent=True),
        PushEvent("t5", "d", EVENT_ALERT),
    ]
    night = datetime(2026, 12, 8, 1, 30).astimezone()
    day = datetime(2026, 12, 8, 12, 0).astimezone()
    assert [e.item_id for e in audible(events, settings, night)] == ["t2", "t3", "t4"]
    assert len(audible(events, settings, day)) == 5
    assert len(audible(events, None, night)) == 5


def test_the_message_carries_the_title_and_the_state_only() -> None:
    data = json.loads(payload(PushEvent("t1", "Deploy", "review", status="review"), "ja"))
    assert data == {
        "title": "Deploy",
        "body": "👀 確認待ち",
        "tag": "relay-t1",
        "url": "/#focus/t1",
    }
    alert = json.loads(payload(PushEvent("t2", "X", EVENT_ALERT, text="CI is red"), "en"))
    assert alert["body"] == "🔔 CI is red"


# -- subscriptions -------------------------------------------------------------------


def test_a_subscription_must_name_a_known_push_service() -> None:
    assert clean_subscription({"endpoint": FCM, "keys": KEYS, "extra": 1}) == {
        "endpoint": FCM,
        "keys": KEYS,
    }
    assert clean_subscription({"endpoint": APPLE, "keys": KEYS})["endpoint"] == APPLE
    for bad in (
        None,
        {"endpoint": "http://fcm.googleapis.com/x", "keys": KEYS},
        {"endpoint": "https://127.0.0.1/x", "keys": KEYS},
        {"endpoint": "https://fcm.googleapis.com.evil.example/x", "keys": KEYS},
        {"endpoint": FCM},
        {"endpoint": FCM, "keys": {"p256dh": "a b", "auth": "x"}},
    ):
        with pytest.raises(PushError):
            clean_subscription(bad)


@pytest.fixture
async def store(tmp_path):
    repo = ConsoleStateRepository(str(tmp_path / "s.db"))
    await repo.init_db()
    return repo


async def test_subscriptions_are_kept_per_device(store) -> None:
    subs = PushSubscriptions(store)
    await subs.add({"endpoint": FCM, "keys": KEYS}, who="me", lang="ja")
    await subs.add({"endpoint": FCM, "keys": KEYS}, who="me", lang="en")
    await subs.add({"endpoint": APPLE, "keys": KEYS}, who="other", lang="ja")
    stored = await subs.all()
    assert [(s["endpoint"], s["lang"]) for s in stored] == [(FCM, "en"), (APPLE, "ja")]
    assert await subs.remove([FCM]) == 1
    assert [s["who"] for s in await subs.all()] == ["other"]


# -- the notifier --------------------------------------------------------------------


class World:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = [_item(1, "running")]
        self.requests: list[dict[str, Any]] = []
        self.settings: NightSettings | None = None
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.status = 201

    async def board(self) -> list[dict[str, Any]]:
        return self.items

    async def open_requests(self) -> list[dict[str, Any]]:
        return self.requests

    async def quiet(self) -> NightSettings | None:
        return self.settings

    async def send(self, subscription: Any, data: str) -> int:
        self.sent.append((subscription["endpoint"], json.loads(data)))
        return self.status


def _notifier(store: ConsoleStateRepository, world: World) -> PushNotifier:
    config = MagicMock(public_key="PUB")
    return PushNotifier(
        PushSubscriptions(store),
        config,
        board=world.board,
        requests=world.open_requests,
        quiet=world.quiet,
        send=world.send,
        clock=lambda: datetime(2026, 12, 8, 12, tzinfo=UTC),
    )


async def test_a_pass_pushes_to_every_device_and_forgets_dropped_ones(store) -> None:
    world = World()
    push = _notifier(store, world)
    await push.subscriptions.add({"endpoint": FCM, "keys": KEYS}, who="me", lang="ja")
    await push.subscriptions.add({"endpoint": APPLE, "keys": KEYS}, who="me", lang="en")
    assert await push.tick() == 0
    world.items = [_item(1, "action")]
    assert await push.tick() == 2
    assert {e for e, _ in world.sent} == {FCM, APPLE}
    assert await push.tick() == 0

    world.status = 410
    world.items = [_item(1, "error")]
    assert await push.tick() == 0
    assert await push.subscriptions.all() == []


async def test_an_alert_rings_through_quiet_hours_only_when_urgent(store) -> None:
    world = World()
    world.settings = NightSettings(quiet_start="00:00", quiet_end="23:59")
    push = _notifier(store, world)
    push._clock = lambda: datetime.now(UTC).replace(hour=12)
    await push.subscriptions.add({"endpoint": FCM, "keys": KEYS}, who="me", lang="en")
    assert await push.alert("t1", "Thread 1", "look", urgent=False) == 0
    assert await push.alert("t2", "Thread 2", "now", urgent=True) == 1
    assert world.sent[-1][1]["body"] == "🔔 now"
    with pytest.raises(PushError):
        await push.alert("t2", "Thread 2", "again", urgent=True)


async def test_a_test_message_goes_only_to_the_persons_own_devices(store) -> None:
    world = World()
    push = _notifier(store, world)
    await push.subscriptions.add({"endpoint": FCM, "keys": KEYS}, who="me", lang="ja")
    await push.subscriptions.add({"endpoint": APPLE, "keys": KEYS}, who="other", lang="ja")
    assert await push.test("me") == 1
    assert world.sent == [(FCM, world.sent[0][1])]


# -- configuration -------------------------------------------------------------------


def test_push_is_off_without_a_key(tmp_path: Path) -> None:
    assert load_vapid({}) is None
    assert load_vapid({ENV_KEY_FILE: str(tmp_path / "missing.pem")}) is None


def test_a_generated_key_loads_and_is_private(tmp_path: Path) -> None:
    path = tmp_path / "vapid.pem"
    public = generate_key(path)
    assert path.stat().st_mode & 0o777 == 0o600
    config = load_vapid({ENV_KEY_FILE: str(path), "CCDB_VAPID_SUBJECT": "https://c.example"})
    assert (
        config is not None and config.public_key == public and config.subject == "https://c.example"
    )
    with pytest.raises(FileExistsError):
        generate_key(path)


# -- routes --------------------------------------------------------------------------


async def _console(tmp_path: Path, monkeypatch, *, key: bool):
    from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
    from claude_discord.console.server import ConsoleServer
    from claude_discord.console.work_repo import WorkItemRepository

    if key:
        pem = tmp_path / "vapid.pem"
        generate_key(pem)
        monkeypatch.setenv(ENV_KEY_FILE, str(pem))
    else:
        monkeypatch.delenv(ENV_KEY_FILE, raising=False)
    db = str(tmp_path / "sessions.db")
    work = WorkItemRepository(db)
    await work.init_db()
    state_repo = ConsoleStateRepository(db)
    await state_repo.init_db()
    api = console_api()
    api.wait_repo = None
    api.decision_repo = None
    return ConsoleServer(
        api,
        work,
        ConsoleAuthenticator(ConsoleAuthConfig(token="tok")),
        port=0,
        state_repo=state_repo,
    )


async def test_without_a_key_nothing_changes(tmp_path, monkeypatch) -> None:
    console = await _console(tmp_path, monkeypatch, key=False)
    assert console.push is None
    client = console_http(console)
    await client.start_server()
    headers = {"Authorization": "Bearer tok", "X-Console-Request": "1"}
    try:
        read = await client.get("/console/api/push", headers=headers)
        assert (await read.json()) == {"enabled": False}
        sub = await client.post(
            "/console/api/push/subscriptions",
            json={"subscription": {"endpoint": FCM, "keys": KEYS}},
            headers=headers,
        )
        assert sub.status == 404
    finally:
        await client.close()


async def test_a_device_subscribes_behind_the_consoles_authentication(
    tmp_path, monkeypatch
) -> None:
    console = await _console(tmp_path, monkeypatch, key=True)
    assert console.push is not None
    sent: list[Any] = []

    async def send(subscription: Any, data: str) -> int:
        sent.append(subscription["endpoint"])
        return 201

    console.push._send = send
    client = console_http(console)
    await client.start_server()
    headers = {"Authorization": "Bearer tok", "X-Console-Request": "1"}
    body = {"subscription": {"endpoint": FCM, "keys": KEYS}, "lang": "en"}
    try:
        assert (await client.get("/console/api/push")).status == 401
        assert (await client.post("/console/api/push/subscriptions", json=body)).status in (
            401,
            403,
        )
        info = await (await client.get("/console/api/push", headers=headers)).json()
        assert info["enabled"] is True and info["public_key"] == console.push.public_key
        made = await client.post("/console/api/push/subscriptions", json=body, headers=headers)
        assert made.status == 201
        mine = await client.get(f"/console/api/push?endpoint={FCM}", headers=headers)
        assert (await mine.json())["subscribed"] is True
        bad = {"subscription": {"endpoint": "https://evil.example/x", "keys": KEYS}}
        refused = await client.post("/console/api/push/subscriptions", json=bad, headers=headers)
        assert refused.status == 400
        tested = await client.post("/console/api/push/test", json={}, headers=headers)
        assert (await tested.json())["sent"] == 1 and sent == [FCM]
        gone = await client.delete(
            "/console/api/push/subscriptions", json={"endpoint": FCM}, headers=headers
        )
        assert (await gone.json())["removed"] == 1
        worker = await client.get("/sw.js")
        assert worker.status == 200 and worker.headers["Cache-Control"] == "no-cache"
        assert "showNotification" in await worker.text()
    finally:
        await client.close()


async def test_an_agent_alert_on_the_control_plane(tmp_path) -> None:
    from claude_discord.database.models import init_db
    from claude_discord.database.notification_repo import NotificationRepository
    from claude_discord.ext.api_server import ApiServer

    path = str(tmp_path / "api.db")
    await init_db(path)
    notifications = NotificationRepository(path)
    await notifications.init_db()
    bot = MagicMock()
    bot.cogs = {}
    server = ApiServer(repo=notifications, bot=bot, default_channel_id=1, host="127.0.0.1", port=0)
    client = TestClient(TestServer(server.app))
    await client.start_server()
    try:
        assert (await client.post("/api/threads/42/push", json={})).status == 503
        store = ConsoleStateRepository(str(tmp_path / "s.db"))
        await store.init_db()
        world = World()
        world.items = [_item(42, "idle")]
        push = _notifier(store, world)
        await push.subscriptions.add({"endpoint": FCM, "keys": KEYS}, who="me", lang="ja")
        console = MagicMock()
        console.push = push
        console._board_items = world.board
        server._console = console
        bad = await client.post("/api/threads/42/push", json={"text": "x" * 500})
        assert bad.status == 400
        assert (await client.post("/api/threads/42/push", json={"urgent": "yes"})).status == 400
        sent = await client.post("/api/threads/42/push", json={"text": "CI red", "urgent": True})
        assert (await sent.json()) == {"sent": 1, "urgent": True}
        assert world.sent[-1][1] == {
            "title": "Thread 42",
            "body": "🔔 CI red",
            "tag": "relay-t42",
            "url": "/#focus/t42",
        }
        assert (await client.post("/api/threads/42/push", json={})).status == 429
    finally:
        await client.close()


async def test_separate_routine_incidents_can_alert_immediately(store) -> None:
    world = World()
    push = _notifier(store, world)
    await push.subscriptions.add({"endpoint": FCM, "keys": KEYS}, who="me", lang="en")
    assert await push.routine_failure("sample", "failed") == 1
    assert await push.routine_failure("sample", "failed") == 1
