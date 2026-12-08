"""Video ideas: the triage call says whether a thread would make a video, shown as a tag."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.triage import (
    MAX_VIDEO_POINTS,
    VIDEO_TAG,
    TriageRepository,
    TriageResult,
    apply_triage,
    build_prompt,
    parse_reply,
)
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.console.workspace import Workspace

NOW = datetime(2026, 10, 12, 3, 0, tzinfo=UTC)
TOKEN = "v" * 40
IDEA = TriageResult(
    2,
    None,
    "",
    "",
    video=True,
    video_title="Copilot の既定が変わった",
    video_points=("何が変わったか", "影響する人", "設定の戻し方"),
)


def _item(item_id: str = "t1", **over):
    base = {
        "id": item_id,
        "title": "Investigate the change",
        "status": "idle",
        "bucket": "idle",
        "priority": 2,
        "due_at": None,
        "last_activity_at": "2026-10-12T02:00:00Z",
        "thread_id": "1",
        "tags": [],
    }
    return {**base, **over}


@pytest.fixture
async def repo(tmp_path) -> TriageRepository:
    r = TriageRepository(str(tmp_path / "sessions.db"))
    await r.init_db()
    return r


# -- the prompt and the answer ----------------------------------------------


def test_the_prompt_asks_for_a_video_and_rules_out_confidential_material() -> None:
    prompt = build_prompt(title="t", status="idle", messages=[("person", "hi")], now=NOW)
    for field in ('"video"', '"video_title"', '"video_points"'):
        assert field in prompt
    lowered = prompt.lower()
    for excluded in ("confidential", "customer", "employer", "family", "health"):
        assert excluded in lowered
    assert "when in doubt, false" in lowered


def test_a_yes_keeps_a_title_and_at_most_four_points() -> None:
    raw = (
        '{"priority": 2, "video": true, "video_title": "  Copilot  changed ",'
        ' "video_points": ["a", " ", 3, "b", "c", "d", "e"]}'
    )
    result = parse_reply(raw, now=NOW)
    assert result is not None
    assert (result.video, result.video_title) == (True, "Copilot changed")
    assert result.video_points == ("a", "b", "c", "d")
    assert len(result.video_points) == MAX_VIDEO_POINTS


@pytest.mark.parametrize(
    "fields",
    [
        '"video": false, "video_title": "x", "video_points": ["a"]',
        '"video": true, "video_title": "", "video_points": ["a"]',
    ],
)
def test_a_no_or_a_yes_without_a_title_is_no_idea(fields: str) -> None:
    result = parse_reply(f'{{"priority": 2, {fields}}}', now=NOW)
    assert result is not None
    assert (result.video, result.video_title, result.video_points) == (False, "", ())


def test_an_answer_without_the_video_field_says_nothing() -> None:
    result = parse_reply('{"priority": 2, "video": "yes"}', now=NOW)
    assert result is not None and result.video is None


# -- storage and the board ---------------------------------------------------


async def test_a_saved_idea_shows_as_the_tag_with_its_notes(repo) -> None:
    await repo.save("t1", IDEA, basis="b", model="haiku")
    [item] = apply_triage([_item(tags=["ops"])], await repo.all(), now=NOW)
    assert item["tags"] == ["ops", VIDEO_TAG]
    assert item["tags_by_ai"] == [VIDEO_TAG]
    assert item["video_idea"] == {
        "title": "Copilot の既定が変わった",
        "points": ["何が変わったか", "影響する人", "設定の戻し方"],
        "tag_by": "ai",
    }


async def test_no_idea_adds_no_tag(repo) -> None:
    await repo.save("t1", TriageResult(2, None, "", "", video=False), basis="b", model="haiku")
    [item] = apply_triage([_item()], await repo.all(), now=NOW)
    assert item["tags"] == [] and "video_idea" not in item and "tags_by_ai" not in item


async def test_a_tag_a_person_set_is_theirs_and_keeps_the_notes(repo) -> None:
    await repo.save("t1", IDEA, basis="b", model="haiku")
    [item] = apply_triage([_item(tags=[VIDEO_TAG])], await repo.all(), now=NOW)
    assert item["tags"] == [VIDEO_TAG] and "tags_by_ai" not in item
    assert item["video_idea"]["tag_by"] == "you"


async def test_a_pinned_idea_is_not_shown_again_even_after_a_new_yes(repo) -> None:
    await repo.save("t1", IDEA, basis="b", model="haiku")
    await repo.pin("t1", video=True)
    await repo.save("t1", IDEA, basis="b2", model="haiku")
    row = (await repo.all())["t1"]
    assert row.pinned_video and row.video_idea
    [item] = apply_triage([_item()], await repo.all(), now=NOW)
    assert VIDEO_TAG not in item["tags"] and "video_idea" not in item


async def test_pinning_the_video_keeps_the_other_pins(repo) -> None:
    await repo.pin("t1", priority=True)
    await repo.pin("t1", video=True)
    row = await repo.get("t1")
    assert row is not None and row.pinned_priority and row.pinned_video
    assert await repo.get("missing") is None


# -- the Console API -----------------------------------------------------------


def _console(db: str, work: WorkItemRepository, triage: TriageRepository) -> ConsoleServer:
    api = MagicMock()
    api.default_channel_id = None
    api.lineage_repo = None
    api.session_repo = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    console = ConsoleServer(
        api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0, triage=triage
    )
    console.workspace = Workspace(None)
    return console


async def test_removing_the_tag_in_the_console_pins_it_off(tmp_path) -> None:
    db = str(tmp_path / "sessions.db")
    work = WorkItemRepository(db)
    await work.init_db()
    triage = TriageRepository(db)
    await triage.init_db()
    auth = {"Authorization": f"Bearer {TOKEN}"}
    write = {**auth, "X-Console-Request": "1"}
    async with TestClient(TestServer(_console(db, work, triage).app)) as client:
        created = await client.post("/console/api/items", json={"title": "Idea"}, headers=write)
        item_id = (await created.json())["item"]["id"]
        other = await client.post("/console/api/items", json={"title": "Plain"}, headers=write)
        other_id = (await other.json())["item"]["id"]
        await triage.save(item_id, IDEA, basis="b", model="haiku")

        board = await (await client.get("/console/api/board", headers=auth)).json()
        shown = {i["id"]: i for i in board["items"]}
        assert VIDEO_TAG in shown[item_id]["tags"]
        assert shown[item_id]["video_idea"]["title"] == "Copilot の既定が変わった"

        # The drawer sends the tags it shows, minus the one the person deleted.
        await client.patch(f"/console/api/items/{item_id}", json={"tags": ["ops"]}, headers=write)
        # Editing tags on an item that was never an idea pins nothing.
        await client.patch(f"/console/api/items/{other_id}", json={"tags": ["x"]}, headers=write)
        await triage.save(item_id, IDEA, basis="b2", model="haiku")

        board = await (await client.get("/console/api/board", headers=auth)).json()
        shown = {i["id"]: i for i in board["items"]}
        assert shown[item_id]["tags"] == ["ops"]
        assert "video_idea" not in shown[item_id]
        assert (await triage.get(item_id)).pinned_video
        assert await triage.get(other_id) is None
