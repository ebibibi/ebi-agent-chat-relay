"""Timestamps shared by the Console and its repositories."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache


def parse_timestamp(value: object) -> datetime | None:
    """Read optional stored timestamps. SQLite's offset-free values are UTC."""
    if not isinstance(value, str) or not value:
        return None
    return _parse(value)


# The Console compares the same few thousand stored times on every board refresh.
@lru_cache(maxsize=65_536)
def _parse(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def format_timestamp(moment: datetime) -> str:
    """Use a fixed UTC representation so stored timestamps sort as text."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_timestamp() -> str:
    return format_timestamp(datetime.now(UTC))


def precise_timestamp() -> str:
    """Now, to the microsecond, for values whose order matters within one second."""
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
