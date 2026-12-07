"""A goal's metric and focus lines (ADR-0039): read as the person wrote them, never fetched."""

from __future__ import annotations

import pytest

from claude_discord.console import goal_outcome as oc


@pytest.mark.parametrize(
    ("text", "name", "current", "target", "previous", "delta"),
    [
        ("指名相談 0 / 月1件", "指名相談", "0", "月1件", None, None),
        ("登録者 12,345 / 20,000（前回 12,000）", "登録者", "12,345", "20,000", "12,000", 345),
        ("体重 72.4kg / 70kg (prev 73.0kg)", "体重", "72.4kg", "70kg", "73.0kg", -0.6),
        ("継続収入 ／ 月10万円", "継続収入", None, "月10万円", None, None),
        ("3 / 5", "", "3", "5", None, None),
        (
            "月の継続収入額（金額は本人が決める）",
            "月の継続収入額（金額は本人が決める）",
            None,
            None,
            None,
            None,
        ),
        ("A/B テスト 2 / 4", "A/B テスト", "2", "4", None, None),
    ],
)
def test_a_metric_line_reads_as_name_current_and_target(
    text, name, current, target, previous, delta
) -> None:
    got = oc.metric(text)
    assert got is not None
    assert (got["name"], got["current"], got["target"]) == (name, current, target)
    assert (got["previous"], got["delta"]) == (previous, delta)


def test_an_empty_metric_is_skipped_and_at_most_three_are_kept() -> None:
    assert oc.metric("   ") is None
    assert len(oc.metrics(["a 1 / 2", "", "b 1 / 2", "c 1 / 2", "d 1 / 2"])) == 3


def test_focus_lines_are_joined_and_cut() -> None:
    assert oc.focus([]) is None
    assert oc.focus(["1️⃣ Ebi Study", "  3️⃣  nestlab "]) == "1️⃣ Ebi Study / 3️⃣ nestlab"
    long = oc.focus(["x" * 500])
    assert long is not None and len(long) == oc.MAX_FOCUS and long.endswith("…")
