"""Decision requests the relay repairs instead of refusing (#1909).

About a quarter of the requests agents sent were refused, most of them by a few characters.
Each refusal costs a rewrite, and an agent that is refused twice stops sending cards. What the
relay can repair without changing what the card says is repaired and reported as a warning;
everything else is still refused, with a message that says where to cut.
"""

from __future__ import annotations

import copy

import pytest

from claude_discord.decision_repair import repair_request
from claude_discord.decision_request import (
    MAX_CARD_CHARS,
    MAX_CONTEXT,
    MAX_DEADLINE,
    MAX_LABEL,
    DecisionRequestError,
    parse_request,
    reason_codes,
    refusal,
)
from tests.test_decision_requests import _good


def _card_chars(body: dict) -> int:
    total = len(body["title"]) + len(body["context"]) + len(body["deadline"])
    return total + sum(len(o["label"]) + len(o["effect"]) for o in body["options"])


def _repaired(body: dict, kind: str = "waiting") -> tuple[dict, list[str]]:
    original = copy.deepcopy(body)
    fixed, warnings = repair_request(body, kind=kind)
    assert body == original, "the agent's body must not be changed in place"
    return fixed, warnings


# -- what is repaired ----------------------------------------------------------


def test_a_good_request_is_left_alone() -> None:
    fixed, warnings = _repaired(_good())
    assert fixed == _good()
    assert warnings == []


def test_a_context_a_little_too_long_is_trimmed_with_an_ellipsis() -> None:
    body = _good(context="あ" * (MAX_CONTEXT + 12))
    fixed, warnings = _repaired(body)
    assert len(fixed["context"]) == MAX_CONTEXT
    assert fixed["context"].endswith("…")
    assert len(warnings) == 1 and "context" in warnings[0]
    parse_request(fixed, kind="waiting")


def test_a_field_far_too_long_is_not_trimmed() -> None:
    body = _good(context="あ" * (MAX_CONTEXT * 2))
    fixed, warnings = _repaired(body)
    assert fixed["context"] == body["context"]
    assert warnings == []


def test_label_and_deadline_are_trimmed_too() -> None:
    body = _good(deadline="d" * (MAX_DEADLINE + 5))
    body["options"][1]["label"] = "L" * (MAX_LABEL + 3)
    fixed, warnings = _repaired(body)
    assert len(fixed["deadline"]) == MAX_DEADLINE
    assert len(fixed["options"][1]["label"]) == MAX_LABEL
    assert len(warnings) == 2
    parse_request(fixed, kind="waiting")


def test_a_line_break_in_a_one_line_field_becomes_a_space() -> None:
    fixed, warnings = _repaired(_good(title="消す前に\nデータを残すか"))
    assert fixed["title"] == "消す前に データを残すか"
    assert len(warnings) == 1
    parse_request(fixed, kind="waiting")


def test_a_card_slightly_over_the_total_is_cut_from_its_longest_line() -> None:
    body = _good(context="c" * MAX_CONTEXT)
    body["options"][0]["effect"] = "e" * 100
    over = _card_chars(body) - MAX_CARD_CHARS
    assert 0 < over <= 60
    fixed, warnings = _repaired(body)
    assert _card_chars(fixed) <= MAX_CARD_CHARS
    assert fixed["title"] == body["title"]
    assert any("card" in w for w in warnings)
    parse_request(fixed, kind="waiting")


def test_a_card_far_over_the_total_is_left_for_the_agent() -> None:
    body = _good(context="c" * MAX_CONTEXT, deadline="d" * MAX_DEADLINE)
    for option in body["options"]:
        option["effect"] = "e" * 100
    body["options"].append({"label": "C", "effect": "e" * 100})
    assert _card_chars(body) - MAX_CARD_CHARS > 100
    fixed, _ = _repaired(body)
    with pytest.raises(DecisionRequestError):
        parse_request(fixed, kind="waiting")


def test_detail_parts_that_copy_the_card_are_filled_in() -> None:
    body = _good()
    for name in ("ask", "choices", "deadline", "recommendation", "about"):
        del body["detail"][name]
    fixed, warnings = _repaired(body)
    detail = fixed["detail"]
    assert detail["ask"] == body["title"]
    assert detail["about"] == body["context"]
    assert detail["deadline"] == body["deadline"]
    assert "A で消す" in detail["choices"] and "B 残す" in detail["choices"]
    assert detail["recommendation"].startswith("A で消す")
    assert len(warnings) == 1
    parse_request(fixed, kind="waiting")


def test_what_only_the_agent_knows_is_never_invented() -> None:
    body = _good()
    del body["detail"]["now"]
    del body["detail"]["materials"]
    fixed, _ = _repaired(body)
    assert "now" not in fixed["detail"]
    assert "materials" not in fixed["detail"]


def test_a_single_choice_with_if_no_answer_becomes_the_recommendation() -> None:
    body = _good(options=[{"label": "確認した", "effect": "次の作業に進む"}])
    body["if_no_answer"] = {"after": "2026-12-11T09:00:00+09:00", "scope": "drafts"}
    fixed, warnings = _repaired(body, kind="review")
    assert fixed["options"][0]["recommended"] is True
    assert len(warnings) == 1


def test_two_choices_without_a_recommendation_are_not_guessed() -> None:
    body = _good()
    body["options"][0]["recommended"] = False
    fixed, warnings = _repaired(body)
    assert not any(o.get("recommended") for o in fixed["options"])
    assert warnings == []


def test_a_malformed_body_passes_through_for_the_validator() -> None:
    for body in (["not", "an", "object"], {"title": 3, "options": "x", "detail": []}):
        fixed, warnings = repair_request(body, kind="waiting")
        assert warnings == []


# -- a review whose file is queued ---------------------------------------------


def test_a_review_pointing_at_a_queued_file_is_accepted() -> None:
    body = _good()
    body["detail"]["materials"] = "添付のスライドを見てください"
    with pytest.raises(DecisionRequestError):
        parse_request(body, kind="review")
    spec = parse_request(body, kind="review", files=["deck.pdf"])
    assert spec.kind == "review"


# -- refusals that say where to cut --------------------------------------------


def test_the_card_refusal_names_each_part_and_how_much_to_cut() -> None:
    body = _good(context="c" * MAX_CONTEXT, deadline="d" * MAX_DEADLINE)
    for option in body["options"]:
        option["effect"] = "e" * 100
    with pytest.raises(DecisionRequestError) as caught:
        parse_request(body, kind="waiting")
    (message,) = [p for p in caught.value.problems if p.startswith("The card")]
    over = _card_chars(body) - MAX_CARD_CHARS
    assert f"cut at least {over}" in message
    assert f"context {MAX_CONTEXT}" in message
    assert "options[0].effect 100" in message


def test_a_long_field_refusal_says_how_much_to_cut() -> None:
    with pytest.raises(DecisionRequestError) as caught:
        parse_request(_good(context="c" * (MAX_CONTEXT + 90)), kind="waiting")
    assert any("cut 90" in p and "context" in p for p in caught.value.problems)


def test_the_review_refusal_mentions_the_attachment_marker() -> None:
    body = _good()
    body["detail"]["materials"] = "see the attached file"
    with pytest.raises(DecisionRequestError) as caught:
        parse_request(body, kind="review")
    assert any("attachment" in p for p in caught.value.problems)


def test_refusal_carries_reason_codes() -> None:
    body = _good(title="", context="c" * 400)
    body["detail"]["materials"] = "x"
    with pytest.raises(DecisionRequestError) as caught:
        parse_request(body, kind="review")
    out = refusal(caught.value)
    assert {"title:missing", "context:too_long", "review:no_material"} <= set(out["reasons"])


def test_reason_codes_never_carry_the_agents_text() -> None:
    problems = [
        "The card is 333 characters; keep it within 300",
        "options[2].effect is 120 characters; keep it within 100",
        "detail.now is required",
        "Unknown field 'secret-name'; the fields are ...",
        "Mark exactly one option as recommended",
    ]
    assert reason_codes(problems) == [
        "card:too_long",
        "options.effect:too_long",
        "detail.now:missing",
        "unknown_field",
        "options:recommended",
    ]


# -- what the agent is told ------------------------------------------------------


def test_the_guide_asks_for_proposals_as_cards_and_mentions_repairs() -> None:
    from claude_discord.decision_request import agent_guide

    guide = agent_guide()
    assert "is a question too: send it as a card" in guide
    assert "The relay accepts every card" in guide


def test_queued_files_are_names_only(tmp_path) -> None:
    from claude_discord.ext.decision_api import queued_files

    (tmp_path / ".ccdb-attachments-7").write_text("/a/b/deck.pdf\n\n")
    (tmp_path / ".ccdb-attachments-7.pending").write_text("/c/memo.md\n")
    assert queued_files(str(tmp_path), 7) == ["deck.pdf", "memo.md"]
    assert queued_files(str(tmp_path), 8) == []
    assert queued_files(None, 7) == []
