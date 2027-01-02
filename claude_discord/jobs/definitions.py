"""Read an operator's private job files: ``*.toml`` in one directory (ADR-0061).

A file is used as a whole or not at all. When a new version cannot be used, the last valid one stays
in force and the reason is reported; other files are unaffected. A file that somebody else could
have written is refused, because whoever writes it chooses what this account runs.
"""

from __future__ import annotations

import os
import re
import stat
import time
import tomllib
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..file_trust import private_group
from ..schedule_rules import WEEKDAYS, RuleError, parse_time
from .timing import LAST_DAY, Schedule

JOB_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
MAX_FILE_BYTES = 1024 * 1024
MAX_NAME = 120
MAX_TIMEOUT_SECONDS = 7 * 86_400
DEFAULT_TIMEOUT_SECONDS = 3_600
MAX_RETRIES = 5
MAX_MINUTES = 24 * 60
MAX_EVERY_DAYS = 366
MAX_DELAY_MINUTES = 7 * 24 * 60
NOTIFY_FAILURE, NOTIFY_ALL = "failure", "all"
#: A file changed this recently may still be being written; it is read on a later look.
SETTLE_SECONDS = 2.0
_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ORDINAL = re.compile(r"([1-9]|[12]\d|3[01])(st|nd|rd|th)")

_JOB_KEYS = frozenset(
    {
        "name",
        "command",
        "working_dir",
        "timeout_seconds",
        "retries",
        "notify_on",
        "concurrency_group",
        "group",
        "enabled",
        "pass_env",
        "uses_ai",
        "schedules",
    }
)
_SCHEDULE_KEYS = frozenset(
    {
        "id",
        "time",
        "every_minutes",
        "days",
        "every_days",
        "from",
        "until",
        "jitter_minutes",
        "max_delay_minutes",
        "on_startup",
    }
)


class DefinitionError(ValueError):
    """A file that cannot be used. The message never repeats a command."""


@dataclass(frozen=True)
class JobSpec:
    id: str
    name: str
    command: tuple[str, ...] = field(repr=False)
    working_dir: str
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    retries: int = 0
    notify_on: str = NOTIFY_FAILURE
    concurrency_group: str | None = None
    group: str | None = None
    #: Only the state a job begins with; afterwards pausing and resuming decide.
    enabled: bool = True
    #: Names of variables the job gets although the relay keeps them from its children.
    pass_env: tuple[str, ...] = ()
    #: It starts AI work, so a person may choose which AI that is.
    uses_ai: bool = False
    schedules: tuple[Schedule, ...] = ()
    file: str = ""


@dataclass(frozen=True)
class Problem:
    file: str
    message: str
    #: Whether an earlier version of the file is still running its jobs.
    kept: bool = False


@dataclass(frozen=True)
class Loaded:
    jobs: dict[str, JobSpec]
    problems: tuple[Problem, ...]
    #: The text in force per file: what "the last valid version" means at the next look.
    texts: dict[str, str]


# -- one file ----------------------------------------------------------------------------------
def _known(raw: Mapping[str, Any], allowed: frozenset[str], where: str) -> None:
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise DefinitionError(f"{where}: unknown setting {', '.join(unknown)}")


def _whole(raw: Mapping[str, Any], key: str, low: int, high: int, default: Any, where: str) -> Any:
    value = raw.get(key, default)
    if value is default:
        return default
    if type(value) is not int or not low <= value <= high:
        raise DefinitionError(f"{where}: {key} must be a whole number from {low} to {high}")
    return value


def _text(raw: Mapping[str, Any], key: str, default: str | None, where: str) -> Any:
    value = raw.get(key, default)
    if value is default:
        return default
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= MAX_NAME:
        raise DefinitionError(f"{where}: {key} must be text of 1 to {MAX_NAME} characters")
    return value.strip()


def _day(raw: Mapping[str, Any], key: str, where: str) -> date | None:
    value = raw.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    if not isinstance(value, date) or isinstance(value, datetime):
        raise DefinitionError(f"{where}: {key} must be a date such as 2030-01-31")
    return value


def _ordinal(text: str) -> int | None:
    match = _ORDINAL.fullmatch(text)
    if match is None:
        return None
    day = int(match[1])
    right = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return day if match[2] == right else None


def _days(raw: Mapping[str, Any], where: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    value = raw.get("days")
    if value is None:
        return (), ()
    if not isinstance(value, list) or not value:
        raise DefinitionError(f"{where}: days must be a list; leave it out for every day")
    week: set[int] = set()
    month: set[int] = set()
    for item in value:
        if item in WEEKDAYS:
            week.add(WEEKDAYS.index(item))
        elif item == "last":
            month.add(LAST_DAY)
        elif isinstance(item, str) and (day := _ordinal(item)) is not None:
            month.add(day)
        else:
            raise DefinitionError(
                f"{where}: days takes {', '.join(WEEKDAYS)}, 1st to 31st or last, got {item!r}"
            )
    if len(week) == len(WEEKDAYS):
        return (), ()
    return tuple(sorted(week)), tuple(sorted(month))


def _schedule(raw: Any, position: int, where: str) -> Schedule:
    if not isinstance(raw, dict):
        raise DefinitionError(f"{where}: schedules must be written as [[jobs.<id>.schedules]]")
    ident = raw.get("id", f"schedule-{position}")
    if not isinstance(ident, str) or not JOB_ID.fullmatch(ident):
        raise DefinitionError(f"{where}: schedule {position} needs an id of a-z, 0-9, - and _")
    where = f"{where}, schedule {ident}"
    _known(raw, _SCHEDULE_KEYS, where)
    at = None
    if "time" in raw:
        try:
            at = parse_time(raw["time"])
        except RuleError as exc:
            raise DefinitionError(f"{where}: {exc}; write it in quotes") from None
    startup = raw.get("on_startup", False)
    if type(startup) is not bool:
        raise DefinitionError(f"{where}: on_startup must be true or false")
    week, month = _days(raw, where)
    schedule = Schedule(
        id=ident,
        time=at,
        every_minutes=_whole(raw, "every_minutes", 1, MAX_MINUTES, None, where),
        weekdays=week,
        month_days=month,
        every_days=_whole(raw, "every_days", 1, MAX_EVERY_DAYS, None, where),
        first=_day(raw, "from", where),
        last=_day(raw, "until", where),
        jitter_minutes=_whole(raw, "jitter_minutes", 0, MAX_MINUTES, 0, where),
        max_delay_minutes=_whole(raw, "max_delay_minutes", 1, MAX_DELAY_MINUTES, None, where),
        on_startup=startup,
    )
    if schedule.time is not None and schedule.every_minutes is not None:
        raise DefinitionError(f"{where}: choose time or every_minutes, not both")
    if not schedule.repeats and not startup:
        raise DefinitionError(f"{where}: needs time, every_minutes or on_startup = true")
    if schedule.first and schedule.last and schedule.last < schedule.first:
        raise DefinitionError(f"{where}: until is before from")
    return schedule


def _job(job_id: str, raw: Any, file: str) -> JobSpec:
    where = f"job {job_id[:64]}"
    if not JOB_ID.fullmatch(job_id):
        raise DefinitionError(f"{where}: an id has a-z, 0-9, - and _ and starts with a letter")
    if not isinstance(raw, dict):
        raise DefinitionError(f"{where}: must be a table")
    _known(raw, _JOB_KEYS, where)
    command = raw.get("command")
    if (
        not isinstance(command, list)
        or not command
        or any(not isinstance(part, str) or "\0" in part for part in command)
        or not command[0]
    ):
        raise DefinitionError(
            f'{where}: command must be a list such as ["python3", "task.py"]; '
            'for a shell write ["bash", "-c", "..."]'
        )
    folder = raw.get("working_dir", "~")
    expanded = os.path.expanduser(folder) if isinstance(folder, str) else ""
    if not os.path.isabs(expanded) or "\0" in expanded:
        raise DefinitionError(f"{where}: working_dir must be an absolute path")
    notify = raw.get("notify_on", NOTIFY_FAILURE)
    if notify not in (NOTIFY_FAILURE, NOTIFY_ALL):
        raise DefinitionError(f'{where}: notify_on must be "failure" or "all"')
    enabled = raw.get("enabled", True)
    if type(enabled) is not bool:
        raise DefinitionError(f"{where}: enabled must be true or false")
    uses_ai = raw.get("uses_ai", False)
    if type(uses_ai) is not bool:
        raise DefinitionError(f"{where}: uses_ai must be true or false")
    names = raw.get("pass_env", [])
    if not isinstance(names, list) or any(
        not isinstance(name, str) or not _VARIABLE.fullmatch(name) for name in names
    ):
        # Not repeated: somebody may have written NAME=value.
        raise DefinitionError(f"{where}: pass_env must be a list of variable names, without values")
    entries = raw.get("schedules", [])
    if not isinstance(entries, list):
        raise DefinitionError(f"{where}: schedules must be written as [[jobs.<id>.schedules]]")
    schedules = tuple(_schedule(entry, i, where) for i, entry in enumerate(entries, 1))
    if len({schedule.id for schedule in schedules}) != len(schedules):
        raise DefinitionError(f"{where}: two schedules have the same id")
    return JobSpec(
        id=job_id,
        name=_text(raw, "name", job_id, where),
        command=tuple(command),
        working_dir=expanded,
        timeout_seconds=_whole(
            raw, "timeout_seconds", 1, MAX_TIMEOUT_SECONDS, DEFAULT_TIMEOUT_SECONDS, where
        ),
        retries=_whole(raw, "retries", 0, MAX_RETRIES, 0, where),
        notify_on=notify,
        concurrency_group=_text(raw, "concurrency_group", None, where),
        group=_text(raw, "group", None, where),
        enabled=enabled,
        pass_env=tuple(names),
        uses_ai=uses_ai,
        schedules=schedules,
        file=file,
    )


def parse(text: str, file: str) -> dict[str, JobSpec]:
    """Every job of one file, or :class:`DefinitionError` when any of it is wrong."""
    try:
        raw = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as exc:
        raise DefinitionError(f"not valid TOML: {exc}") from None
    _known(raw, frozenset({"jobs"}), "the file")
    jobs = raw.get("jobs", {})
    if not isinstance(jobs, dict):
        raise DefinitionError("the file: write each job as [jobs.<id>]")
    return {job_id: _job(job_id, entry, file) for job_id, entry in jobs.items()}


# -- who can write it --------------------------------------------------------------------------
def _owned(info: os.stat_result) -> bool:
    return info.st_uid in (0, os.geteuid())


def _check_private(info: os.stat_result, path: Path) -> None:
    if not _owned(info):
        raise DefinitionError(f"{path} belongs to another user")
    by_group = info.st_mode & stat.S_IWGRP and not private_group(info.st_gid)
    if by_group or info.st_mode & stat.S_IWOTH:
        raise DefinitionError(f"other users can write to {path}; run: chmod go-w {path}")


def check_folder(folder: Path) -> None:
    """Refuse a folder that another user could put a file into, or swap for one of theirs.

    Windows keeps this in access lists, not mode bits, so it is not checked there.
    """
    if os.name != "posix":
        return
    folder = folder.resolve()
    _check_private(folder.stat(), folder)
    for parent in folder.parents:
        info = parent.stat()
        # In a sticky folder such as /tmp nobody can replace what others own.
        if not info.st_mode & stat.S_ISVTX:
            _check_private(info, parent)


def _read(path: Path, now: float, settle: float) -> str | None:
    """The file's text, or ``None`` while it is still being written."""
    if os.name == "posix" and path.is_symlink():
        check_folder(path.resolve(strict=True).parent)
    # Not to be held up by a named pipe that somebody called *.toml.
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(descriptor, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise DefinitionError("not a regular file")
        if os.name == "posix":
            _check_private(info, path)
        if 0 <= now - info.st_mtime < settle:
            return None
        data = handle.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise DefinitionError("larger than 1 MB")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise DefinitionError("not UTF-8 text") from None


# -- the whole folder --------------------------------------------------------------------------
@dataclass
class _Candidate:
    """A file's usable versions, best first."""

    versions: list[tuple[str, dict[str, JobSpec]]]
    problem: str | None = None

    @property
    def jobs(self) -> dict[str, JobSpec]:
        return self.versions[0][1] if self.versions else {}


def _candidate(name: str, text: str | None, before: str | None) -> _Candidate:
    versions, problem = [], None
    if text is not None:
        try:
            versions.append((text, parse(text, name)))
        except DefinitionError as exc:
            problem = str(exc)
    if before is not None and before != text:
        # Fails when an older release with other rules accepted it. The new problem is reported.
        with suppress(DefinitionError):
            versions.append((before, parse(before, name)))
    return _Candidate(versions, problem)


def _settle_duplicates(files: dict[str, _Candidate], owners: Mapping[str, str]) -> None:
    """One file per job ID: the one that already has it, otherwise the first by name.

    A file that loses falls back to its last valid version, then to nothing. Every round takes a
    version away from at least one file, so this ends.
    """
    while True:
        claims: dict[str, list[str]] = {}
        for name in sorted(files):
            for job_id in files[name].jobs:
                claims.setdefault(job_id, []).append(name)
        losers: dict[str, str] = {}
        for job_id, names in claims.items():
            owner = owners.get(job_id)
            winner = owner if owner in names else names[0]
            for name in names:
                if name != winner:
                    losers.setdefault(name, f"job {job_id}: already defined in {winner}")
        if not losers:
            return
        for name, message in losers.items():
            files[name].versions.pop(0)
            files[name].problem = files[name].problem or message


def load(
    folder: Path,
    previous: Mapping[str, str],
    *,
    now: float | None = None,
    settle: float = 0.0,
) -> Loaded:
    """Every private job in force. *previous* holds the last valid text of each file."""
    now = time.time() if now is None else now
    owners: dict[str, str] = {}
    for name, text in previous.items():
        try:
            owners.update(dict.fromkeys(parse(text, name), name))
        except DefinitionError:
            continue
    texts: dict[str, str | None] = {}
    problems: dict[str, str] = {}
    try:
        # The names first: a folder that cannot be read must not look like an empty one.
        names = sorted(
            entry.name
            for entry in os.scandir(folder)
            if entry.name.endswith(".toml") and not entry.name.startswith(".")
        )
        if names:
            check_folder(folder)
    except FileNotFoundError:
        if not previous:
            return Loaded({}, (), {})
        gone = Problem("", "The folder of the private jobs is missing. None of them run.")
        return Loaded({}, (gone,), dict(previous))
    except (OSError, DefinitionError) as exc:
        # Nothing in it can be trusted now, not even that a file is gone.
        reason = str(exc) if isinstance(exc, DefinitionError) else _os_reason(exc)
        problems[""] = f"The folder cannot be used: {reason}"
        names = sorted(previous)
        texts = dict.fromkeys(names)
    else:
        for name in names:
            try:
                texts[name] = _read(folder / name, now, settle)
            except DefinitionError as exc:
                problems[name], texts[name] = str(exc), None
            except OSError as exc:
                problems[name], texts[name] = f"cannot be read: {_os_reason(exc)}", None
    files = {name: _candidate(name, texts[name], previous.get(name)) for name in names}
    for name, problem in problems.items():
        if name:
            files[name].problem = problem
    _settle_duplicates(files, owners)
    jobs: dict[str, JobSpec] = {}
    for name in names:
        jobs.update(files[name].jobs)
    found = [
        Problem(name, item.problem, kept=bool(item.versions))
        for name, item in files.items()
        if item.problem
    ]
    if "" in problems:
        found.insert(0, Problem("", problems[""], kept=bool(jobs)))
    in_force = {name: item.versions[0][0] for name, item in files.items() if item.versions}
    return Loaded(jobs, tuple(found), in_force)


def _os_reason(exc: OSError) -> str:
    return exc.strerror or type(exc).__name__
