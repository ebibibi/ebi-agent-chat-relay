"""Secretary mode: the home built from the board and the agents' decision requests, and the
trial metrics (docs/console.md, ADR-0024)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from aiohttp.test_utils import TestClient

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.secretary import (
    IDLE_DAYS,
    MAX_CARDS,
    MAX_QUICK,
    SecretaryEventRepository,
    build_secretary,
)
from claude_discord.console.server import ConsoleServer
from claude_discord.console.surface import apply_outcome
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.decision_repo import DecisionRequestRepository
from claude_discord.decision_request import parse_request
from claude_discord.thread_marker import OUTCOME_WAITING
from tests.console_http import console_api, console_http
from tests.console_sessions import AUTH, WRITE
from tests.console_sessions import env as env
from tests.console_sessions import settle as _settle
from tests.console_sessions import start_conversation as _start
from tests.test_decision_requests import _good

# 12:00 in Tokyo, so "today" is the same date in UTC and in local time for the fixtures.
NOW = datetime(2026, 11, 14, 3, 0, tzinfo=UTC)
TOKEN = "t" * 40


def _ts(delta: timedelta) -> str:
    return (NOW + delta).strftime("%Y-%m-%dT%H:%M:%SZ")


def _item(item_id: str, **over):
    base = {
        "id": item_id,
        "title": f"Item {item_id}",
        "thread_id": item_id.lstrip("t") or "1",
        "status": "waiting",
        "bucket": "me",
        "priority": 2,
        "due_at": None,
        "overdue": False,
        "parent_id": None,
        "last_activity_at": _ts(-timedelta(hours=1)),
        "focus": 120,
        "actionable": True,
        "running": False,
    }
    base.update(over)
    return base


def _request(thread: int, *, rid: int = 1, kind: str = "waiting", origin: str = "mark", **over):
    """A stored request as the board reads it (DecisionRequest.as_dict())."""
    base = {
        "id": rid,
        "thread_id": str(thread),
        "source_thread_id": str(thread),
        "key": "",
        "kind": kind,
        "origin": origin,
        "card": {
            "title": f"Decide {thread}",
            "context": "What this is about, from zero.",
            "options": [
                {"label": "A", "effect": "Does A", "recommended": True},
                {"label": "B", "effect": "Does B", "recommended": False},
            ],
            "deadline": "Today",
        },
        "detail": {"about": "x"},
        "created_at": _ts(-timedelta(minutes=30)),
    }
    base.update(over)
    return base


# -- the summary: deterministic, no model ----------------------------------


def test_only_written_requests_become_cards_ranked_like_focus() -> None:
    items = [
        _item("t1", focus=120),
        _item("t2", focus=320, status="action"),
        _item("t3", focus=220, status="error"),
        _item("t4", focus=120, last_activity_at=_ts(-timedelta(hours=5))),
        _item("t6", status="review", bucket="me"),
    ]
    requests = [
        _request(1, rid=1),
        _request(2, rid=2, kind="action"),
        _request(4, rid=4),
        _request(6, rid=6, kind="review"),
    ]
    out = build_secretary(items, requests, now=NOW)
    assert [c["id"] for c in out["decide"]] == ["t2", "t4", "t1"]
    card = out["decide"][0]
    assert card["request_id"] == 2
    assert card["card"]["title"] == "Decide 2"
    assert card["detail"] == {"about": "x"}
    assert card["since"] == _ts(-timedelta(minutes=30))
    assert card["thread_id"] == "2"
    assert [c["id"] for c in out["review"]] == ["t6"]
    # t3 failed and nobody wrote a request: listed apart, never summarised by a model.
    assert [u["id"] for u in out["unexplained"]] == ["t3"]
    assert out["unexplained"][0]["status"] == "error"
    assert out["calm"] is False


def test_an_item_waiting_with_no_request_is_shown_as_unexplained() -> None:
    items = [_item("t1", ai={"next_step": "Sign in", "reason": "MFA"})]
    out = build_secretary(items, [], now=NOW)
    assert out["decide"] == []
    (entry,) = out["unexplained"]
    assert entry == {
        "id": "t1",
        "title": "Item t1",
        "status": "waiting",
        "since": _ts(-timedelta(hours=1)),
    }


def test_a_request_is_hidden_once_its_thread_is_finished_or_gone() -> None:
    items = [
        _item("t2", status="candidate", bucket="candidate", focus=None),
        _item("t3", status="idle", focus=None),  # marker cleared by a reply about something else
        _item("t4", archived=True),
        _item("t5", status="done", bucket="done", focus=None),
    ]
    requests = [_request(n, rid=n) for n in (2, 3, 4, 5, 9)]  # 9: no such item
    out = build_secretary(items, requests, now=NOW)
    # Finished, archived or gone: hidden. An open request with its marker cleared
    # still stands (#1434): it is closed only by an answer, its agent or the thread finishing.
    assert [c["request_id"] for c in out["decide"]] == [3]
    assert out["unexplained"] == []


def test_answering_one_of_several_cards_keeps_the_others_while_the_thread_runs() -> None:
    # #1503: the thread asked four things; the person answered the first (closed server-side),
    # which started a turn. The three still open must not vanish while that turn runs.
    items = [_item("t1", status="running", bucket="ai", running=True, focus=None)]
    requests = [_request(1, rid=n, key=f"k{n}") for n in (2, 3, 4)]
    out = build_secretary(items, requests, now=NOW)
    assert [c["request_id"] for c in out["decide"]] == [2, 3, 4]
    assert [r["id"] for r in out["working"]] == ["t1"]
    queued = [_item("t1", status="idle", queued=True, focus=None)]
    assert len(build_secretary(queued, requests, now=NOW)["decide"]) == 3


def test_one_thread_may_carry_two_questions() -> None:
    requests = [_request(1, rid=5, key="b"), _request(1, rid=3, key="a")]
    out = build_secretary([_item("t1")], requests, now=NOW)
    assert [c["request_id"] for c in out["decide"]] == [3, 5]
    assert out["unexplained"] == []


def test_cards_are_capped() -> None:
    total = MAX_CARDS + 5
    items = [_item(f"t{n}", focus=100 + n) for n in range(1, total + 1)]
    requests = [_request(n, rid=n) for n in range(1, total + 1)]
    out = build_secretary(items, requests, now=NOW)
    assert len(out["decide"]) == MAX_CARDS
    assert out["decide_more"] == 5


def test_agents_at_work_and_todays_finished_work_are_listed() -> None:
    items = [
        _item("t1", status="running", bucket="ai", running=True, focus=None),
        _item("t2", status="done", bucket="done", focus=None),
        _item("t3", status="candidate", bucket="candidate", focus=None),
        _item(
            "t4",
            status="done",
            bucket="done",
            focus=None,
            last_activity_at=_ts(-timedelta(days=2)),
        ),
    ]
    out = build_secretary(items, now=NOW)
    assert [r["id"] for r in out["working"]] == ["t1"]
    assert {r["id"] for r in out["done_today"]} == {"t2", "t3"}
    assert next(r for r in out["done_today"] if r["id"] == "t3")["candidate"] is True
    assert out["calm"] is True


def test_completion_candidates_become_cards_newest_first() -> None:
    # #1828: a candidate is confirmed (or sent back) with one tap, not looked up in a list.
    items = [
        _item(
            "t1",
            status="candidate",
            bucket="candidate",
            focus=None,
            last_activity_at=_ts(-timedelta(hours=3)),
        ),
        _item(
            "t2",
            status="candidate",
            bucket="candidate",
            focus=None,
            last_activity_at=_ts(-timedelta(minutes=5)),
            parent_id="t9",
        ),
        _item(
            "t3",
            status="candidate",
            bucket="snoozed",
            focus=None,
            snoozed_until=_ts(timedelta(hours=5)),
        ),
        _item("t4", status="candidate", bucket="candidate", focus=None, archived=True),
    ]
    out = build_secretary(items, now=NOW)
    assert [c["id"] for c in out["candidates"]] == ["t2", "t1"]
    assert out["candidates"][0] == {
        "id": "t2",
        "title": "Item t2",
        "since": _ts(-timedelta(minutes=5)),
    }
    assert out["candidates_more"] == 0


def test_a_snoozed_wait_without_a_request_is_not_carded() -> None:
    # "Later" on an unexplained card snoozes the item; it must then leave the home.
    items = [_item("t1"), _item("t2", snoozed_until=_ts(timedelta(hours=20)))]
    out = build_secretary(items, now=NOW)
    assert [u["id"] for u in out["unexplained"]] == ["t1"]


def test_stopped_threads_become_cards_recent_first() -> None:
    # #1828: the agent ended its turn without a marker and nothing is finished.
    items = [
        _item("t1", status="idle", focus=None, last_activity_at=_ts(-timedelta(hours=5))),
        _item("t2", status="idle", focus=None, last_activity_at=_ts(-timedelta(minutes=10))),
        # Too old to still be on the person's mind.
        _item(
            "t3",
            status="idle",
            focus=None,
            last_activity_at=_ts(-timedelta(days=IDLE_DAYS, hours=1)),
        ),
        # A child's stop is its parent's to handle.
        _item("t4", status="idle", focus=None, parent_id="t1"),
        _item("t5", status="idle", focus=None, snoozed_until=_ts(timedelta(hours=2))),
        _item("t6", status="idle", focus=None, queued=True),
        _item("t7", status="idle", focus=None, archived=True),
        _item("c1", status="idle", focus=None, thread_id=None),  # a capture, not a thread
    ]
    out = build_secretary(items, now=NOW)
    assert [c["id"] for c in out["idle"]] == ["t2", "t1"]
    assert out["idle"][0] == {"id": "t2", "title": "Item t2", "since": _ts(-timedelta(minutes=10))}
    assert out["idle_more"] == 0


def test_a_thread_waiting_on_a_registered_job_is_not_stopped() -> None:
    # The relay resumes it with the job's result; there is no next move to pick.
    items = [
        _item("t1", status="idle", focus=None, awaiting_job=True),
        _item("t2", status="idle", focus=None),
    ]
    out = build_secretary(items, now=NOW)
    assert [c["id"] for c in out["idle"]] == ["t2"]


def test_a_stopped_thread_with_an_open_request_is_carded_once() -> None:
    items = [_item("t1", status="idle", focus=None)]
    out = build_secretary(items, [_request(1, rid=1)], now=NOW)
    assert [c["id"] for c in out["decide"]] == ["t1"]
    assert out["idle"] == []


def test_one_tap_cards_are_capped() -> None:
    total = MAX_QUICK + 4
    items = [
        _item(f"t{n}", status="idle", focus=None, last_activity_at=_ts(-timedelta(minutes=n)))
        for n in range(1, total + 1)
    ]
    out = build_secretary(items, now=NOW)
    assert len(out["idle"]) == MAX_QUICK
    assert out["idle_more"] == 4


def test_the_summary_is_the_same_twice() -> None:
    items = [_item(f"t{i}", focus=100 + i) for i in range(6)]
    requests = [_request(i, rid=i) for i in range(3)]
    assert build_secretary(items, requests, now=NOW) == build_secretary(items, requests, now=NOW)


# -- trial metrics ---------------------------------------------------------


async def test_events_are_kept_as_metadata_and_counted_per_day(tmp_path) -> None:
    events = SecretaryEventRepository(str(tmp_path / "sessions.db"))
    await events.init_db()
    await events.record("open", "t1", mode="classic", at=NOW)
    await events.record("open", "t1", mode="classic", at=NOW + timedelta(minutes=5))
    await events.record("open", "t2", mode="secretary", at=NOW)
    await events.record("answer", "t2", mode="secretary", waited_seconds=3600, at=NOW)
    stats = await events.stats(days=7, now=NOW)
    (today,) = stats["days"]
    assert today["opened_threads"] == 2
    assert today["card_answers"] == 1
    assert today["answer_wait_seconds_median"] == 3600
    assert today["by_mode"] == {"classic": 1, "secretary": 1}


async def _client(tmp_path) -> TestClient:
    db = str(tmp_path / "sessions.db")
    work = WorkItemRepository(db)
    await work.init_db()
    events = SecretaryEventRepository(db)
    await events.init_db()
    api = console_api()
    console = ConsoleServer(
        api,
        work,
        ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)),
        port=0,
        secretary_events=events,
    )
    client = console_http(console)
    await client.start_server()
    return client


async def test_the_events_endpoint_validates_and_records(tmp_path) -> None:
    client = await _client(tmp_path)
    headers = {"Authorization": f"Bearer {TOKEN}", "X-Console-Request": "1"}
    try:
        anonymous = await client.post(
            "/console/api/secretary/events",
            json={"kind": "open", "item_id": "t1"},
            headers={"X-Console-Request": "1"},
        )
        assert anonymous.status == 401
        ok = await client.post(
            "/console/api/secretary/events",
            json={"kind": "open", "item_id": "t1", "mode": "secretary"},
            headers=headers,
        )
        assert ok.status == 204
        for bad in (
            {"kind": "delete", "item_id": "t1"},
            {"kind": "open", "item_id": ""},
            {"kind": "open", "item_id": "x" * 300},
            {"kind": "open", "item_id": "t1", "mode": "other"},
            {"kind": "answer", "item_id": "t1", "waited_seconds": -1},
        ):
            res = await client.post("/console/api/secretary/events", json=bad, headers=headers)
            assert res.status == 400, bad
        stats = await client.get("/console/api/secretary/stats", headers=headers)
        assert stats.status == 200
        data = await stats.json()
        assert data["days"][-1]["opened_threads"] == 1
    finally:
        await client.close()


# -- the Console: cards on the board, closed by an answer --------------------


@pytest.fixture
def decisions(env, tmp_path) -> DecisionRequestRepository:
    decisions = DecisionRequestRepository(str(tmp_path / "sessions.db"))
    env.console.api.decision_repo = decisions
    return decisions


async def _two_cards(decisions, thread):
    async def put(key):
        return await decisions.put(
            thread,
            parse_request(_good(key=key), kind="waiting"),
            origin="mark",
            source_thread_id=thread,
        )

    return await put("a"), await put("b")


async def test_a_card_is_on_the_board_and_an_answer_closes_it(env, decisions) -> None:
    item_id = await _start(env)
    key = int(item_id[1:])
    await apply_outcome(env.conversations, key, OUTCOME_WAITING)
    spec = parse_request(_good(), kind="waiting")
    stored = await decisions.put(key, spec, origin="mark", source_thread_id=key)
    second = parse_request(_good(key="b"), kind="waiting")
    await decisions.put(key, second, origin="mark", source_thread_id=key)

    board = await (await env.client.get("/console/api/board", headers=AUTH)).json()
    cards = board["secretary"]["decide"]
    assert [c["request_id"] for c in cards] == [stored.id, stored.id + 1]
    assert cards[0]["card"]["title"] == spec.title

    replied = await env.client.post(
        f"/console/api/items/{item_id}/reply",
        json={"text": "A で消す", "request_id": stored.id},
        headers=WRITE,
    )
    assert replied.status == 202
    await _settle(env.host)
    assert [r.key for r in await decisions.list_open()] == ["b"]

    # A reply typed in the thread is about something else: the other card stays (#1434).
    await env.client.post(
        f"/console/api/items/{item_id}/reply", json={"text": "別件ですが…"}, headers=WRITE
    )
    await _settle(env.host)
    assert [r.key for r in await decisions.list_open()] == ["b"]


async def test_card_actions_validate_the_id_before_looking_up_the_item(env) -> None:
    for rid in ("0", "-1", str(2**63), "abc"):
        path = f"/console/api/items/t999/decisions/{rid}"
        dismissed = await env.client.delete(path, headers=WRITE)
        deferred = await env.client.post(path + "/defer", headers=WRITE, json={"deferred": True})
        for response in (dismissed, deferred):
            assert response.status == 400
            assert (await response.json())["error"] == "Invalid request_id"


async def test_dismiss_one_card_without_sending_an_answer(env, decisions) -> None:
    item_id = await _start(env)
    thread = int(item_id[1:])
    first, second = await _two_cards(decisions, thread)
    history = await env.conversations.history(thread, 100)
    path = f"/console/api/items/{item_id}/decisions/{first.id}"
    assert (await env.client.delete(path)).status == 401
    assert (await env.client.delete(path, headers=AUTH)).status == 403
    response = await env.client.delete(path, headers=WRITE)
    assert response.status == 200
    assert (await response.json())["closed"] == 1
    assert [r.id for r in await decisions.list_open()] == [second.id]
    assert await env.conversations.history(thread, 100) == history
    assert (await (await env.client.delete(path, headers=WRITE)).json())["closed"] == 0
    assert (
        await env.client.delete(f"/console/api/items/t999/decisions/{second.id}", headers=WRITE)
    ).status == 404
    assert (
        await env.client.delete(f"/console/api/items/{item_id}/decisions/abc", headers=WRITE)
    ).status == 400


async def test_defer_and_restore_card_without_delivering_a_reply(env, decisions) -> None:
    item_id = await _start(env)
    thread = int(item_id[1:])
    a, b = await _two_cards(decisions, thread)
    history = await env.conversations.history(thread, 100)
    path = f"/console/api/items/{item_id}/decisions/{a.id}/defer"
    assert (await env.client.post(path, json={"deferred": True})).status == 401
    assert (await env.client.post(path, headers=AUTH, json={"deferred": True})).status == 403
    assert (await env.client.post(path, headers=WRITE, json={"deferred": "true"})).status == 400
    assert (
        await env.client.post(
            f"/console/api/items/t999/decisions/{b.id}/defer",
            headers=WRITE,
            json={"deferred": True},
        )
    ).status == 404
    assert (
        await env.client.post(
            f"/console/api/items/{item_id}/decisions/abc/defer",
            headers=WRITE,
            json={"deferred": True},
        )
    ).status == 400
    assert (await env.client.post(path, headers=WRITE, json={"deferred": True})).status == 200
    data = await (await env.client.get("/console/api/board", headers=AUTH)).json()
    assert [c["request_id"] for c in data["secretary"]["deferred"]] == [a.id]
    assert [c["request_id"] for c in data["secretary"]["decide"]] == [b.id]
    assert await env.conversations.history(thread, 100) == history
    assert (await env.client.post(path, headers=WRITE, json={"deferred": False})).status == 200
    data = await (await env.client.get("/console/api/board", headers=AUTH)).json()
    assert data["secretary"]["deferred"] == []
    assert len(data["secretary"]["decide"]) == 2


async def test_later_reorders_the_cards_without_a_reply_and_is_guarded(env, decisions) -> None:
    item_id = await _start(env)
    thread = int(item_id[1:])
    a, b = await _two_cards(decisions, thread)
    history = await env.conversations.history(thread, 100)
    path = f"/console/api/items/{item_id}/decisions/{a.id}/later"
    assert (await env.client.post(path)).status == 401
    assert (await env.client.post(path, headers=AUTH)).status == 403
    other = f"/console/api/items/t999/decisions/{b.id}/later"
    assert (await env.client.post(other, headers=WRITE)).status == 404
    response = await env.client.post(path, headers=WRITE)
    assert response.status == 200 and await response.json() == {"changed": 1}
    data = await (await env.client.get("/console/api/board", headers=AUTH)).json()
    assert [c["request_id"] for c in data["secretary"]["decide"]] == [b.id, a.id]
    assert data["secretary"]["deferred"] == []
    assert await env.conversations.history(thread, 100) == history
    assert (
        await env.client.patch(f"/console/api/items/{item_id}", headers=WRITE, json={"later": True})
    ).status == 200
    data = await (await env.client.get("/console/api/board", headers=AUTH)).json()
    assert next(i for i in data["items"] if i["id"] == item_id)["later_at"]


async def test_the_console_serves_the_night_template_and_settings(tmp_path) -> None:
    """#1476: the 🌙 button's text, and quiet hours off unless the person set them."""
    client = await _client(tmp_path)
    headers = {"Authorization": f"Bearer {TOKEN}", "X-Console-Request": "1"}
    try:
        assert (await client.get("/console/api/night")).status == 401
        data = await (await client.get("/console/api/night", headers=headers)).json()
        assert "送信・公開・課金・本番変更" in data["template"]
        assert data["settings"]["quiet_enabled"] is False
        en = await (await client.get("/console/api/night?lang=en", headers=headers)).json()
        assert en["template"].startswith("Goal:")
    finally:
        await client.close()


async def test_done_closes_the_items_open_cards(env, decisions) -> None:
    """Finishing an item in the Console closes its cards, as 🏁/✅ do (#1478)."""
    item_id = await _start(env)
    key = int(item_id[1:])
    await decisions.put(
        key, parse_request(_good(), kind="waiting"), origin="mark", source_thread_id=key
    )
    other = await decisions.put(
        key + 1, parse_request(_good(), kind="waiting"), origin="mark", source_thread_id=key + 1
    )
    done = await env.client.post(f"/console/api/items/{item_id}/done", json={}, headers=WRITE)
    assert done.status == 200
    assert [r.id for r in await decisions.list_open()] == [other.id]


async def test_an_answer_tells_the_agent_its_card_closed(env, decisions) -> None:
    """A partial answer must not leave the agent believing the card still stands (#1871)."""
    item_id = await _start(env)
    key = int(item_id[1:])
    spec = parse_request(_good(key="dc"), kind="waiting")
    stored = await decisions.put(key, spec, origin="mark", source_thread_id=key)

    await env.client.post(
        f"/console/api/items/{item_id}/reply",
        json={"text": "やるけど、先に別件", "request_id": stored.id},
        headers=WRITE,
    )
    await _settle(env.host)
    told = env.runs[-1].prompt
    assert "[CARD CLOSED]" in told
    assert spec.title in told
    assert "`dc`" in told

    # A reply that answers no card carries no such note.
    await env.client.post(
        f"/console/api/items/{item_id}/reply", json={"text": "ところで"}, headers=WRITE
    )
    await _settle(env.host)
    assert "[CARD CLOSED]" not in env.runs[-1].prompt


async def test_a_card_of_another_thread_adds_no_note(env, decisions) -> None:
    item_id = await _start(env)
    spec = parse_request(_good(), kind="waiting")
    other = await decisions.put(999, spec, origin="mark", source_thread_id=999)

    await env.client.post(
        f"/console/api/items/{item_id}/reply",
        json={"text": "A", "request_id": other.id},
        headers=WRITE,
    )
    await _settle(env.host)
    assert "[CARD CLOSED]" not in env.runs[-1].prompt


async def test_answering_a_notice_card_closes_it_without_a_turn(env, decisions) -> None:
    """An ``action`` notice's card lives in a feed: "Done" must not start an agent there."""
    from claude_discord.notice_kinds import NOTICE_ORIGIN, Notice, action_spec

    item_id = await _start(env)
    key = int(item_id[1:])
    await _settle(env.host)
    runs = len(env.runs)
    history = await env.conversations.history(key, 100)
    spec = action_spec(Notice("action", "chat:1", "Reply to A", "Reply to A today"), "ja")
    stored = await decisions.put(key, spec, origin=NOTICE_ORIGIN, source_thread_id=key)

    response = await env.client.post(
        f"/console/api/items/{item_id}/reply",
        json={"text": "済", "request_id": stored.id},
        headers=WRITE,
    )
    await _settle(env.host)
    assert response.status == 200
    assert (await response.json())["status"] == "closed"
    assert await decisions.list_open() == []
    assert len(env.runs) == runs
    assert await env.conversations.history(key, 100) == history


async def test_a_tap_sends_the_whole_choice_and_says_not_to_ask_again(env, decisions) -> None:
    """A button sends what was chosen; the relay writes the complete answer (#1946)."""
    item_id = await _start(env)
    key = int(item_id[1:])
    body = _good(
        key="day",
        options=[
            {"label": "1/4 午前", "effect": "この日で返信を送る", "recommended": True},
            {"label": "別の日", "effect": "入れた日で返信を下書きして送る", "input": "date"},
        ],
    )
    stored = await decisions.put(
        key, parse_request(body, kind="waiting"), origin="mark", source_thread_id=key
    )
    replied = await env.client.post(
        f"/console/api/items/{item_id}/reply",
        json={
            "text": "別の日",
            "request_id": stored.id,
            "choice": {"options": [1], "value": "2027-01-06", "comment": "午後なら在宅"},
        },
        headers=WRITE,
    )
    assert replied.status == 202
    await _settle(env.host)
    told = env.runs[-1].prompt
    assert "への回答: 別の日" in told
    assert "→ 入れた日で返信を下書きして送る" in told
    assert "入力: 2027-01-06" in told and "ひとこと: 午後なら在宅" in told
    assert "without asking for confirmation again" in told
    assert await decisions.list_open() == []


@pytest.mark.parametrize(
    ("option", "comment", "enabled", "turns"),
    [(0, "", False, 0), (1, "", True, 0), (0, "why?", False, 1)],
)
async def test_a_tap_on_a_failing_task_is_carried_out_by_the_relay(
    env, decisions, tmp_path, option, comment, enabled, turns
) -> None:
    """Pausing needs no agent (#2861); only a note added to the tap reaches one."""
    from claude_discord.database.task_repo import TaskRepository
    from claude_discord.pause_offer import PAUSE_ORIGIN, pause_spec

    tasks = TaskRepository(str(tmp_path / "tasks.db"))
    await tasks.init_db()
    env.console.api.task_repo = tasks
    task_id = await tasks.create(name="News", prompt="p", interval_seconds=60, channel_id=1)
    item_id = await _start(env)
    key = int(item_id[1:])
    await _settle(env.host)
    runs = len(env.runs)
    spec = pause_spec(await tasks.get(task_id), [], "en")
    card = await decisions.put(key, spec, origin=PAUSE_ORIGIN, source_thread_id=key)
    answer = {
        "text": "x",
        "request_id": card.id,
        "choice": {"options": [option], "comment": comment},
    }
    url = f"/console/api/items/{item_id}/reply"

    response = await env.client.post(url, json=answer, headers=WRITE)
    await _settle(env.host)
    assert response.status < 300
    assert (await tasks.get(task_id))["enabled"] is enabled
    assert await decisions.list_open() == []
    assert len(env.runs) == runs + turns
    if turns:
        assert "already carried out" in env.runs[-1].prompt and "why?" in env.runs[-1].prompt

    # A second device still showing the card cannot undo what was done since.
    await tasks.set_enabled(task_id, enabled=True)
    await env.client.post(url, json={**answer, "choice": {"options": [0]}}, headers=WRITE)
    assert (await tasks.get(task_id))["enabled"]
