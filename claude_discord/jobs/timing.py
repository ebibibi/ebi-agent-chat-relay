"""When a private job's schedule runs next. Pure functions: no clock, no state.

Clock times are in the machine's time zone, as in :mod:`claude_discord.schedule_rules`. Days are
counted on the calendar, so 21:30 stays 21:30 when daylight saving time starts or ends:

- a time the clock skips (02:30 on the day it jumps to 03:00) runs once, right after the jump;
- a time the clock shows twice runs the first time only.
"""

from __future__ import annotations

import calendar
import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta

from ..schedule_rules import DAY_SECONDS, HOUR_SECONDS, MAX_HOURS, WEEKDAYS, WORKDAYS

#: In ``month_days``: the last day of the month, whichever it is.
LAST_DAY = 0
MINUTE_SECONDS = 60
#: Far enough to find the rarest day there is, the 29th of February, after ``every_days``.
_HORIZON_DAYS = 366 * 9


@dataclass(frozen=True)
class Schedule:
    """One ``[[jobs.<id>.schedules]]`` entry. Without a time or minutes: only at engine start."""

    id: str
    time: tuple[int, int] | None = None
    every_minutes: int | None = None
    weekdays: tuple[int, ...] = ()
    month_days: tuple[int, ...] = ()
    every_days: int | None = None
    first: date | None = None
    last: date | None = None
    jitter_minutes: int = 0
    max_delay_minutes: int | None = None
    on_startup: bool = False

    @property
    def fingerprint(self) -> str:
        """Changes whenever the entry does, so a stored next run is not kept for another rule."""
        return json.dumps(asdict(self), default=str, sort_keys=True)

    @property
    def repeats(self) -> bool:
        return self.time is not None or self.every_minutes is not None


def _on_day(schedule: Schedule, day: date) -> bool:
    if not schedule.weekdays and not schedule.month_days:
        return True
    if day.weekday() in schedule.weekdays or day.day in schedule.month_days:
        return True
    last = calendar.monthrange(day.year, day.month)[1]
    return LAST_DAY in schedule.month_days and day.day == last


def allowed_on(schedule: Schedule, day: date, last_success: float | None) -> bool:
    """Whether *schedule* may run on *day*, given the start of the job's last success."""
    if schedule.first is not None and day < schedule.first:
        return False
    if schedule.last is not None and day > schedule.last:
        return False
    if schedule.every_days is not None and last_success is not None:
        elapsed = (day - datetime.fromtimestamp(last_success).date()).days
        # A success "in the future" means the clock was set back. It must not block the job.
        if 0 <= elapsed < schedule.every_days:
            return False
    return _on_day(schedule, day)


def _midnight(day: date) -> float:
    return datetime(day.year, day.month, day.day).timestamp()


def _first_on(schedule: Schedule, day: date, after: float) -> float | None:
    """The first run on *day* strictly after *after*, or ``None``."""
    if schedule.time is not None:
        # Built from the date, never from ``after``: that could carry the repeated hour's fold.
        moment = datetime(day.year, day.month, day.day, *schedule.time).timestamp()
        return moment if moment > after else None
    if schedule.every_minutes is None:
        return None
    start, end = _midnight(day), _midnight(day + timedelta(days=1))
    step = schedule.every_minutes * MINUTE_SECONDS
    moment = start if after < start else start + (int((after - start) // step) + 1) * step
    return moment if moment < end else None


def next_run(schedule: Schedule, after: float, last_success: float | None = None) -> float | None:
    """The next planned time strictly after *after*, before any random delay.

    ``every_minutes`` counts from midnight, so the times are the same after every restart.
    """
    if not schedule.repeats:
        return None
    today = datetime.fromtimestamp(after).date()
    day = max(today, schedule.first) if schedule.first is not None else today
    for _ in range(_HORIZON_DAYS):
        if schedule.last is not None and day > schedule.last:
            return None
        if allowed_on(schedule, day, last_success):
            found = _first_on(schedule, day, after)
            if found is not None:
                return found
        day += timedelta(days=1)
    return None


def deadline(schedule: Schedule, due: float) -> float | None:
    """The latest useful start of a run that was due at *due*; ``None`` for no limit."""
    if schedule.max_delay_minutes is None:
        return None
    return due + schedule.max_delay_minutes * MINUTE_SECONDS


def expired(schedule: Schedule, due: float, now: float) -> bool:
    """Whether a missed run comes too late: its last day ended before it could start."""
    if schedule.last is None:
        return False
    # A random delay may itself have crossed midnight. That run is not late.
    return datetime.fromtimestamp(now).date() > max(
        schedule.last, datetime.fromtimestamp(due).date()
    )


def _days_text(schedule: Schedule) -> str:
    def ordinal(day: int) -> str:
        if day == LAST_DAY:
            return "last day"
        suffix = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
        return f"{day}{suffix}"

    days = [WEEKDAYS[day] for day in schedule.weekdays]
    months = [ordinal(day) for day in sorted(schedule.month_days, key=lambda day: day or 32)]
    return ", ".join([*days, *months])


def describe(schedule: Schedule) -> str:
    """One line for a person: ``21:30 on mon, 1st, every 3 days``."""
    if schedule.time is not None:
        text = "{:02d}:{:02d}".format(*schedule.time)
    elif schedule.every_minutes is not None:
        text = f"every {schedule.every_minutes} min"
    else:
        text = "when the engine starts"
    if schedule.weekdays or schedule.month_days:
        text += f" on {_days_text(schedule)}"
    if schedule.every_days is not None:
        text += f", at least {schedule.every_days} days after a success"
    if schedule.first is not None:
        text += f", from {schedule.first}"
    if schedule.last is not None:
        text += f", until {schedule.last}"
    if schedule.jitter_minutes:
        text += f", up to {schedule.jitter_minutes} min later"
    if schedule.max_delay_minutes is not None:
        text += f", skipped when more than {schedule.max_delay_minutes} min late"
    if schedule.on_startup and schedule.repeats:
        text += ", and when the engine starts"
    return text


def rule(schedules: tuple[Schedule, ...]) -> dict[str, object]:
    """The shape the Console already shows: a simple schedule by its type, the rest as text."""
    only = schedules[0] if len(schedules) == 1 else None
    if only is not None and only == Schedule(
        only.id, only.time, only.every_minutes, only.weekdays, jitter_minutes=only.jitter_minutes
    ):
        if only.time is not None:
            at = "{:02d}:{:02d}".format(*only.time)
            days = [WEEKDAYS[day] for day in only.weekdays]
            if not days:
                return {"type": "daily", "time": at}
            if days == list(WORKDAYS):
                return {"type": "weekdays", "time": at}
            return {"type": "weekly", "time": at, "weekdays": days}
        if only.every_minutes is not None and not only.weekdays:
            seconds = only.every_minutes * MINUTE_SECONDS
            if seconds % HOUR_SECONDS == 0 and seconds <= min(
                MAX_HOURS * HOUR_SECONDS, DAY_SECONDS
            ):
                return {"type": "hours", "hours": seconds // HOUR_SECONDS}
            return {"type": "interval", "seconds": seconds}
    return {"type": "external", "text": [describe(schedule) for schedule in schedules]}
