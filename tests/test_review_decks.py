"""Review decks (ADR-0030): registered by an agent, swiped by a person, answered in the thread."""

from __future__ import annotations

import json
import re
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.review_repo import (
    MAX_OPEN_PER_THREAD,
    STATE_OPEN,
    STATE_REPLACED,
    STATE_SUBMITTED,
    STATE_WITHDRAWN,
    ReviewDeckLimitError,
    ReviewDeckRepository,
)
from claude_discord.ext import review_api
from claude_discord.review_deck import (
    DEFAULT_REASONS,
    MAX_CARDS,
    ReviewDeckError,
    build_result,
    parse_deck,
    parse_submission,
    result_message,
)
from tests.console_http import console_api, console_http

THREAD = 1576734515441696819  # larger than 2**53, as real thread ids are
TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32


def _deck(**over: Any) -> dict[str, Any]:
    deck: dict[str, Any] = {
        "title": "Settings screen after the redesign",
        "cards": [
            {
                "id": "header",
                "title": "Header",
                "check": "The title fits on one line",
                "image": "https://example.com/header.png",
            },
            {
                "id": "copy",
                "title": "Save button wording",
                "check": "The button says Save, not Submit",
                "markdown": "**Save** is the label",
                "reasons": ["wording", "too long"],
            },
            {
                "id": "page",
                "title": "Rendered page",
                "check": "Nothing overlaps",
                "html": "<p>hello</p>",
                "url": "https://example.com/settings",
            },
        ],
    }
    deck.update(over)
    return deck


def _problems(body: Any) -> list[str]:
    with pytest.raises(ReviewDeckError) as caught:
        parse_deck(body)
    return caught.value.problems


# -- the deck ------------------------------------------------------------------------------


def test_a_deck_keeps_its_cards_in_order_and_fills_in_the_default_reasons() -> None:
    spec = parse_deck(_deck())

    assert [c.id for c in spec.cards] == ["header", "copy", "page"]
    assert spec.cards[0].reasons == DEFAULT_REASONS
    assert spec.cards[1].reasons == ("wording", "too long")


def test_a_deck_level_reason_list_replaces_the_default() -> None:
    spec = parse_deck(_deck(reasons=["ugly", "slow"]))

    assert spec.cards[0].reasons == ("ugly", "slow")
    assert spec.cards[1].reasons == ("wording", "too long")


def test_every_problem_is_listed_at_once() -> None:
    problems = _problems(
        {
            "title": "",
            "extra": 1,
            "cards": [
                {"id": "a b", "title": "x"},
                {"id": "c", "title": "y", "check": "z", "markdown": "m", "html": "h"},
            ],
        }
    )

    assert "title is required" in problems
    assert "unknown fields: extra" in problems
    assert any("cards[0].id" in p for p in problems)
    assert "cards[0].check is required" in problems
    assert "cards[1] has both markdown and html; send one" in problems


@pytest.mark.parametrize(
    "image",
    [
        "http://example.com/a.png",
        "javascript:alert(1)",
        "data:image/png;base64,AAAA",
        "/console/api/files/1/abc/a.png",
        "/console/api/reviews/files/../../etc/passwd",
    ],
)
def test_an_image_is_https_or_a_file_uploaded_for_decks(image: str) -> None:
    deck = _deck()
    deck["cards"][0]["image"] = image

    assert any("cards[0].image" in p for p in _problems(deck))


def test_an_uploaded_image_url_is_accepted() -> None:
    deck = _deck()
    deck["cards"][0]["image"] = "/console/api/reviews/files/" + "a" * 32 + "/shot.png"

    assert parse_deck(deck).cards[0].image.endswith("/shot.png")


def test_a_link_must_be_http_or_https() -> None:
    deck = _deck()
    deck["cards"][2]["url"] = "javascript:alert(1)"

    assert any("cards[2].url" in p for p in _problems(deck))


def test_card_ids_are_unique_and_the_deck_has_a_size_limit() -> None:
    deck = _deck()
    deck["cards"][1]["id"] = "header"
    assert "card ids must be unique: header" in _problems(deck)

    many = [{"id": f"c{i}", "title": "t", "check": "c"} for i in range(MAX_CARDS + 1)]
    assert any("split the deck" in p for p in _problems(_deck(cards=many)))


# -- the answers ---------------------------------------------------------------------------


def test_a_submission_orders_answers_like_the_deck_and_lists_what_was_skipped() -> None:
    cards = list(parse_deck(_deck()).cards)
    submission = parse_submission(
        {
            "answers": [
                {"card_id": "page", "verdict": "approve"},
                {"card_id": "header", "verdict": "reject", "reasons": ["layout"], "comment": "x"},
            ],
            "instructions": "Also check dark mode",
        },
        cards,
    )

    assert [a.card_id for a in submission.answers] == ["header", "page"]
    assert submission.unreviewed == ("copy",)
    assert submission.instructions == "Also check dark mode"


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ({"card_id": "nope", "verdict": "approve"}, "not a card of this deck"),
        ({"card_id": "header", "verdict": "maybe"}, "verdict must be one of"),
        ({"card_id": "header", "verdict": "reject"}, "needs a reason or a comment"),
        ({"card_id": "copy", "verdict": "reject", "reasons": ["layout"]}, "not offered"),
        ({"card_id": "header", "verdict": "approve", "reasons": ["layout"]}, "reject only"),
        ({"card_id": "header", "verdict": "instruct"}, "instruction needs its text"),
        ({"card_id": "header", "verdict": "approve", "comment": "x" * 501}, "over 500"),
    ],
)
def test_a_submission_the_deck_cannot_take_is_refused(answer: dict, problem: str) -> None:
    cards = list(parse_deck(_deck()).cards)
    with pytest.raises(ReviewDeckError) as caught:
        parse_submission({"answers": [answer]}, cards)

    assert any(problem in p for p in caught.value.problems)


def test_one_answer_per_card_and_something_to_send() -> None:
    cards = list(parse_deck(_deck()).cards)
    twice = [{"card_id": "header", "verdict": "approve"}] * 2
    with pytest.raises(ReviewDeckError, match="one answer per card"):
        parse_submission({"answers": twice}, cards)
    with pytest.raises(ReviewDeckError, match="nothing to send"):
        parse_submission({"answers": []}, cards)


def test_the_result_carries_every_field_the_agent_reads() -> None:
    spec = parse_deck(_deck(key="settings-v2"))
    submission = parse_submission(
        {
            "answers": [
                {"card_id": "header", "verdict": "reject", "reasons": ["layout", "data"]},
                {"card_id": "copy", "verdict": "instruct", "comment": "Use Japanese"},
            ]
        },
        list(spec.cards),
    )

    result = build_result("d1", spec, submission)

    assert result == {
        "type": "review_result",
        "deck_id": "d1",
        "key": "settings-v2",
        "title": "Settings screen after the redesign",
        "complete": False,
        "counts": {"approve": 0, "reject": 1, "instruct": 1, "unreviewed": 1},
        "answers": [
            {
                "card_id": "header",
                "title": "Header",
                "verdict": "reject",
                "reasons": ["layout", "data"],
                "comment": "",
            },
            {
                "card_id": "copy",
                "title": "Save button wording",
                "verdict": "instruct",
                "reasons": [],
                "comment": "Use Japanese",
            },
        ],
        "unreviewed": ["page"],
        "instructions": "",
    }


def test_the_message_says_what_happened_and_carries_the_result_as_json() -> None:
    spec = parse_deck(_deck())
    submission = parse_submission(
        {"answers": [{"card_id": c.id, "verdict": "approve"} for c in spec.cards]},
        list(spec.cards),
    )
    result = build_result("d1", spec, submission)

    text = result_message(result)

    assert text.startswith(
        '🃏 Review deck "Settings screen after the redesign" answered: 3 approved'
    )
    assert "not reviewed" not in text
    block = re.search(r"```json\n(.*)\n```", text, re.S)
    assert block is not None
    assert json.loads(block.group(1)) == result


# -- the store -----------------------------------------------------------------------------


@pytest.fixture
async def repo(tmp_path) -> ReviewDeckRepository:
    reviews = ReviewDeckRepository(str(tmp_path / "sessions.db"))
    await reviews.init_db()
    return reviews


async def test_a_deck_with_the_same_key_replaces_the_open_one(repo) -> None:
    first = await repo.put(THREAD, parse_deck(_deck(key="k")))
    second = await repo.put(THREAD, parse_deck(_deck(key="k")))
    other = await repo.put(THREAD, parse_deck(_deck()))

    assert (await repo.get(first.id)).state == STATE_REPLACED
    assert [d.id for d in await repo.list_open()] == [second.id, other.id]


async def test_a_thread_holds_a_bounded_number_of_open_decks(repo) -> None:
    for _ in range(MAX_OPEN_PER_THREAD):
        await repo.put(THREAD, parse_deck(_deck()))

    with pytest.raises(ReviewDeckLimitError):
        await repo.put(THREAD, parse_deck(_deck()))
    await repo.put(THREAD + 1, parse_deck(_deck()))  # another thread is not limited by it


async def test_a_deck_is_answered_once_and_can_be_released_again(repo) -> None:
    deck = await repo.put(THREAD, parse_deck(_deck()))

    assert await repo.claim_submission(deck.id, {"ok": 1}, "owner") is True
    assert await repo.claim_submission(deck.id, {"ok": 2}, "owner") is False
    stored = await repo.get(deck.id)
    assert stored.state == STATE_SUBMITTED
    assert stored.result == {"ok": 1}

    await repo.release_submission(deck.id)
    assert (await repo.get(deck.id)).state == STATE_OPEN


async def test_only_the_owning_thread_withdraws_its_deck(repo) -> None:
    deck = await repo.put(THREAD, parse_deck(_deck()))

    assert await repo.withdraw(THREAD + 1, deck.id) is False
    assert await repo.withdraw(THREAD, deck.id) is True
    assert await repo.list_open() == []


async def test_finishing_a_thread_closes_only_its_open_decks(repo) -> None:
    mine = await repo.put(THREAD, parse_deck(_deck()))
    answered = await repo.put(THREAD, parse_deck(_deck()))
    await repo.claim_submission(answered.id, {"ok": 1}, "owner")
    other = await repo.put(THREAD + 1, parse_deck(_deck()))

    assert await repo.withdraw_all(THREAD) == 1
    assert (await repo.get(mine.id)).state == STATE_WITHDRAWN
    assert (await repo.get(answered.id)).state == STATE_SUBMITTED
    assert [d.id for d in await repo.list_open()] == [other.id]


# -- the control plane ---------------------------------------------------------------------


@pytest.fixture
async def rest(repo):
    def route(handler):
        async def wrapped(request: web.Request) -> web.Response:
            return await handler(request, repo)

        return wrapped

    app = web.Application()
    app.router.add_post("/api/threads/{thread_id}/reviews", route(review_api.handle_put_deck))
    app.router.add_get("/api/threads/{thread_id}/reviews", route(review_api.handle_list_decks))
    app.router.add_delete(
        "/api/threads/{thread_id}/reviews/{deck_id}", route(review_api.handle_withdraw_deck)
    )
    app.router.add_post("/api/reviews/files", route(review_api.handle_upload_file))
    app.router.add_get("/api/reviews/{deck_id}", route(review_api.handle_get_deck))
    async with TestClient(TestServer(app)) as client:
        yield client


async def test_an_agent_registers_a_deck_and_gets_the_console_link(rest) -> None:
    resp = await rest.post(f"/api/threads/{THREAD}/reviews", json=_deck())
    assert resp.status == 201
    deck = (await resp.json())["deck"]

    assert deck["thread_id"] == str(THREAD)
    assert deck["state"] == "open"
    assert deck["console_path"] == f"/#review/{deck['id']}"
    listed = await (await rest.get(f"/api/threads/{THREAD}/reviews")).json()
    assert [d["id"] for d in listed["decks"]] == [deck["id"]]
    assert (await rest.get(f"/api/reviews/{deck['id']}")).status == 200


async def test_a_bad_deck_is_refused_with_its_problems_and_the_format(rest) -> None:
    resp = await rest.post(f"/api/threads/{THREAD}/reviews", json={"title": "x"})

    assert resp.status == 400
    body = await resp.json()
    assert "cards must be a non-empty list" in body["problems"]
    assert "/api/threads/{thread_id}/reviews" in body["format"]
    assert (await rest.post("/api/threads/abc/reviews", json=_deck())).status == 400
    assert (await rest.get("/api/reviews/unknown")).status == 404


async def test_an_agent_withdraws_its_deck(rest) -> None:
    deck = (await (await rest.post(f"/api/threads/{THREAD}/reviews", json=_deck())).json())["deck"]

    resp = await rest.delete(f"/api/threads/{THREAD}/reviews/{deck['id']}")
    assert (await resp.json())["status"] == "withdrawn"
    again = await rest.delete(f"/api/threads/{THREAD}/reviews/{deck['id']}")
    assert (await again.json())["status"] == "not open"


async def test_an_uploaded_image_answers_a_url_a_card_can_list(rest) -> None:
    resp = await rest.post(
        "/api/reviews/files",
        data=PNG,
        headers={"Content-Type": "image/png", "X-Filename": "shot.png"},
    )
    assert resp.status == 201
    url = (await resp.json())["url"]
    assert re.fullmatch(r"/console/api/reviews/files/[0-9a-f]{32}/shot\.png", url)

    deck = _deck()
    deck["cards"][0]["image"] = url
    assert (await rest.post(f"/api/threads/{THREAD}/reviews", json=deck)).status == 201


async def test_only_images_can_be_uploaded(rest) -> None:
    resp = await rest.post("/api/reviews/files", data=MP4, headers={"Content-Type": "video/mp4"})
    assert resp.status == 415
    fake = await rest.post(
        "/api/reviews/files", data=b"<svg/>", headers={"Content-Type": "image/png"}
    )
    assert fake.status == 400


# -- the Console ---------------------------------------------------------------------------


@pytest.fixture
async def console(tmp_path, repo):
    work = WorkItemRepository(str(tmp_path / "sessions.db"))
    await work.init_db()
    api = console_api()
    api.decision_repo = None
    api.page_repo = None
    api.review_repo = repo
    server = ConsoleServer(api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    server._deliver = AsyncMock(return_value=web.json_response({"status": "delivered"}, status=202))
    async with console_http(server) as client:
        yield client, server


async def _submit(client: TestClient, deck_id: str, body: dict) -> Any:
    return await client.post(f"/console/api/reviews/{deck_id}/submit", json=body, headers=WRITE)


async def test_the_board_lists_open_decks_without_their_content(console, repo) -> None:
    client, _ = console
    deck = await repo.put(THREAD, parse_deck(_deck()))

    board = await (await client.get("/console/api/board", headers=AUTH)).json()

    assert board["reviews"] == [
        {
            "id": deck.id,
            "thread_id": str(THREAD),
            "title": "Settings screen after the redesign",
            "count": 3,
            "created_at": deck.created_at,
        }
    ]


async def test_reading_a_deck_needs_a_sign_in(console, repo) -> None:
    client, _ = console
    deck = await repo.put(THREAD, parse_deck(_deck()))

    assert (await client.get(f"/console/api/reviews/{deck.id}")).status == 401
    resp = await client.get(f"/console/api/reviews/{deck.id}", headers=AUTH)
    assert [c["id"] for c in (await resp.json())["deck"]["cards"]] == ["header", "copy", "page"]


async def test_sending_the_answers_resumes_the_thread_that_asked(console, repo) -> None:
    client, server = console
    deck = await repo.put(THREAD, parse_deck(_deck()))
    answers = {
        "answers": [
            {"card_id": "header", "verdict": "approve"},
            {"card_id": "copy", "verdict": "reject", "reasons": ["wording"], "comment": "保存"},
        ],
        "instructions": "Check the dark theme too",
    }

    resp = await _submit(client, deck.id, answers)

    assert resp.status == 202
    server._deliver.assert_awaited_once()
    item_id, text, who = server._deliver.await_args.args
    assert item_id == f"t{THREAD}"
    assert who == "token"  # the signed-in identity, never the browser's word
    assert server._deliver.await_args.kwargs == {"metered": True}
    result = json.loads(re.search(r"```json\n(.*)\n```", text, re.S).group(1))
    assert result["counts"] == {"approve": 1, "reject": 1, "instruct": 0, "unreviewed": 1}
    assert result["answers"][1]["comment"] == "保存"
    assert result["instructions"] == "Check the dark theme too"
    stored = await repo.get(deck.id)
    assert stored.state == STATE_SUBMITTED
    assert stored.result == result


async def test_a_deck_is_answered_once(console, repo) -> None:
    client, server = console
    deck = await repo.put(THREAD, parse_deck(_deck()))
    body = {"answers": [{"card_id": "header", "verdict": "approve"}]}

    assert (await _submit(client, deck.id, body)).status == 202
    assert (await _submit(client, deck.id, body)).status == 409
    assert server._deliver.await_count == 1


async def test_a_refused_submission_keeps_the_deck_open(console, repo) -> None:
    client, server = console
    deck = await repo.put(THREAD, parse_deck(_deck()))

    resp = await _submit(client, deck.id, {"answers": [{"card_id": "header", "verdict": "reject"}]})

    assert resp.status == 400
    assert "needs a reason or a comment" in " ".join((await resp.json())["problems"])
    server._deliver.assert_not_awaited()
    assert (await repo.get(deck.id)).state == STATE_OPEN


async def test_a_result_the_thread_did_not_get_leaves_the_deck_answerable(console, repo) -> None:
    client, server = console
    server._deliver.return_value = web.json_response({"error": "unknown item"}, status=404)
    deck = await repo.put(THREAD, parse_deck(_deck()))

    resp = await _submit(
        client, deck.id, {"answers": [{"card_id": "header", "verdict": "approve"}]}
    )

    assert resp.status == 404
    assert (await repo.get(deck.id)).state == STATE_OPEN


async def test_a_submission_needs_the_console_header(console, repo) -> None:
    client, _ = console
    deck = await repo.put(THREAD, parse_deck(_deck()))
    resp = await client.post(
        f"/console/api/reviews/{deck.id}/submit",
        json={"answers": [{"card_id": "header", "verdict": "approve"}]},
        headers=AUTH,
    )

    assert resp.status == 403


async def _stored_review_file(repo, data: bytes, mime: str, name: str) -> str:
    async def chunks():
        yield data

    stored = await repo.files.save("decks", chunks(), mime, name)
    token = stored.url.split("/")[-2]
    return f"/console/api/reviews/files/{token}/{stored.name}"


async def test_an_uploaded_image_is_served_inert_to_a_signed_in_person(console, repo) -> None:
    client, _ = console
    path = await _stored_review_file(repo, PNG, "image/png", "shot.png")
    assert (await client.get(path)).status == 401
    resp = await client.get(path, headers=AUTH)
    assert resp.status == 200
    assert resp.headers["Content-Type"] == "image/png"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in resp.headers["Content-Security-Policy"]
    assert resp.headers["Cache-Control"] == "private, max-age=300"
    # The page download option does not apply to review images.
    requested = await client.get(path + "?download=1", headers=AUTH)
    assert requested.headers["Content-Disposition"] == "inline; filename*=UTF-8''shot.png"
    assert await requested.read() == PNG
    missing = path.removesuffix("shot.png") + "x.png"
    assert (await client.get(missing, headers=AUTH)).status == 404


async def test_review_files_only_serve_images_even_if_storage_contains_video(console, repo) -> None:
    client, _ = console
    path = await _stored_review_file(repo, MP4, "video/mp4", "clip.mp4")
    resp = await client.get(path, headers=AUTH)
    assert resp.status == 404
    assert await resp.json() == {"error": "unknown file"}


async def test_the_person_withdraws_a_deck_without_resuming_the_thread(console, repo) -> None:
    client, server = console
    deck = await repo.put(THREAD, parse_deck(_deck()))
    url = f"/console/api/reviews/{deck.id}/withdraw"

    assert (await client.post(url, json={}, headers=AUTH)).status == 403
    resp = await client.post(url, json={}, headers=WRITE)

    assert (await resp.json()) == {"withdrawn": True}
    assert (await repo.get(deck.id)).state == STATE_WITHDRAWN
    server._deliver.assert_not_awaited()
    board = await (await client.get("/console/api/board", headers=AUTH)).json()
    assert board["reviews"] == []


async def test_an_answered_deck_cannot_be_withdrawn(console, repo) -> None:
    client, _ = console
    deck = await repo.put(THREAD, parse_deck(_deck()))
    await repo.claim_submission(deck.id, {"ok": 1}, "owner")

    resp = await client.post(f"/console/api/reviews/{deck.id}/withdraw", json={}, headers=WRITE)

    assert resp.status == 409
    assert (await repo.get(deck.id)).state == STATE_SUBMITTED


async def test_an_open_deck_counts_against_automatic_completion(repo) -> None:
    from types import SimpleNamespace

    from claude_discord.ext.auto_complete_api import ApiCompletionHost

    host = ApiCompletionHost(SimpleNamespace(decision_repo=None, review_repo=repo))
    deck = await repo.put(THREAD, parse_deck(_deck()))
    await repo.put(THREAD + 1, parse_deck(_deck()))

    assert await host.open_requests(THREAD) == 1
    await repo.withdraw(THREAD, deck.id)
    assert await host.open_requests(THREAD) == 0


async def test_done_closes_the_threads_open_decks(console, repo) -> None:
    _, server = console
    deck = await repo.put(THREAD, parse_deck(_deck()))

    await server._close_finished_cards(f"t{THREAD}")

    assert (await repo.get(deck.id)).state == STATE_WITHDRAWN
