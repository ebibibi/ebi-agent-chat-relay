"""Later changes a card's place in its list and nothing else; Hold takes it out (#2407)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from claude_discord.console.secretary import MAX_QUICK, apply_deferrals, build_secretary
from claude_discord.console.work_repo import WorkItemError, WorkItemRepository
from claude_discord.database.decision_repo import DecisionRequestRepository
from claude_discord.database.models import init_db
from claude_discord.decision_request import parse_request
from tests.test_console_secretary import NOW, _item, _ts
from tests.test_decision_requests import _good


@pytest.fixture
async def repo(tmp_path):
    db = str(tmp_path / "sessions.db")
    await init_db(db)
    return DecisionRequestRepository(db)


async def _put(repo, key: str, **over):
    spec = parse_request(_good(key=key, **over), kind="waiting")
    return await repo.put(1, spec, origin="mark", source_thread_id=1)


async def _decide(repo) -> list[int]:
    # A new repository instance: the order is stored, not remembered.
    stored = await DecisionRequestRepository(repo._db_path).list_open()
    summary = build_secretary([_item("t1")], [r.as_dict() for r in stored], now=NOW)
    assert summary["deferred"] == []
    return [c["request_id"] for c in summary["decide"]]


async def test_later_moves_a_card_to_the_end_and_the_last_one_pressed_is_last(repo):
    a, b, c = [await _put(repo, key) for key in "abc"]
    assert await _decide(repo) == [a.id, b.id, c.id]
    assert await repo.postpone(1, a.id) == 1
    assert await _decide(repo) == [b.id, c.id, a.id]
    assert await repo.postpone(1, b.id) == 1
    assert await _decide(repo) == [c.id, a.id, b.id]
    # Again on a card already put off: it goes behind the others once more.
    assert await repo.postpone(1, a.id) == 1
    assert await _decide(repo) == [c.id, b.id, a.id]


async def test_later_beats_the_ranking_but_the_card_still_waits(repo):
    urgent = await _put(repo, "a", due_at=_ts(-timedelta(hours=1)))
    plain = await _put(repo, "b")
    assert await _decide(repo) == [urgent.id, plain.id]
    await repo.postpone(1, urgent.id)
    assert await _decide(repo) == [plain.id, urgent.id]
    await repo.postpone(1, plain.id)
    cards = [r.as_dict() for r in await repo.list_open()]
    [item] = apply_deferrals([_item("t1")], cards)
    assert item["decision_deferred"] is False
    assert build_secretary([item], cards, now=NOW)["calm"] is False


async def test_later_needs_an_open_card_of_that_thread(repo):
    a = await _put(repo, "a")
    assert await repo.postpone(2, a.id) == 0
    await repo.close(1, reason="answered", request_id=a.id)
    assert await repo.postpone(1, a.id) == 0


async def test_restoring_from_hold_and_a_replaced_request_start_in_the_normal_place(repo):
    a, b = await _put(repo, "a"), await _put(repo, "b")
    await repo.postpone(1, a.id)
    await repo.defer(1, a.id, deferred=True)
    await repo.defer(1, a.id, deferred=False)
    assert await _decide(repo) == [a.id, b.id]
    await repo.postpone(1, a.id)
    fresh = await _put(repo, "a")
    assert fresh.later_at is None


def test_a_stopped_thread_put_off_goes_last_until_something_new_happens_in_it() -> None:
    def idle(item_id: str, minutes: int, **over):
        activity = _ts(-timedelta(minutes=minutes))
        return _item(item_id, status="idle", focus=None, last_activity_at=activity, **over)

    put_off = idle("t1", 10, later_at=_ts(-timedelta(minutes=5)))
    moved_on = idle("t2", 20, later_at=_ts(-timedelta(minutes=30)))
    items = [put_off, moved_on, idle("t3", 60)]
    assert [e["id"] for e in build_secretary(items, now=NOW)["idle"]] == ["t2", "t3", "t1"]
    waiting = [
        _item("t4", later_at=_ts(-timedelta(minutes=5))),
        _item("t5", focus=1),
    ]
    assert [e["id"] for e in build_secretary(waiting, now=NOW)["unexplained"]] == ["t5", "t4"]


def test_a_put_off_thread_is_not_pushed_past_the_number_of_cards_sent() -> None:
    items = [
        _item(f"t{n}", status="idle", focus=None, last_activity_at=_ts(-timedelta(hours=n)))
        for n in range(1, MAX_QUICK + 5)
    ]
    items[0]["later_at"] = _ts(-timedelta(minutes=1))
    idle = build_secretary(items, now=NOW)["idle"]
    assert idle[-1]["id"] == "t1" and len(idle) == MAX_QUICK


async def test_the_item_change_records_when_later_was_pressed(tmp_path):
    repo = WorkItemRepository(str(tmp_path / "work.db"))
    await repo.init_db()
    item = await repo.update("t1", {"later": True})
    assert item.later_at is not None and item.snoozed_until is None
    await repo.init_db()
    stored = await repo.get("t1")
    assert stored is not None and stored.later_at == item.later_at
    assert stored.as_dict()["later_at"] == item.later_at
    assert (await repo.update("t1", {"later": False})).later_at is None
    with pytest.raises(WorkItemError):
        await repo.update("t1", {"later": "yes"})
