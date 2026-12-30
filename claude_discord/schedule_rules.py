"""When a scheduled AI task runs, in the words a person uses (#2751).

The ``scheduled_tasks`` table stores an interval, an optional wall-clock time and
optional weekdays. People think in "every weekday at 9:00". This module is the one
place that converts between the two, so the Console, ``/api/tasks`` and the
scheduler cannot disagree about the next run.

All wall-clock times are in the time zone of the machine the relay runs on.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

DAY_SECONDS = 86_400
HOUR_SECONDS = 3_600
#: Monday first, like ``datetime.weekday()``.
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WORKDAYS = WEEKDAYS[:5]

RULE_DAILY = "daily"
RULE_WEEKDAYS = "weekdays"
RULE_WEEKLY = "weekly"
RULE_HOURS = "hours"
RULE_ONCE = "once"
#: An interval registered through the API that none of the choices above describes.
RULE_INTERVAL = "interval"

MAX_HOURS = 24 * 7
MAX_INTERVAL_SECONDS = 3_660 * DAY_SECONDS
#: A day before the year 10000: later times cannot be written as a date in every zone.
MAX_MOMENT = 253_402_214_400.0
_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")


class RuleError(ValueError):
    """A schedule that cannot be read; the message is safe to show to the person."""


@dataclass(frozen=True)
class Timing:
    """The columns a rule turns into. ``next_run_at`` is an epoch time."""

    interval_seconds: int
    next_run_at: float
    anchor_hour: int | None = None
    anchor_minute: int | None = None
    weekdays: str | None = None
    one_shot: bool = False


def parse_time(raw: object) -> tuple[int, int]:
    """``"HH:MM"`` as (hour, minute)."""
    match = _TIME.fullmatch(raw.strip()) if isinstance(raw, str) else None
    if match is None:
        raise RuleError(f"the time must be HH:MM between 00:00 and 23:59, got {raw!r}")
    return int(match[1]), int(match[2])


def parse_weekdays(raw: object) -> str | None:
    """A list of day names as the stored text (``"mon,wed"``); ``None`` for every day."""
    if raw is None:
        return None
    if not isinstance(raw, list) or not raw or any(day not in WEEKDAYS for day in raw):
        raise RuleError(f"weekdays must be a list of {', '.join(WEEKDAYS)}")
    days = [day for day in WEEKDAYS if day in raw]
    return None if len(days) == len(WEEKDAYS) else ",".join(days)


def parse_moment(raw: object) -> float:
    """An ISO 8601 date and time as an epoch time; without an offset it is local time."""
    try:
        moment = datetime.fromisoformat(raw).timestamp()  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError, OSError):
        raise RuleError(f"the date and time must be ISO 8601, got {raw!r}") from None
    return parse_epoch(moment)


def parse_epoch(raw: object) -> float:
    """An epoch time that can be stored: a number, finite and writable as a date."""
    try:
        moment = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        raise RuleError(f"the time must be a number of seconds, got {raw!r}") from None
    if not 0 <= moment <= MAX_MOMENT:  # also false for NaN
        raise RuleError(f"the time is out of range, got {raw!r}")
    return moment


def parse_interval(raw: object) -> int:
    """Seconds between two runs, as a storable whole number."""
    try:
        seconds = int(raw)  # type: ignore[call-overload]
    except (TypeError, ValueError, OverflowError):
        raise RuleError("interval_seconds must be an integer") from None
    if not 0 < seconds <= MAX_INTERVAL_SECONDS:
        raise RuleError(f"interval_seconds must be from 1 to {MAX_INTERVAL_SECONDS}")
    return seconds


def next_occurrence(
    hour: int,
    minute: int,
    *,
    interval_seconds: int = DAY_SECONDS,
    weekdays: str | None = None,
    now: float | None = None,
) -> float:
    """The next time the clock shows *hour*:*minute*, strictly after *now*.

    Whole days are added to the calendar date, not to the elapsed seconds, so 9:00
    stays 9:00 when daylight saving time starts or ends.
    """
    if interval_seconds <= 0:
        raise RuleError("interval_seconds must be greater than 0")
    after = time.time() if now is None else now
    first = datetime.fromtimestamp(after).replace(hour=hour, minute=minute, second=0, microsecond=0)
    if weekdays:
        wanted = set(weekdays.split(","))
        for offset in range(len(WEEKDAYS) + 1):
            day = first + timedelta(days=offset)
            if WEEKDAYS[day.weekday()] in wanted and day.timestamp() > after:
                return day.timestamp()
        raise RuleError(f"no known weekday in {weekdays!r}")
    if interval_seconds % DAY_SECONDS == 0:
        step = timedelta(days=interval_seconds // DAY_SECONDS)
        while first.timestamp() <= after:
            first += step
        return first.timestamp()
    start = first.timestamp()
    if start > after:
        return start
    return start + (int((after - start) // interval_seconds) + 1) * interval_seconds


def parse_rule(raw: object, *, now: float | None = None) -> Timing:
    """A rule from the Console form as the columns to store."""
    if not isinstance(raw, dict):
        raise RuleError("choose when it runs")
    after = time.time() if now is None else now
    kind = raw.get("type")
    if kind in (RULE_DAILY, RULE_WEEKDAYS, RULE_WEEKLY):
        hour, minute = parse_time(raw.get("time"))
        if kind == RULE_WEEKLY:
            if raw.get("weekdays") in (None, []):
                raise RuleError("choose at least one weekday")
            days = parse_weekdays(raw["weekdays"])
        else:
            days = ",".join(WORKDAYS) if kind == RULE_WEEKDAYS else None
        due = next_occurrence(hour, minute, weekdays=days, now=after)
        return Timing(DAY_SECONDS, due, hour, minute, days)
    if kind == RULE_HOURS:
        hours = raw.get("hours")
        if type(hours) is not int or not 1 <= hours <= MAX_HOURS:
            raise RuleError(f"hours must be a whole number from 1 to {MAX_HOURS}")
        return Timing(hours * HOUR_SECONDS, after + hours * HOUR_SECONDS)
    if kind == RULE_ONCE:
        due = parse_moment(raw.get("at"))
        if due <= after:
            raise RuleError("the date and time must be in the future")
        return Timing(DAY_SECONDS, due, one_shot=True)
    raise RuleError("choose when it runs: daily, weekdays, weekly, hours or once")


def describe(task: dict[str, Any]) -> dict[str, Any]:
    """The rule a stored task follows, in the shape :func:`parse_rule` reads."""
    if task.get("one_shot"):
        return {"type": RULE_ONCE, "at": iso(task.get("next_run_at"))}
    interval = int(task["interval_seconds"])
    hour = task.get("anchor_hour")
    if hour is not None:
        at = f"{hour:02d}:{task.get('anchor_minute') or 0:02d}"
        days = split_weekdays(task.get("weekdays"))
        if days:
            if days == list(WORKDAYS):
                return {"type": RULE_WEEKDAYS, "time": at}
            return {"type": RULE_WEEKLY, "time": at, "weekdays": days}
        if interval == DAY_SECONDS:
            return {"type": RULE_DAILY, "time": at}
        return {"type": RULE_INTERVAL, "seconds": interval, "time": at}
    if interval % HOUR_SECONDS == 0 and interval <= MAX_HOURS * HOUR_SECONDS:
        return {"type": RULE_HOURS, "hours": interval // HOUR_SECONDS}
    return {"type": RULE_INTERVAL, "seconds": interval}


def split_weekdays(stored: str | None) -> list[str]:
    return stored.split(",") if stored else []


def iso(timestamp: float | None) -> str | None:
    """An epoch time as ISO 8601 with the relay's own offset, or ``None``.

    ``None`` also for a stored value that is no date: one bad row must not hide the others.
    """
    if timestamp is None:
        return None
    try:
        return datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec="seconds")
    except (ValueError, OverflowError, OSError):
        return None


def local_zone(now: float | None = None) -> dict[str, Any]:
    """The relay's time zone, so a browser elsewhere can say whose 9:00 it is."""
    here = datetime.fromtimestamp(time.time() if now is None else now).astimezone()
    offset = here.utcoffset() or timedelta()
    return {"name": here.tzname() or "", "offset_minutes": int(offset.total_seconds() // 60)}
