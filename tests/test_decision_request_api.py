"""Decision requests through the control plane: with a mark, and in a parent's ``asks``."""

from __future__ import annotations

from functools import partial
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer
from aiohttp.web import Application

from claude_discord.database.decision_repo import DecisionRequestRepository
from claude_discord.database.models import init_db
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.database.situation_repo import ThreadSituationRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.ext.situation_api import handle_put_situation
from claude_discord.thread_marker import DEFAULT_WAITING_MARKER
from tests.marker_helpers import editable_thread
from tests.test_decision_requests import THREAD, _good


@pytest.fixture
async def setup(api_notifications: NotificationRepository):
    bot = MagicMock()
    bot.cogs = {}
    bot.get_channel.return_value = editable_thread("Fix the build")
    decisions = DecisionRequestRepository(api_notifications.db_path)
    api = ApiServer(
        repo=api_notifications,
        bot=bot,
        default_channel_id=1,
        host="127.0.0.1",
        port=0,
        decision_repo=decisions,
    )
    bot.test_api = api
    async with TestClient(TestServer(api.app)) as client:
        yield client, decisions, bot


def _wait_on(setup, thread_ids: set[int]) -> MagicMock:
    """Give the server a waits store in which *thread_ids* have an active wait."""
    repo = MagicMock()
    repo.active_thread_ids = AsyncMock(return_value=thread_ids)
    setup[2].test_api.wait_repo = repo
    return repo


async def test_a_mark_with_a_request_keeps_it(setup) -> None:
    client, decisions, _ = setup
    resp = await client.post(f"/api/threads/{THREAD}/waiting", json=_good())
    assert resp.status == 200
    body = await resp.json()
    assert body["thread_name"].startswith(DEFAULT_WAITING_MARKER)
    (stored,) = await decisions.list_open()
    assert body["request_id"] == stored.id
    assert "warning" not in body
    assert (stored.kind, stored.origin, stored.thread_id) == ("waiting", "mark", THREAD)


async def test_a_bad_request_still_makes_a_card_and_says_what_changed(setup) -> None:
    # #1946: a refusal made agents give up on cards. The relay fills the gap instead.
    client, decisions, bot = setup
    resp = await client.post(f"/api/threads/{THREAD}/waiting", json=_good(title=""))
    assert resp.status == 200
    body = await resp.json()
    assert any("title" in w for w in body["warnings"])
    bot.get_channel.return_value.edit.assert_called()
    (stored,) = await decisions.list_open()
    assert stored.title  # filled from detail.ask


@pytest.mark.parametrize(
    "raw",
    [
        "{not json",
        '{"title": "請求書を送るか",\n "context": "改行が\n入った文字列",}',
        "[1, 2, 3]",
        '"ただの文字列で質問を書いた"',
        "null",
        '{"title": 5, "options": "A / B", "detail": ["x"]}',
    ],
)
async def test_any_body_on_a_question_mark_makes_a_card(setup, raw) -> None:
    client, decisions, _ = setup
    resp = await client.post(
        f"/api/threads/{THREAD}/waiting",
        data=raw,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status == 200
    body = await resp.json()
    assert body.get("request_id"), body
    assert len(await decisions.list_open()) == 1


async def test_a_bare_mark_on_a_thread_without_cards_gets_a_built_card(setup) -> None:
    client, decisions, _ = setup
    resp = await client.post(f"/api/threads/{THREAD}/waiting")
    assert resp.status == 200
    body = await resp.json()
    (stored,) = await decisions.list_open()
    assert body["request_id"] == stored.id
    assert "built" in body["warning"]
    assert stored.as_dict()["card"]["type"] == "input"


async def test_a_bare_question_mark_while_a_wait_runs_asks_the_person_nothing(setup) -> None:
    client, decisions, bot = setup
    _wait_on(setup, {THREAD})
    resp = await client.post(f"/api/threads/{THREAD}/waiting")
    assert resp.status == 200
    body = await resp.json()
    assert body["status"] == "skipped"
    assert "wait" in body["warning"]
    assert await decisions.list_open() == []
    bot.get_channel.return_value.edit.assert_not_called()


async def test_a_request_in_the_body_makes_a_card_even_while_a_wait_runs(setup) -> None:
    client, decisions, _ = setup
    _wait_on(setup, {THREAD})
    body = await (await client.post(f"/api/threads/{THREAD}/waiting", json=_good())).json()
    assert body["status"] == "marked"
    assert len(await decisions.list_open()) == 1


@pytest.mark.parametrize(
    ("path", "waiting"), [("waiting", {THREAD + 1}), ("action", {THREAD}), ("review", {THREAD})]
)
async def test_other_bare_marks_still_get_a_built_card(setup, path, waiting) -> None:
    client, decisions, _ = setup
    _wait_on(setup, waiting)
    body = await (await client.post(f"/api/threads/{THREAD}/{path}")).json()
    assert body["status"] == "marked"
    assert len(await decisions.list_open()) == 1


async def test_unreadable_waits_keep_the_built_card(setup) -> None:
    client, decisions, _ = setup
    _wait_on(setup, set()).active_thread_ids.side_effect = RuntimeError("locked")
    body = await (await client.post(f"/api/threads/{THREAD}/waiting")).json()
    assert body["status"] == "marked"
    assert len(await decisions.list_open()) == 1


async def test_a_bare_mark_still_works_and_leaves_the_cards_open(setup) -> None:
    client, decisions, bot = setup
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good())
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good(key="second"))
    bot.get_channel.return_value = editable_thread(f"{DEFAULT_WAITING_MARKER} Fix the build")
    resp = await client.post(f"/api/threads/{THREAD}/action")
    assert resp.status == 200
    body = await resp.json()
    assert "request_id" not in body
    # The agent learns that this mark made no card (#1871).
    assert "No new card was created" in body["warning"]
    # A bare mark is about something else (#1434): both cards stay.
    assert sorted(r.key for r in await decisions.list_open()) == ["", "second"]


async def test_the_agent_closes_one_card_by_key(setup) -> None:
    client, decisions, _ = setup
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good())
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good(key="buy-or-build"))
    resp = await client.delete(f"/api/threads/{THREAD}/decisions/buy-or-build?reason=decided")
    assert (await resp.json())["closed"] == 1
    assert [r.key for r in await decisions.list_open()] == [""]
    resp = await client.delete(f"/api/threads/{THREAD}/decisions/_")
    assert (await resp.json())["closed"] == 1, "_ names the card sent without a key"
    assert await decisions.list_open() == []
    again = await client.delete(f"/api/threads/{THREAD}/decisions/buy-or-build")
    assert again.status == 200 and (await again.json())["status"] == "not open"


async def test_the_same_key_replaces_the_card(setup) -> None:
    client, decisions, _ = setup
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good(key="k"))
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good(key="k"))
    assert len(await decisions.list_open()) == 1


async def test_finishing_the_thread_closes_every_request_aimed_at_it(setup) -> None:
    client, decisions, _ = setup
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good())
    await client.post(f"/api/threads/{THREAD}/waiting", json=_good(key="own"))
    assert len(await decisions.list_open()) == 2
    resp = await client.post(f"/api/threads/{THREAD}/candidate")
    assert resp.status == 200
    assert await decisions.list_open() == []


async def test_a_request_on_a_finishing_mark_is_ignored_with_a_warning(setup) -> None:
    client, decisions, _ = setup
    resp = await client.post(f"/api/threads/{THREAD}/candidate", json=_good())
    assert resp.status == 200
    assert any("ignored" in w for w in (await resp.json())["warnings"])
    assert await decisions.list_open() == []


async def test_a_review_needs_only_one_answer(setup) -> None:
    client, decisions, _ = setup
    body = _good(options=[{"label": "OK で出す", "effect": "このまま公開する"}])
    resp = await client.post(f"/api/threads/{THREAD}/review", json=body)
    assert resp.status == 200
    (stored,) = await decisions.list_open()
    assert stored.kind == "review"


# -- situation: asks stays plain text; requests ride on markers ---------------


async def test_a_request_written_into_asks_is_pointed_at_the_markers(tmp_path) -> None:
    path = str(tmp_path / "s.db")
    await init_db(path)
    situations = ThreadSituationRepository(path)
    app = Application()
    app.router.add_put(
        "/api/threads/{thread_id}/situation",
        partial(handle_put_situation, repo=situations),
    )
    async with TestClient(TestServer(app)) as client:
        url = f"/api/threads/{THREAD}/situation"
        resp = await client.put(url, json={"asks": [_good()]})
        assert resp.status == 400
        assert "/waiting" in (await resp.json())["error"]
        # Plain strings keep working for the agents that still write them.
        assert (await client.put(url, json={"asks": ["older plain ask"]})).status == 200


# -- repairs, queued files and refusal logs (#1909) ---------------------------


async def test_a_slightly_long_request_is_repaired_and_the_agent_told(setup) -> None:
    client, decisions, _ = setup
    resp = await client.post(f"/api/threads/{THREAD}/waiting", json=_good(context="あ" * 150))
    assert resp.status == 200
    body = await resp.json()
    assert len(body["warnings"]) == 1 and "context" in body["warnings"][0]
    (stored,) = await decisions.list_open()
    assert len(stored.context) == 140
    # The full text went nowhere else: the agent's detail is kept as sent.
    assert stored.detail["about"] == _good()["detail"]["about"]


async def test_a_coercion_is_logged_with_codes_and_never_the_text(setup, caplog) -> None:
    client, _, _ = setup
    caplog.set_level("INFO", logger="claude_discord.ext.decision_api")
    secret = "社外秘の案件名"
    resp = await client.post(
        f"/api/threads/{THREAD}/waiting", json=_good(title="", context=secret * 40)
    )
    assert resp.status == 200
    (line,) = [r.getMessage() for r in caplog.records if "coerced" in r.getMessage()]
    assert f"thread={THREAD}" in line and "title:missing" in line and "context:too_long" in line
    assert secret not in line


async def test_a_review_of_a_queued_file_is_accepted(
    tmp_path, api_notifications: NotificationRepository
) -> None:
    bot = MagicMock()
    bot.cogs = {}
    bot.get_channel.return_value = editable_thread("Draft the slides")
    sessions = MagicMock()
    sessions.get = AsyncMock(return_value=MagicMock(working_dir=str(tmp_path)))
    decisions = DecisionRequestRepository(api_notifications.db_path)
    api = ApiServer(
        repo=api_notifications,
        bot=bot,
        default_channel_id=1,
        host="127.0.0.1",
        port=0,
        decision_repo=decisions,
        session_repo=sessions,
    )
    review = _good()
    review["detail"]["materials"] = "添付のスライドを見てください"
    async with TestClient(TestServer(api.app)) as client:
        pointed = await client.post(f"/api/threads/{THREAD}/review", json=review)
        assert pointed.status == 200
        assert any("nothing to look at" in w for w in (await pointed.json())["warnings"])
        (tmp_path / f".ccdb-attachments-{THREAD}").write_text("/tmp/out/deck.pdf\n")
        accepted = await client.post(f"/api/threads/{THREAD}/review", json=review)
        assert accepted.status == 200
    assert len(await decisions.list_open()) == 1
