"""Every decision request becomes a card (#1946): repaired, coerced, or built by the relay."""

from __future__ import annotations

import json
import random
import string

import pytest

from claude_discord.decision_accept import (
    Fallback,
    accept_request,
    built_card,
    salvage_json,
)
from claude_discord.decision_request import (
    DETAIL_FIELDS,
    KINDS,
    MAX_CARD_CHARS,
    card_limit,
    card_parts,
    parse_request,
)
from tests.test_decision_requests import _good

SCOPES = {"drafts": "下書きまで"}
FALLBACK = Fallback(
    thread_name="請求書の送付", last_message="12月分の請求書を作りました。送りますか？"
)


def _valid(spec) -> None:
    """The stored card is one the strict check (without the material rule) accepts."""
    body = {
        **spec.card(),
        "key": spec.key,
        "detail": spec.detail,
    }
    body.pop("if_no_answer", None)
    parse_request(body, kind=spec.kind, require_material=False)
    total = sum(n for _, n in card_parts(spec.title, spec.context, spec.deadline, spec.options))
    assert total <= card_limit(spec.options)


def test_a_good_request_passes_unchanged() -> None:
    accepted = accept_request(_good(), kind="waiting")
    assert accepted.warnings == [] and accepted.coerced == []
    assert accepted.spec.title == _good()["title"]


def test_detail_choices_as_an_array_is_text_issue_1920() -> None:
    body = _good()
    body["detail"]["choices"] = ["A で消す", {"label": "B 残す", "effect": "書き出す"}]
    accepted = accept_request(body, kind="waiting")
    assert accepted.coerced == []
    assert accepted.spec.detail["choices"] == "- A で消す\n- B 残す: 書き出す"
    assert any("detail.choices" in w for w in accepted.warnings)


def test_a_non_string_detail_part_is_reported_as_such() -> None:
    body = _good()
    body["detail"]["now"] = 5
    with pytest.raises(Exception) as caught:
        parse_request(body, kind="waiting")
    assert "detail.now must be a string" in str(caught.value)


def test_a_missing_title_is_filled_from_the_detail() -> None:
    accepted = accept_request(_good(title=""), kind="waiting")
    assert accepted.spec.title == _good()["detail"]["ask"]
    assert "title:missing" in accepted.coerced


def test_a_vague_label_gets_its_effect() -> None:
    body = _good(
        options=[
            {"label": "OK", "effect": "PR #12 をマージして本番に出す", "recommended": True},
            {"label": "いいえ", "effect": "マージせず閉じる"},
        ]
    )
    labels = [o.label for o in accept_request(body, kind="waiting").spec.options]
    assert labels[0].startswith("OK：PR #12") and labels[1].startswith("いいえ：マージせず")


def test_a_missing_effect_is_the_label() -> None:
    body = _good(options=[{"label": "送った"}])
    spec = accept_request(body, kind="action").spec
    assert spec.options[0].effect == "送った"


def test_options_as_strings_become_choices() -> None:
    body = _good(options=["マージする: 本番に出す", "保留"])
    spec = accept_request(body, kind="waiting").spec
    assert [(o.label, o.effect) for o in spec.options] == [
        ("マージする", "本番に出す"),
        ("保留", "保留"),
    ]


def test_far_too_long_lines_are_cut_into_the_card() -> None:
    body = _good(title="長" * 300, context="文" * 900, deadline="期" * 200)
    spec = accept_request(body, kind="waiting").spec
    _valid(spec)
    assert len(spec.title) <= 80


def test_too_many_choices_are_cut_to_three() -> None:
    body = _good(options=[{"label": f"案{i}", "effect": f"結果{i}"} for i in range(6)])
    assert len(accept_request(body, kind="waiting").spec.options) == 3


def test_a_card_without_choices_becomes_a_text_answer() -> None:
    spec = accept_request(_good(options=[]), kind="waiting").spec
    assert spec.type == "input" and spec.input is not None


def test_a_review_without_choices_gets_approve_and_send_back() -> None:
    spec = accept_request(_good(options=None), kind="review").spec
    assert [o.input for o in spec.options] == [None, "text"]


def test_if_no_answer_that_is_not_allowed_is_dropped_not_refused() -> None:
    body = _good(if_no_answer={"after": "2026-12-20T09:00:00+09:00", "scope": "nope"})
    accepted = accept_request(body, kind="waiting", scopes=SCOPES)
    assert accepted.spec.if_no_answer is None
    assert any("if_no_answer" in w for w in accepted.warnings)


def test_a_valid_if_no_answer_is_kept_through_coercion() -> None:
    body = _good(title="", if_no_answer={"after": "2026-12-20T09:00:00+09:00", "scope": "drafts"})
    spec = accept_request(body, kind="waiting", scopes=SCOPES).spec
    assert spec.if_no_answer is not None and spec.if_no_answer.scope == "drafts"


def test_input_and_multi_cards() -> None:
    spec = accept_request(
        _good(
            type="input",
            options=[],
            input={"kind": "date", "placeholder": "在宅できる日", "suggestions": ["1/4", "1/5"]},
        ),
        kind="waiting",
    ).spec
    assert spec.type == "input" and spec.input.kind == "date"
    assert spec.card()["input"]["suggestions"] == ["1/4", "1/5"]
    multi = accept_request(
        _good(
            type="multi",
            options=[{"label": f"記事{i}", "effect": f"記事{i}を公開"} for i in range(5)],
        ),
        kind="waiting",
    ).spec
    assert multi.type == "multi" and len(multi.options) == 5


def test_an_option_may_ask_for_a_value() -> None:
    body = _good(
        options=[
            {"label": "1/4（月）午前", "effect": "この日で返信を送る", "recommended": True},
            {"label": "別の日", "effect": "入れた日で返信を送る", "input": "date"},
        ]
    )
    spec = accept_request(body, kind="waiting").spec
    assert spec.options[1].input == "date"
    assert spec.card()["options"][1]["input"] == "date"


def test_the_built_card_is_answerable_and_valid() -> None:
    for kind in KINDS:
        spec = built_card(kind, FALLBACK)
        _valid(spec)
        assert spec.title == "請求書の送付" and spec.type == "input"
    _valid(built_card("waiting", Fallback()))


def test_salvage_reads_what_hand_written_json_got_wrong() -> None:
    assert salvage_json('{"title": "改行\n入り", "x": 1,}') == {"title": "改行\n入り", "x": 1}
    assert salvage_json('{"title": "請求書を送るか", "context": "壊れ') == {
        "title": "請求書を送るか"
    }
    assert salvage_json("not json at all") is None


# -- any input --------------------------------------------------------------------------
def _junk(rng: random.Random, depth: int = 0):
    pick = rng.randrange(9 if depth < 3 else 5)
    if pick == 0:
        return None
    if pick == 1:
        return rng.choice([True, False, 0, -1, 10**20, 3.5])
    if pick in (2, 3, 4):
        alphabet = string.printable + "あいう漢字🎉​"
        return "".join(rng.choice(alphabet) for _ in range(rng.choice([0, 1, 5, 30, 200, 5000])))
    if pick in (5, 6):
        return [_junk(rng, depth + 1) for _ in range(rng.randrange(6))]
    keys = [
        "title",
        "context",
        "options",
        "deadline",
        "detail",
        "key",
        "if_no_answer",
        "due_at",
        "unblocks",
        "type",
        "input",
        "label",
        "effect",
        "recommended",
        "kind",
        "suggestions",
        *DETAIL_FIELDS,
        "junk",
    ]
    return {rng.choice(keys): _junk(rng, depth + 1) for _ in range(rng.randrange(8))}


@pytest.mark.parametrize("seed", range(400))
def test_any_input_is_accepted_as_a_valid_card(seed: int) -> None:
    rng = random.Random(seed)
    body = _junk(rng)
    if seed % 3 == 0:  # start near a real request, then break parts of it
        body = _good()
        for _ in range(rng.randrange(1, 5)):
            options = body.get("options")
            targets = [body, body.get("detail"), *(options if isinstance(options, list) else [])]
            target = rng.choice([t for t in targets if isinstance(t, dict)])
            target[rng.choice([*target, "x"])] = _junk(rng, 1)
    kind = rng.choice(KINDS)
    accepted = accept_request(body, kind=kind, scopes=rng.choice([None, SCOPES]), fallback=FALLBACK)
    _valid(accepted.spec)
    json.dumps(accepted.spec.card(), ensure_ascii=False)
    assert all(isinstance(w, str) for w in accepted.warnings)


def test_the_card_budget_grows_only_for_more_boxes() -> None:
    assert card_limit(()) == MAX_CARD_CHARS


def test_duplicate_labels_at_full_length_get_numbers() -> None:
    # A 24-character label repeated used to loop forever: the mark was appended, then cut.
    long = "長" * 24
    body = _good(options=[{"label": long, "effect": f"案{i}"} for i in range(3)])
    labels = [o.label for o in accept_request(body, kind="waiting").spec.options]
    assert len(set(labels)) == 3 and all(len(x) <= 24 for x in labels)
    assert labels[1].endswith("(2)") and labels[2].endswith("(3)")
