"""Ranking the secretary home by urgency × leverage, sign-in waits first (ADR-0041, #1852).

A request may say when it is due (``due_at``) and what an answer unblocks (``unblocks``).
The home puts first what the person finishes fastest for the most agent work after it:
sign-in waits, then overdue / due soon, then high leverage, then Focus's order as before.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from claude_discord.console.morning import build_morning_brief, render_markdown
from claude_discord.console.secretary import LEVERAGE_MINUTES, build_secretary
from claude_discord.database.decision_repo import DecisionRequestRepository
from claude_discord.database.models import init_db
from claude_discord.decision_request import (
    MAX_AI_MINUTES,
    DecisionRequestError,
    agent_guide,
    parse_request,
)
from tests.test_console_secretary import NOW, _item, _request
from tests.test_decision_requests import _good


def _iso(delta: timedelta) -> str:
    return (NOW + delta).isoformat()


def _ranked(card_extra: dict[int, dict], items=None) -> list[dict]:
    """Cards for threads 1..n, each request's card extended by *card_extra*."""
    threads = sorted(card_extra)
    items = items or [_item(f"t{n}") for n in threads]
    requests = []
    for n in threads:
        base = _request(n, rid=n)
        base["card"] = {**base["card"], **card_extra[n]}
        requests.append(base)
    return build_secretary(items, requests, now=NOW)["decide"]


# -- the order -----------------------------------------------------------------


def test_sign_in_waits_first_then_due_then_leverage_then_focus_order() -> None:
    cards = _ranked(
        {
            1: {},  # plain: Focus's order
            2: {"unblocks": {"kind": "other", "ai_minutes": 180}},  # high leverage
            3: {"due_at": _iso(timedelta(hours=5))},  # due soon
            4: {"unblocks": {"kind": "auth"}},  # sign-in wait
            5: {"due_at": _iso(-timedelta(hours=2))},  # overdue
            6: {"due_at": _iso(timedelta(days=5))},  # due, but not soon: no lift
        }
    )
    assert [c["id"] for c in cards] == ["t4", "t5", "t3", "t2", "t1", "t6"]


def test_a_sign_in_wait_beats_an_overdue_card_and_a_delegated_one_still_counts() -> None:
    items = [_item("t1"), _item("t2", parent_id="t1")]
    cards = _ranked(
        {1: {"due_at": _iso(-timedelta(days=1))}, 2: {"unblocks": {"kind": "auth"}}}, items
    )
    assert [c["id"] for c in cards] == ["t2", "t1"]


def test_within_a_tier_nearer_deadline_then_more_agent_time() -> None:
    cards = _ranked(
        {
            1: {"due_at": _iso(timedelta(hours=10))},
            2: {"due_at": _iso(timedelta(hours=3))},
            3: {"unblocks": {"kind": "other", "ai_minutes": 90}},
            4: {"unblocks": {"kind": "other", "ai_minutes": 300}},
            5: {"unblocks": {"kind": "auth", "ai_minutes": 30}},
            6: {"unblocks": {"kind": "auth", "ai_minutes": 240}},
        }
    )
    assert [c["id"] for c in cards] == ["t6", "t5", "t2", "t1", "t4", "t3"]


def test_leverage_below_the_threshold_does_not_lift_a_card() -> None:
    small = LEVERAGE_MINUTES - 1
    items = [_item("t1", focus=320), _item("t2", focus=120)]
    cards = _ranked({1: {}, 2: {"unblocks": {"kind": "other", "ai_minutes": small}}}, items)
    assert [c["id"] for c in cards] == ["t1", "t2"]
    assert "leverage" not in cards[1]["reasons"]


def test_the_items_own_deadline_counts_when_the_request_has_none() -> None:
    items = [_item("t1", focus=320), _item("t2", focus=120, due_at=_iso(timedelta(hours=2)))]
    cards = _ranked({1: {}, 2: {}}, items)
    assert [c["id"] for c in cards] == ["t2", "t1"]
    assert cards[0]["reasons"][0] == "due_soon"


def test_requests_without_the_new_fields_keep_focus_order() -> None:
    """The order before ADR-0041, unchanged for old requests."""
    items = [
        _item("t1", focus=120),
        _item("t2", focus=320, status="action"),
        _item("t4", focus=120, last_activity_at=(NOW - timedelta(hours=5)).isoformat()),
        _item("t5", focus=500, parent_id="t1"),
    ]
    requests = [_request(n, rid=n) for n in (1, 2, 4, 5)]
    cards = build_secretary(items, requests, now=NOW)["decide"]
    assert [c["id"] for c in cards] == ["t2", "t4", "t1", "t5"]
    assert all(c["rank"] == {"due_at": None, "ai_minutes": None} for c in cards)


# -- the reasons on the card ---------------------------------------------------------


def test_each_card_says_why_it_ranks_there() -> None:
    cards = _ranked(
        {
            1: {"unblocks": {"kind": "auth", "ai_minutes": 120}},
            2: {"due_at": _iso(-timedelta(hours=1))},
            3: {"due_at": _iso(timedelta(days=3)), "unblocks": {"ai_minutes": 90}},
        }
    )
    by_id = {c["id"]: c for c in cards}
    assert by_id["t1"]["reasons"][:2] == ["auth", "leverage"]
    assert by_id["t1"]["rank"] == {"due_at": None, "ai_minutes": 120}
    assert by_id["t2"]["reasons"][0] == "overdue"
    assert by_id["t3"]["reasons"][:2] == ["due", "leverage"]
    assert by_id["t3"]["rank"]["due_at"] == _iso(timedelta(days=3))
    # The status reason Focus gave stays after the ranking reasons, never twice.
    assert by_id["t2"]["reasons"].count("overdue") == 1
    assert by_id["t2"]["reasons"][-1] == "asked"


# -- the request format ---------------------------------------------------------------


def test_the_new_fields_are_optional_and_kept_on_the_card() -> None:
    assert "due_at" not in parse_request(_good(), kind="waiting").card()
    spec = parse_request(
        _good(due_at="2026-12-10T18:00:00+09:00", unblocks={"kind": "auth", "ai_minutes": 120}),
        kind="action",
    )
    card = spec.card()
    assert card["due_at"] == "2026-12-10T18:00:00+09:00"
    assert card["unblocks"] == {"kind": "auth", "ai_minutes": 120}
    assert parse_request(_good(unblocks={"kind": "auth"}), kind="waiting").card()["unblocks"] == {
        "kind": "auth"
    }


@pytest.mark.parametrize(
    ("over", "needle"),
    [
        ({"due_at": "tomorrow"}, "due_at must be an ISO 8601"),
        ({"due_at": "2026-12-10T18:00:00"}, "due_at must be an ISO 8601"),
        ({"unblocks": "auth"}, "unblocks must be"),
        ({"unblocks": {"kind": "login"}}, "unblocks.kind"),
        ({"unblocks": {"ai_minutes": -5}}, "unblocks.ai_minutes"),
        ({"unblocks": {"ai_minutes": 1.5}}, "unblocks.ai_minutes"),
        ({"unblocks": {"ai_minutes": True}}, "unblocks.ai_minutes"),
        ({"unblocks": {"ai_minutes": MAX_AI_MINUTES + 1}}, "unblocks.ai_minutes"),
        ({"unblocks": {"kind": "auth", "why": "x"}}, "unknown field 'why'"),
    ],
)
def test_bad_new_fields_are_refused_with_the_reason(over: dict, needle: str) -> None:
    with pytest.raises(DecisionRequestError) as caught:
        parse_request(_good(**over), kind="waiting")
    assert any(needle in p for p in caught.value.problems), caught.value.problems


def test_the_agent_guide_asks_for_auth_and_due_at() -> None:
    guide = agent_guide()
    assert "--auth" in guide and "--ai-minutes" in guide
    assert "--due-at" in guide


async def test_the_new_fields_survive_storage(tmp_path) -> None:
    path = str(tmp_path / "sessions.db")
    await init_db(path)
    repo = DecisionRequestRepository(path)
    spec = parse_request(
        _good(due_at="2026-12-10T18:00:00+09:00", unblocks={"kind": "auth", "ai_minutes": 45}),
        kind="action",
    )
    await repo.put(7, spec, origin="mark", source_thread_id=7)
    old = parse_request(_good(key="old"), kind="waiting")
    await repo.put(7, old, origin="mark", source_thread_id=7)
    cards = {r.key: r.as_dict()["card"] for r in await repo.list_open()}
    assert cards[""]["due_at"] == "2026-12-10T18:00:00+09:00"
    assert cards[""]["unblocks"] == {"kind": "auth", "ai_minutes": 45}
    assert "due_at" not in cards["old"] and "unblocks" not in cards["old"]


# -- the morning brief follows the same order -------------------------------------------


async def test_the_morning_brief_leads_with_the_sign_in_wait_and_says_why() -> None:
    items = [_item("t1", focus=500), _item("t2", focus=100)]
    requests = [_request(1, rid=1), _request(2, rid=2)]
    requests[1]["card"] = {**requests[1]["card"], "unblocks": {"kind": "auth", "ai_minutes": 120}}
    brief = await build_morning_brief(items, requests, now=NOW)
    assert [d["id"] for d in brief["decide"]] == ["t2", "t1"]
    assert brief["decide"][0]["reasons"][:2] == ["auth", "leverage"]
    text = render_markdown(brief, "ja")
    assert "🔑 認証待ち" in text
    assert "解除後 AI 約2時間" in text
