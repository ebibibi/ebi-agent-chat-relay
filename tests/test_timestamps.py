"""Storage uses UTC seconds. Reading also accepts SQLite timestamps and explicit offsets."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from claude_discord.timestamps import format_timestamp, parse_timestamp


@pytest.mark.parametrize("value", [None, "", "not a date", "2026-02-30", 123])
def test_missing_or_invalid_timestamp(value: object) -> None:
    assert parse_timestamp(value) is None


def test_naive_and_zulu_are_utc() -> None:
    expected = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert parse_timestamp("2026-01-02 03:04:05") == expected
    assert parse_timestamp("2026-01-02T03:04:05Z") == expected


def test_read_preserves_offset_and_precision_write_normalizes_to_utc_seconds() -> None:
    parsed = parse_timestamp("2026-01-02T03:04:05.678+09:00")
    assert parsed is not None
    assert parsed.utcoffset() == timedelta(hours=9)
    assert parsed.microsecond == 678000
    assert format_timestamp(parsed) == "2026-01-01T18:04:05Z"
