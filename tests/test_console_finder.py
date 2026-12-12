"""The AI thread finder: describe a thread in your own words, jump to it (#1921).

Nothing is stored and no thread is created: a cheap one-shot model splits the request
into literal search terms, the existing search collects candidates, and the model
ranks them. Only candidate IDs survive, and a missing or failing model falls back to
the plain search results.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from claude_discord.console.finder import (
    MAX_RESULTS,
    MAX_TERMS,
    ThreadFinder,
    fallback_terms,
    parse_ranking,
    parse_terms,
)
from tests.test_console_conversations import AUTH, WRITE, _start
from tests.test_console_conversations import env as conversation_env

env = conversation_env


def _hit(item_id: str, title: str, when: str = "2026-12-01T00:00:00Z", **extra: Any):
    item = {"id": item_id, "title": title, "last_activity_at": when, **extra}
    return {"item": item, "snippet": f"about {title}", "source": "body"}


class FakeSearch:
    """The existing search, one literal query at a time."""

    def __init__(self, index: dict[str, list[dict[str, Any]]]) -> None:
        self.index = index
        self.queries: list[str] = []

    async def __call__(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        return {"results": self.index.get(query, []), "partial": False}


class FakeModel:
    """Answers the split prompt, then the rank prompt."""

    def __init__(self, *answers: str | None | Exception) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    async def __call__(self, prompt: str, *, timeout: float) -> str | None:
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


# -- splitting the request into search terms ------------------------------------


def test_parse_terms_keeps_clean_unique_terms():
    raw = 'Sure: {"terms": ["freee", " 見積 ", "FREEE", "", 3, "x' + "y" * 200 + '"]}'
    assert parse_terms(raw) == ["freee", "見積"]


def test_parse_terms_caps_the_number_of_terms():
    raw = json.dumps({"terms": [f"t{i}" for i in range(10)]})
    assert parse_terms(raw) == [f"t{i}" for i in range(MAX_TERMS)]


@pytest.mark.parametrize("raw", [None, "", "no json", '{"terms": "freee"}', '{"terms": []}'])
def test_parse_terms_rejects_unusable_answers(raw):
    assert parse_terms(raw) is None


def test_fallback_terms_use_the_words_of_the_request():
    assert fallback_terms("freee  見積  freee") == ["freee 見積 freee", "freee", "見積"]
    assert fallback_terms("見積もりのやつ") == ["見積もりのやつ"]


# -- ranking ---------------------------------------------------------------------


def test_parse_ranking_drops_ids_that_were_not_candidates():
    raw = json.dumps(
        {
            "results": [
                {"id": "t9", "reason": "made up"},
                {"id": "t1", "reason": "the freee estimate"},
                {"id": "t1", "reason": "duplicate"},
                {"id": "t2"},
                "junk",
            ]
        }
    )
    assert parse_ranking(raw, {"t1", "t2", "t3"}) == [
        ("t1", "the freee estimate"),
        ("t2", ""),
    ]


@pytest.mark.parametrize("raw", [None, "nope", '{"results": "t1"}'])
def test_parse_ranking_rejects_unusable_answers(raw):
    assert parse_ranking(raw, {"t1"}) is None


# -- the whole find ----------------------------------------------------------------


async def test_find_splits_searches_and_ranks_only_real_candidates():
    search = FakeSearch(
        {
            "freee": [_hit("t1", "freee estimate"), _hit("t2", "freee invoices")],
            "見積": [_hit("t1", "freee estimate"), _hit("t3", "HRD estimate")],
        }
    )
    model = FakeModel(
        '{"terms": ["freee", "見積"]}',
        json.dumps(
            {
                "results": [
                    {"id": "t404", "reason": "invented"},
                    {"id": "t1", "reason": "先週の freee の見積"},
                    {"id": "t3", "reason": "別の見積"},
                ]
            }
        ),
    )
    found = await ThreadFinder(search, model).find("先週の freee の見積もりのやつ")

    assert search.queries == ["freee", "見積"]
    assert found["ai"] is True
    assert found["notice"] is None
    assert found["terms"] == ["freee", "見積"]
    assert [(r["item"]["id"], r["reason"]) for r in found["results"]] == [
        ("t1", "先週の freee の見積"),
        ("t3", "別の見積"),
    ]
    # The model sees summaries of the candidates, never anything else to act on.
    rank_prompt = model.prompts[1]
    assert "freee invoices" in rank_prompt and "t2" in rank_prompt


async def test_find_falls_back_to_plain_results_when_the_model_fails():
    search = FakeSearch(
        {
            "freee 見積": [],
            "freee": [_hit("t1", "old", "2026-11-01T00:00:00Z"), _hit("t2", "new")],
            "見積": [_hit("t2", "new"), _hit("t3", "other")],
        }
    )
    found = await ThreadFinder(search, FakeModel(None, None)).find("freee 見積")

    assert found["ai"] is False
    assert found["notice"] == "model_failed"
    assert found["terms"] == ["freee 見積", "freee", "見積"]
    # Matched by more terms first, then the most recent.
    assert [r["item"]["id"] for r in found["results"]] == ["t2", "t3", "t1"]
    assert all(r["reason"] == "" for r in found["results"])


async def test_find_keeps_the_terms_when_only_ranking_fails():
    search = FakeSearch({"freee": [_hit("t1", "freee estimate")]})
    model = FakeModel('{"terms": ["freee"]}', RuntimeError("boom"))
    found = await ThreadFinder(search, model).find("the freee thing")

    assert found["ai"] is False
    assert found["notice"] == "model_failed"
    assert found["terms"] == ["freee"]
    assert [r["item"]["id"] for r in found["results"]] == ["t1"]


async def test_find_without_a_model_is_plain_search():
    search = FakeSearch({"freee": [_hit("t1", "freee estimate")]})
    found = await ThreadFinder(search, None).find("freee")

    assert found["ai"] is False
    assert found["notice"] == "model_unavailable"
    assert [r["item"]["id"] for r in found["results"]] == ["t1"]


async def test_find_skips_deleted_threads_and_caps_results():
    hits = [_hit(f"t{i}", f"thread {i}") for i in range(12)]
    hits.append({**_hit("a99", "deleted"), "archived": True})
    search = FakeSearch({"x": hits})
    found = await ThreadFinder(search, None).find("x")
    ids = [r["item"]["id"] for r in found["results"]]
    assert len(ids) == MAX_RESULTS
    assert "a99" not in ids


async def test_find_reports_no_candidates_without_asking_to_rank():
    model = FakeModel('{"terms": ["nothing"]}')
    found = await ThreadFinder(FakeSearch({}), model).find("nothing here")
    assert found["results"] == []
    assert len(model.prompts) == 1


# -- the route -------------------------------------------------------------------------


async def test_route_requires_auth_and_csrf(env):
    assert (await env.client.post("/console/api/find", json={"q": "x"})).status == 401
    assert (await env.client.post("/console/api/find", json={"q": "x"}, headers=AUTH)).status == 403


@pytest.mark.parametrize("body", [{}, {"q": ""}, {"q": "  "}, {"q": "x" * 501}, {"q": 3}])
async def test_route_rejects_bad_queries(env, body):
    response = await env.client.post("/console/api/find", json=body, headers=WRITE)
    assert response.status == 400


async def test_route_finds_with_plain_search_when_no_model_is_set(env):
    item = await _start(env, "Quarterly freee estimate")
    response = await env.client.post("/console/api/find", json={"q": "freee"}, headers=WRITE)
    assert response.status == 200
    found = await response.json()
    assert found["ai"] is False
    assert found["notice"] == "model_unavailable"
    assert [r["item"]["id"] for r in found["results"]] == [item]


async def test_route_uses_the_console_model_and_stores_nothing(env):
    item = await _start(env, "Quarterly freee estimate")
    before = len((await (await env.client.get("/console/api/board", headers=AUTH)).json())["items"])
    model = FakeModel(
        '{"terms": ["freee"]}',
        json.dumps({"results": [{"id": item, "reason": "the estimate"}]}),
    )
    env.console.quick_ask = model
    response = await env.client.post(
        "/console/api/find", json={"q": "that freee estimate"}, headers=WRITE
    )
    found = await response.json()
    assert found["ai"] is True
    assert [(r["item"]["id"], r["reason"]) for r in found["results"]] == [(item, "the estimate")]
    after = len((await (await env.client.get("/console/api/board", headers=AUTH)).json())["items"])
    assert after == before
