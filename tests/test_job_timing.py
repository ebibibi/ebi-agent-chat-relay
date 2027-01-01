"""When private jobs run: calendar days, daylight saving time, month ends and limits (#2847)."""

from __future__ import annotations

import time
from datetime import date, datetime

import pytest

from claude_discord.jobs.timing import LAST_DAY, Schedule, describe, expired, next_run, rule

pytestmark = pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs a settable time zone")


@pytest.fixture(autouse=True)
def new_york(monkeypatch):
    """Clocks go forward on 2027-03-14 at 02:00 and back on 2027-11-07 at 02:00."""
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def at(text: str, fold: int = 0) -> float:
    return datetime.fromisoformat(text).replace(fold=fold).timestamp()


def times(schedule: Schedule, start: float, count: int) -> list[str]:
    found = []
    for _ in range(count):
        moment = next_run(schedule, start)
        if moment is None:
            break
        found.append(datetime.fromtimestamp(moment).isoformat(timespec="minutes"))
        start = moment
    return found


def test_a_clock_time_stays_on_the_clock_across_both_changes():
    schedule = Schedule("s", time=(21, 30))
    assert times(schedule, at("2027-03-13T21:30"), 2) == ["2027-03-14T21:30", "2027-03-15T21:30"]
    assert times(schedule, at("2027-11-06T21:30"), 2) == ["2027-11-07T21:30", "2027-11-08T21:30"]


def test_a_time_that_the_clock_skips_runs_once_after_the_jump():
    schedule = Schedule("s", time=(2, 30))
    assert times(schedule, at("2027-03-13T12:00"), 2) == ["2027-03-14T03:30", "2027-03-15T02:30"]


def test_a_time_that_the_clock_shows_twice_runs_once():
    schedule = Schedule("s", time=(1, 30))
    first = next_run(schedule, at("2027-11-06T12:00"))
    assert first == at("2027-11-07T01:30", fold=0)
    # Also when asked in the middle of the repeated hour.
    for moment in (first, at("2027-11-07T01:10", fold=1)):
        assert next_run(schedule, moment) == at("2027-11-08T01:30")


def test_minutes_count_from_midnight_whenever_one_asks():
    schedule = Schedule("s", every_minutes=25)
    assert times(schedule, at("2027-01-05T23:20"), 3) == [
        "2027-01-05T23:45",
        "2027-01-06T00:00",
        "2027-01-06T00:25",
    ]
    hourly = Schedule("s", every_minutes=60)
    start = at("2027-03-14T00:00")
    assert next_run(hourly, start + 3600 + 5) == start + 7200


def test_month_ends():
    noon = at("2027-01-31T12:00")
    assert times(Schedule("s", time=(9, 0), month_days=(31,)), noon, 2) == [
        "2027-03-31T09:00",
        "2027-05-31T09:00",
    ]
    assert times(Schedule("s", time=(9, 0), month_days=(LAST_DAY,)), noon, 3) == [
        "2027-02-28T09:00",
        "2027-03-31T09:00",
        "2027-04-30T09:00",
    ]
    assert times(Schedule("s", time=(9, 0), month_days=(LAST_DAY,)), at("2028-02-01T00:00"), 1) == [
        "2028-02-29T09:00"
    ]


def test_weekdays_and_month_days_add_up():
    schedule = Schedule("s", time=(9, 0), weekdays=(0,), month_days=(1,))
    assert times(schedule, at("2027-01-28T00:00"), 3) == [
        "2027-02-01T09:00",  # both a Monday and the first
        "2027-02-08T09:00",
        "2027-02-15T09:00",
    ]


def test_days_since_a_success_are_calendar_days():
    schedule = Schedule("s", time=(21, 30), every_days=3)
    success = at("2027-01-05T21:38")
    assert next_run(schedule, success, success) == at("2027-01-08T21:30")
    assert next_run(schedule, at("2027-01-20T12:00"), success) == at("2027-01-20T21:30")
    # The clock was set back: a success in the future must not stop the job.
    assert next_run(schedule, at("2027-01-01T12:00"), success) == at("2027-01-01T21:30")


def test_first_and_last_day_are_included():
    schedule = Schedule("s", time=(9, 0), first=date(2027, 2, 1), last=date(2027, 2, 2))
    assert times(schedule, at("2027-01-05T00:00"), 5) == ["2027-02-01T09:00", "2027-02-02T09:00"]


def test_a_missed_run_expires_with_its_last_day_but_a_delay_over_midnight_does_not():
    schedule = Schedule("s", time=(23, 55), last=date(2027, 2, 2), jitter_minutes=10)
    assert not expired(schedule, at("2027-02-03T00:03"), at("2027-02-03T00:03"))
    assert expired(schedule, at("2027-02-02T23:58"), at("2027-02-03T08:00"))
    assert not expired(Schedule("s", time=(9, 0)), 0, at("2027-02-03T08:00"))


def test_no_time_means_never_by_the_clock():
    assert next_run(Schedule("s", on_startup=True), 0) is None


@pytest.mark.parametrize(
    ("schedules", "expected"),
    [
        ((Schedule("s", time=(9, 5)),), {"type": "daily", "time": "09:05"}),
        (
            (Schedule("s", time=(9, 0), weekdays=(0, 1, 2, 3, 4)),),
            {"type": "weekdays", "time": "09:00"},
        ),
        (
            (Schedule("s", time=(9, 0), weekdays=(0, 3)),),
            {"type": "weekly", "time": "09:00", "weekdays": ["mon", "thu"]},
        ),
        ((Schedule("s", every_minutes=120),), {"type": "hours", "hours": 2}),
        ((Schedule("s", every_minutes=10),), {"type": "interval", "seconds": 600}),
        ((), {"type": "external", "text": []}),
    ],
)
def test_simple_rules_have_the_shape_the_console_knows(schedules, expected):
    assert rule(schedules) == expected


def test_everything_else_is_described():
    schedule = Schedule(
        "s",
        time=(21, 30),
        weekdays=(0,),
        month_days=(LAST_DAY, 1, 12, 22),
        every_days=3,
        first=date(2027, 1, 1),
        last=date(2027, 12, 31),
        jitter_minutes=10,
        on_startup=True,
    )
    assert describe(schedule) == (
        "21:30 on mon, 1st, 12th, 22nd, last day, at least 3 days after a success, "
        "from 2027-01-01, until 2027-12-31, up to 10 min later, and when the engine starts"
    )
    assert rule((schedule,)) == {"type": "external", "text": [describe(schedule)]}
