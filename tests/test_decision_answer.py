"""The answer a card tap sends is written from the stored card (#1946)."""

from __future__ import annotations

from claude_discord.decision_answer import Choice, compose_answer, read_choice

CARD = {
    "title": "公開する記事を選ぶ",
    "type": "multi",
    "options": [
        {"label": "記事A", "effect": "記事Aを予約公開する"},
        {"label": "記事B", "effect": "記事Bを予約公開する"},
        {"label": "記事C", "effect": "記事C"},
    ],
}


def test_read_choice_checks_the_card() -> None:
    assert read_choice({"options": [0, 2]}, CARD) == Choice((0, 2))
    assert read_choice({"options": 1}, CARD) == Choice((1,))
    assert read_choice({"options": [3]}, CARD) is None
    assert read_choice({"options": [True]}, CARD) is None
    assert read_choice({"options": []}, CARD) is None  # nothing chosen, nothing typed
    assert read_choice({"options": [0, 1]}, {**CARD, "type": "choice"}) is None
    assert read_choice({"value": "2027-01-06"}, {**CARD, "type": "input"}) == Choice(
        (), "2027-01-06"
    )
    assert read_choice("0", CARD) is None
    assert read_choice({"options": [0], "comment": 5}, CARD) is None


def test_a_multi_answer_lists_every_effect() -> None:
    text = compose_answer(CARD, Choice((0, 2), comment="Cは来週"))
    assert text.splitlines() == [
        "「公開する記事を選ぶ」への回答: 記事A、記事C",
        "→ 記事A: 記事Aを予約公開する",
        "ひとこと: Cは来週",
    ]


def test_a_value_answer_and_english() -> None:
    card = {"title": "Which year to check?", "type": "input", "options": []}
    assert compose_answer(card, Choice((), "2026")) == 'Answer to "Which year to check?": 2026'
