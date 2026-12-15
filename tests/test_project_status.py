"""The project state vocabulary (status.md ``status:``)."""

from __future__ import annotations

import pytest

from claude_discord.console import project_status as ps


@pytest.mark.parametrize("value", ps.STATES)
def test_every_word_of_the_vocabulary_reads_as_itself(value):
    assert ps.read(value) == {"state": value, "raw": value, "note": None}
    assert ps.read(f"  '{value.upper()}' ")["state"] == value


@pytest.mark.parametrize(
    ("value", "state"),
    [
        ("someday", "paused"),
        ("done", "completed"),
        ("archived", "completed"),
        ("完了", "completed"),
    ],
)
def test_older_words_read_as_their_state(value, state):
    assert ps.read(value) == {"state": state, "raw": value, "note": ps.LEGACY}


@pytest.mark.parametrize(("value", "note"), [(None, "unset"), ("", "unset"), ("wip", "unknown")])
def test_unknown_or_missing_reads_as_active_with_a_note(value, note):
    read = ps.read(value)
    assert read["state"] == "active" and read["note"] == note


def test_tally_keeps_the_vocabulary_order_and_drops_zeros():
    assert ps.tally(["paused", "active", "active", "waiting"]) == {
        "active": 2,
        "waiting": 1,
        "paused": 1,
    }
    assert ps.tally([]) == {}
