"""Placement backfill: older unplaced threads are asked about once (console/placement.py)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from claude_discord.console import placement as pl

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
KINDS = {
    "biz": "context",
    "biz/clients": "project",
    "biz/shop": "project",
    "home": "context",
    "dev/relay": "project",
}
INDEX = [(p, f"about {p}") for p in KINDS]


def item(item_id: str, **kw) -> dict:
    base = {
        "id": item_id,
        "thread_id": item_id,
        "title": f"thread {item_id}",
        "status": "idle",
        "bucket": "idle",
        "last_activity_at": "2026-12-03T10:00:00Z",
        "created_at": "2026-12-01T10:00:00Z",
        "tags": [],
        "workspace_path": None,
        "workspace_source": None,
    }
    return {**base, **kw}


def test_only_threads_nobody_placed_are_asked_about() -> None:
    def asked(**kw) -> bool:
        return pl.needs_placement(item("x", **kw), KINDS, NOW)

    assert asked()  # nothing bound
    assert asked(workspace_path="biz", workspace_source="inferred")  # a context with projects
    assert asked(workspace_path="gone/away", workspace_source="heuristic")  # a stale binding
    assert not asked(workspace_path="home", workspace_source="inferred")  # no project inside
    assert not asked(workspace_path="biz/clients", workspace_source="inferred")  # a project
    assert not asked(workspace_path="biz", workspace_source="recorded")  # the session wrote it
    assert not asked(workspace_source="pinned")  # a person's "no Workspace"
    assert not asked(workspace_path="biz", workspace_source="pinned")
    assert not asked(tags=["goal:g123"])  # a person's goal choice
    assert not asked(tags=["goal:none"])
    assert not asked(archived=True)
    assert not asked(status="running")
    # Finished threads only within the window the Goals view looks at.
    assert asked(bucket="done", status="done", last_activity_at="2026-11-25T00:00:00Z")
    assert not asked(bucket="done", status="done", last_activity_at="2026-11-01T00:00:00Z")


def test_the_prompt_lists_the_context_projects_first() -> None:
    prompt = pl.build_prompt(
        title="Quote for the shop",
        messages=[("user", "make the quote"), ("agent", "done")],
        workspace=INDEX,
        context="biz",
        first=pl.projects_under("biz", KINDS),
    )
    assert "filed under the context biz" in prompt
    entries = prompt.split("Workspace entries")[1]
    assert entries.index("biz/clients") < entries.index("biz/shop") < entries.index("home")
    assert entries.index("biz/shop") < entries.index("- biz —")
    assert "It is not filed yet." in pl.build_prompt(title="t", messages=[], workspace=INDEX)


def test_parse_answer() -> None:
    assert pl.parse_answer('x {"workspace": "biz/shop", "workspace_confidence": 0.9} y') == (
        "biz/shop",
        0.9,
    )
    assert pl.parse_answer('{"workspace": null, "workspace_confidence": 0}') == (None, 0.0)
    assert pl.parse_answer('{"priority": 1}') is None
    assert pl.parse_answer("no json") is None


class Fake:
    def __init__(self, answers: dict[str, str | None]) -> None:
        self.answers = answers
        self.asked: list[str] = []
        self.bound: list[tuple[str, str]] = []

    async def ask(self, prompt: str) -> str | None:
        for title, answer in self.answers.items():
            if f"Conversation title: {title}\n" in prompt:
                self.asked.append(title)
                return answer
        raise AssertionError("unexpected prompt")

    async def read(self, it: dict) -> list[tuple[str, str]]:
        return [("user", it["title"])]

    async def index(self) -> list[tuple[str, str]]:
        return INDEX

    async def kinds(self) -> dict[str, str]:
        return KINDS

    async def bind(self, it: dict, path: str) -> None:
        self.bound.append((it["id"], path))


def backfill(repo: pl.BackfillRepository, fake: Fake, **kw) -> pl.PlacementBackfill:
    return pl.PlacementBackfill(
        repo,
        ask=fake.ask,
        read_messages=fake.read,
        workspace_index=fake.index,
        workspace_kinds=fake.kinds,
        bind=fake.bind,
        model="haiku",
        **kw,
    )


@pytest.fixture
async def repo(tmp_path) -> pl.BackfillRepository:
    r = pl.BackfillRepository(str(tmp_path / "sessions.db"))
    await r.init_db()
    return r


def answer(path: str | None, confidence: float) -> str:
    return json.dumps({"workspace": path, "workspace_confidence": confidence})


async def test_sure_answers_bind_and_every_thread_is_asked_once(repo) -> None:
    fake = Fake(
        {
            "thread a": answer("dev/relay", 0.9),  # unbound → any entry
            "thread b": answer("biz/shop", 0.8),  # context → one of its projects
            "thread c": answer("home", 0.95),  # context → another context: kept
            "thread d": answer("biz/clients", 0.5),  # not sure enough
            "thread e": answer("nowhere/else", 0.99),  # not an entry
        }
    )
    items = [
        item("a"),
        item("b", workspace_path="biz", workspace_source="inferred"),
        item("c", workspace_path="biz", workspace_source="heuristic"),
        item("d"),
        item("e"),
    ]
    runner = backfill(repo, fake, per_pass=10)
    assert await runner.run_once(items, NOW) == 2
    assert fake.bound == [("a", "dev/relay"), ("b", "biz/shop")]
    marks = await repo.all()
    assert {k: (m.answer, m.bound) for k, m in marks.items()} == {
        "a": ("dev/relay", True),
        "b": ("biz/shop", True),
        "c": ("home", False),
        "d": ("biz/clients", False),
        "e": ("nowhere/else", False),
    }
    # The mark keeps them from being asked again until the thread or its binding changes.
    fake.asked.clear()
    assert await runner.run_once(items, NOW) == 0
    assert fake.asked == []
    items[3] = item("d", last_activity_at="2026-12-03T11:00:00Z")
    await runner.run_once(items, NOW)
    assert fake.asked == ["thread d"]


async def test_a_pass_is_small_and_open_threads_go_first(repo) -> None:
    fake = Fake({f"thread {n}": answer(None, 0) for n in "abcd"})
    items = [
        item("a", bucket="done", status="done", last_activity_at="2026-12-03T11:00:00Z"),
        item("b", last_activity_at="2026-12-01T00:00:00Z"),
        item("c", last_activity_at="2026-12-02T00:00:00Z"),
        item("d", bucket="done", status="done", last_activity_at="2026-12-02T00:00:00Z"),
    ]
    runner = backfill(repo, fake, per_pass=3)
    await runner.run_once(items, NOW)
    assert fake.asked == ["thread c", "thread b", "thread a"]


async def test_a_failed_answer_is_retried_later_not_every_pass(repo) -> None:
    fake = Fake({"thread a": "not json"})
    runner = backfill(repo, fake)
    await runner.run_once([item("a")], NOW)
    await runner.run_once([item("a")], NOW)
    assert fake.asked == ["thread a"]
    assert await repo.all() == {}


def test_the_backfill_can_be_turned_off(monkeypatch) -> None:
    assert pl.enabled()
    monkeypatch.setenv(pl.ENABLE_ENV, "0")
    assert not pl.enabled()
