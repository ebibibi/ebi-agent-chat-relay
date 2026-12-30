"""When a schedule runs next, in the relay's own time zone (#2751)."""

from __future__ import annotations

import time
from datetime import datetime

import pytest

from claude_discord import schedule_rules as rules


@pytest.fixture
def new_york(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def at(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def local(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


def test_daily_is_today_when_the_time_is_ahead_and_tomorrow_when_it_passed():
    assert local(rules.next_occurrence(9, 0, now=at("2026-05-04T08:59"))) == "2026-05-04 09:00"
    assert local(rules.next_occurrence(9, 0, now=at("2026-05-04T09:00"))) == "2026-05-05 09:00"


@pytest.mark.parametrize("day", ["2026-03-07", "2026-10-31"])
def test_nine_stays_nine_when_the_clocks_change(new_york, day):
    due = rules.next_occurrence(9, 0, now=at(f"{day}T10:00"))
    assert datetime.fromtimestamp(due).strftime("%H:%M") == "09:00"
    assert due - at(f"{day}T09:00") != rules.DAY_SECONDS


def test_weekdays_skip_the_other_days():
    friday_evening = at("2026-05-08T18:00")
    due = rules.next_occurrence(9, 0, weekdays="mon,wed", now=friday_evening)
    assert local(due) == "2026-05-11 09:00"
    # The only day is today, but the time has passed: a week later.
    due = rules.next_occurrence(9, 0, weekdays="fri", now=friday_evening)
    assert local(due) == "2026-05-15 09:00"


def test_an_interval_shorter_than_a_day_keeps_the_grid_of_its_time():
    due = rules.next_occurrence(9, 0, interval_seconds=7200, now=at("2026-05-04T12:30"))
    assert local(due) == "2026-05-04 13:00"


def test_an_interval_of_zero_is_refused_instead_of_looping():
    with pytest.raises(rules.RuleError):
        rules.next_occurrence(9, 0, interval_seconds=0)


@pytest.mark.parametrize(
    "rule",
    [
        {"type": "daily", "time": "07:30"},
        {"type": "weekdays", "time": "09:00"},
        {"type": "weekly", "time": "18:05", "weekdays": ["tue", "sat"]},
        {"type": "hours", "hours": 6},
    ],
)
def test_a_rule_reads_back_as_it_was_written(rule):
    timing = rules.parse_rule(rule)
    assert timing.next_run_at > time.time()
    assert rules.describe(vars(timing)) == rule


def test_a_single_date_runs_once():
    timing = rules.parse_rule(
        {"type": "once", "at": "2026-05-05T09:00"}, now=at("2026-05-04T09:00")
    )
    assert timing.one_shot
    assert local(timing.next_run_at) == "2026-05-05 09:00"
    assert rules.describe(vars(timing))["type"] == "once"


def test_every_day_chosen_one_by_one_is_daily():
    timing = rules.parse_rule({"type": "weekly", "time": "09:00", "weekdays": list(rules.WEEKDAYS)})
    assert timing.weekdays is None
    assert rules.describe(vars(timing))["type"] == "daily"


def test_an_interval_only_the_api_can_make_is_still_described():
    assert rules.describe({"interval_seconds": 90}) == {"type": "interval", "seconds": 90}
    assert rules.describe({"interval_seconds": 172800, "anchor_hour": 9, "anchor_minute": 0}) == {
        "type": "interval",
        "seconds": 172800,
        "time": "09:00",
    }


@pytest.mark.parametrize(
    "rule",
    [
        None,
        {},
        {"type": "cron", "expression": "* * * * *"},
        {"type": "daily", "time": "24:00"},
        {"type": "daily"},
        {"type": "weekly", "time": "09:00"},
        {"type": "weekly", "time": "09:00", "weekdays": []},
        {"type": "weekly", "time": "09:00", "weekdays": ["someday"]},
        {"type": "weekly", "time": "09:00", "weekdays": [["mon"]]},
        {"type": "hours", "hours": 0},
        {"type": "hours", "hours": True},
        {"type": "hours", "hours": 1.5},
        {"type": "once", "at": "2020-01-01T09:00"},
        {"type": "once", "at": "soon"},
        {"type": "once"},
    ],
)
def test_a_rule_that_cannot_be_read_says_so(rule):
    with pytest.raises(rules.RuleError):
        rules.parse_rule(rule)
