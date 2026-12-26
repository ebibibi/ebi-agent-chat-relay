"""One press has the AI read many threads, close the finished ones and name what is left (#2515)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from claude_discord.auto_close import (
    KIND_TIDY,
    AutoClosePolicy,
    CloseFacts,
    CloseVerdict,
    Closure,
)
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.console_state import ConsoleStateRepository
from claude_discord.console.server import ConsoleServer
from claude_discord.console.tidy import (
    ATTENTION,
    BLOCKED,
    CLOSED,
    FINISHED,
    INTERRUPTED,
    PENDING,
    STOPPED,
    UNSURE,
    ThreadTidy,
    TidyBusyError,
    TidyError,
    build_prompt,
    children_first,
    closing_messages,
    newer_namesakes,
    parse_review,
)
from tests.console_http import auth_repositories, console_api, console_http

OVER = '{"verdict": "finished", "reason": "answered", "left": "", "next": ""}'
LEFT = '{"verdict": "attention", "reason": "asked", "left": "a choice", "next": "choose"}'


def item(number: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": f"t{number}",
        "thread_id": str(number),
        "title": f"Thread {number}",
        "bucket": "idle",
        "parent_id": None,
        "last_activity_at": "2026-12-20T00:00:00Z",
        **extra,
    }


class World:
    """A board, a model and a closer that behaves like the real one where it matters."""

    def __init__(self, *items: dict[str, Any], answers: dict[str, str | None] | None = None):
        self.items = {i["id"]: i for i in items}
        self.answers = answers or {}
        self.facts_of: dict[int, CloseFacts] = {}
        self.vault: dict[int, str] = {}
        self.closed: list[int] = []
        self.closures: list[Closure] = []
        self.prompts: list[str] = []
        self.on_ask: Any = None
        self.texts: dict[str, list[tuple[str, str]]] = {}

    async def board(self) -> list[dict[str, Any]]:
        return [dict(i) for i in self.items.values()]

    async def read(self, item: dict[str, Any]) -> list[tuple[str, str]]:
        return self.texts.get(item["id"], [("person", "do it"), ("agent", f"done {item['id']}")])

    async def ask(self, prompt: str) -> str | None:
        self.prompts.append(prompt)
        name = next(i for i in self.items if f"Thread title: {self.items[i]['title']}\n" in prompt)
        if self.on_ask is not None:
            await self.on_ask(name)
        return self.answers.get(name, OVER)

    async def facts(self, thread_id: int) -> CloseFacts:
        children = tuple(
            int(i["thread_id"])
            for i in self.items.values()
            if i["parent_id"] == f"t{thread_id}" and i["bucket"] not in ("done", "candidate")
        )
        return self.facts_of.get(thread_id, CloseFacts(False, False, 0, 0, children))

    async def close(self, thread_id: int, closure: Closure) -> CloseVerdict:
        if reason := self.vault.get(thread_id):
            return CloseVerdict("on", False, False, (reason,))
        self.closed.append(thread_id)
        self.closures.append(closure)
        self.items[f"t{thread_id}"]["bucket"] = "done"
        return CloseVerdict("on", True, True, ())

    def tidy(self, repo: ConsoleStateRepository | None = None) -> ThreadTidy:
        tidy = ThreadTidy(repo, board=self.board, read_messages=self.read, closer=self)
        tidy.ask = self.ask
        return tidy

    async def run(self, *ids: str, **kwargs: Any) -> dict[str, dict[str, Any]]:
        tidy = self.tidy()
        run = await tidy.start(list(ids or self.items), **kwargs)
        assert tidy._task is not None
        await tidy._task
        assert run["state"] == FINISHED
        return {row["id"]: row for row in run["threads"]}


class TestReview:
    def test_only_a_clean_finished_closes(self) -> None:
        assert parse_review(OVER).verdict == CLOSED
        assert parse_review(LEFT).verdict == ATTENTION

    def test_finished_with_something_left_is_attention(self) -> None:
        raw = '{"verdict": "finished", "reason": "ok", "left": "send the invoice", "next": ""}'
        assert parse_review(raw).verdict == ATTENTION

    @pytest.mark.parametrize(
        "raw", [None, "", "finished", "{}", '{"verdict": "finished"}', '{"verdict": true}', "[1]"]
    )
    def test_unusable_answers_are_unsure(self, raw: str | None) -> None:
        assert parse_review(raw).verdict == UNSURE

    def test_the_end_of_a_long_last_message_is_kept(self) -> None:
        text = closing_messages([("person", "go"), ("agent", "x" * 9000 + "Shall I merge it?")])
        assert text.endswith("Shall I merge it?")
        assert "characters left out" in text

    def test_repeated_notices_are_counted_without_their_dates(self) -> None:
        old = item(1, title="News 2026-12-17")
        board = [
            old,
            item(2, title="News 2026-12-18", last_activity_at="2026-12-21T00:00:00Z"),
            item(3, title="News 2026-12-16", last_activity_at="2026-12-19T00:00:00Z"),
            item(4, title="Other 2026-12-18", last_activity_at="2026-12-21T00:00:00Z"),
        ]
        assert newer_namesakes(old, board) == 1

    def test_the_prompt_survives_braces_and_names_the_language(self) -> None:
        prompt = build_prompt(item(1), [("agent", '{"a": {x}}')], now="now", lang="ja")
        assert '{"a": {x}}' in prompt
        assert "in Japanese" in prompt

    def test_children_come_first_and_a_cycle_ends(self) -> None:
        rows = [item(1), item(2, parent_id="t1"), item(3, parent_id="t2")]
        assert children_first(rows) == ["t3", "t2", "t1"]
        loop = [item(1, parent_id="t2"), item(2, parent_id="t1")]
        assert sorted(children_first(loop)) == ["t1", "t2"]


class TestRun:
    async def test_a_talk_about_the_goals_is_never_read_or_closed(self) -> None:
        world = World(item(1), item(2, tags=["goal-session", "goal:none"]))
        rows = await world.run("t1", "t2")
        assert list(rows) == ["t1"]
        assert world.closed == [1]

    async def test_closes_the_finished_and_names_what_is_left(self) -> None:
        world = World(
            item(1), item(2, bucket="candidate"), item(3), answers={"t2": LEFT, "t3": "no idea"}
        )
        rows = await world.run()
        assert world.closed == [1]
        assert world.closures[0] == Closure(kind=KIND_TIDY, reason="answered")
        assert rows["t1"]["outcome"] == CLOSED
        assert (rows["t2"]["outcome"], rows["t2"]["left"], rows["t2"]["next"]) == (
            ATTENTION,
            "a choice",
            "choose",
        )
        assert rows["t3"]["outcome"] == UNSURE

    async def test_other_lists_and_unlisted_threads_are_left_alone(self) -> None:
        world = World(item(1), item(2, bucket="me"), item(3, bucket="done"), item(4))
        rows = await world.run("t1", "t2", "t3", "missing")
        assert set(rows) == {"t1"}
        assert world.closed == [1]

    @pytest.mark.parametrize(
        ("facts", "code"),
        [
            (CloseFacts(True, False, 0, 0), "running"),
            (CloseFacts(False, True, 0, 0), "reply_draft"),
            (CloseFacts(False, False, 1, 0), "wait"),
            (CloseFacts(False, False, 0, 1), "decision"),
            (CloseFacts(False, False, 0, 0, (9,)), "children"),
        ],
    )
    async def test_measured_facts_block_without_asking_the_model(
        self, facts: CloseFacts, code: str
    ) -> None:
        world = World(item(1))
        world.facts_of[1] = facts
        rows = await world.run()
        assert (rows["t1"]["outcome"], rows["t1"]["code"]) == (BLOCKED, code)
        assert not world.prompts and not world.closed

    async def test_pinned_threads_stay(self) -> None:
        world = World(item(1, pinned_at="2026-12-01"))
        assert (await world.run())["t1"]["code"] == "pinned"
        assert not world.closed

    @pytest.mark.parametrize(
        "change",
        [{"last_activity_at": "2026-12-26T00:00:00Z"}, {"bucket": "me"}, {"running": True}],
    )
    async def test_a_thread_that_moved_while_it_was_read_stays(self, change: dict) -> None:
        world = World(item(1))

        async def moved(name: str) -> None:
            world.items[name].update(change)

        world.on_ask = moved
        assert (await world.run())["t1"]["outcome"] == BLOCKED
        assert not world.closed

    async def test_unsaved_notes_keep_it_open(self) -> None:
        world = World(item(1))
        world.vault[1] = "vault_dirty"
        assert (await world.run())["t1"]["code"] == "notes"

    async def test_a_parent_closes_after_its_child(self) -> None:
        world = World(item(1), item(2, parent_id="t1"))
        await world.run()
        assert world.closed == [2, 1]

    async def test_a_parent_stays_while_its_child_has_something_left(self) -> None:
        world = World(item(1), item(2, parent_id="t1"), answers={"t2": LEFT})
        assert (await world.run())["t1"]["code"] == "children"

    async def test_nothing_to_read_no_answer_and_errors_never_close(self) -> None:
        world = World(item(1), item(2), item(3), answers={"t2": None})
        world.texts["t1"] = [("agent", "  ")]

        async def fail(name: str) -> None:
            if name == "t3":
                raise RuntimeError("model crashed")

        world.on_ask = fail
        rows = await world.run()
        assert [rows[i]["code"] for i in ("t1", "t2", "t3")] == ["empty", "no_answer", "failed"]
        assert {r["outcome"] for r in rows.values()} == {UNSURE}
        assert not world.closed

    async def test_refusals(self) -> None:
        world = World(item(1), item(2, bucket="me"))
        tidy = world.tidy()
        for bad in (None, [], "t1", [1], ["t2"], ["t1"] * 501):
            with pytest.raises(TidyError):
                await tidy.start(bad)
        tidy.ask = None
        with pytest.raises(TidyError):
            await tidy.start(["t1"])

    async def test_one_run_at_a_time_and_stop_leaves_the_rest_unread(self) -> None:
        world = World(*(item(n) for n in range(1, 9)))
        gate = asyncio.Event()
        world.on_ask = lambda _name: gate.wait()
        tidy = world.tidy()
        run = await tidy.start(list(world.items))
        while len(world.prompts) < 4:
            await asyncio.sleep(0)
        with pytest.raises(TidyBusyError):
            await tidy.start(["t1"])
        tidy.request_stop()
        gate.set()
        assert tidy._task is not None
        await tidy._task
        assert run["state"] == STOPPED
        assert len(world.closed) == 4
        assert sum(r["outcome"] == PENDING for r in run["threads"]) == 4

    async def test_the_result_survives_a_restart(self, tmp_path: Path) -> None:
        repo = ConsoleStateRepository(str(tmp_path / "s.db"))
        await repo.init_db()
        world = World(item(1), item(2), answers={"t1": LEFT})
        tidy = world.tidy(repo)
        await tidy.start(["t1"])
        assert tidy._task is not None
        await tidy._task
        assert (await world.tidy(repo).current())["threads"][0]["left"] == "a choice"  # type: ignore[index]

        world.on_ask = lambda _name: asyncio.Event().wait()
        await tidy.start(["t2"])
        while len(world.prompts) < 2:
            await asyncio.sleep(0)
        # A process that dies leaves "running" behind; one that stops says so itself.
        assert (await world.tidy(repo).current())["state"] == INTERRUPTED  # type: ignore[index]
        await tidy.stop()
        assert json.loads(await repo.get_state("thread_tidy") or "")["state"] == INTERRUPTED


def test_the_press_is_the_approval_whatever_the_operator_automated() -> None:
    with patch.dict("os.environ", {"CCDB_AUTO_CLOSE": "off", "CCDB_AUTO_CLOSE_RESCUE_DAYS": "7"}):
        policy = AutoClosePolicy.for_tidy()
    assert policy.allows(KIND_TIDY) and policy.rescue_days == 7
    env = {"CCDB_AUTO_CLOSE": "on", "CCDB_AUTO_CLOSE_KINDS": "tidy,sweep"}
    assert not AutoClosePolicy.from_env(env).allows(KIND_TIDY)


async def test_routes(tmp_path: Path) -> None:
    repo, store = await auth_repositories(tmp_path)
    config = ConsoleAuthConfig(token="secret")
    console = ConsoleServer(
        console_api(), repo, ConsoleAuthenticator(config, sessions=store), port=0
    )
    world = World(item(1), answers={"t1": LEFT})
    head = {"Authorization": "Bearer secret", "X-Console-Request": "1"}
    async with console_http(console) as client:
        assert (await client.get("/console/api/tidy")).status == 401
        got = await (await client.get("/console/api/tidy", headers=head)).json()
        assert got == {"available": False, "run": None}
        console.tidy = world.tidy()
        url = "/console/api/tidy"
        assert (await client.post(url, headers=head, json={"ids": []})).status == 400
        gate = asyncio.Event()
        world.on_ask = lambda _name: gate.wait()
        started = await client.post(url, headers=head, json={"ids": ["t1"], "lang": "ja"})
        assert started.status == 202
        assert (await client.post(url, headers=head, json={"ids": ["t1"]})).status == 409
        gate.set()
        assert console.tidy._task is not None
        await console.tidy._task
        got = await (await client.get(url, headers=head)).json()
        assert got["run"]["threads"][0]["outcome"] == ATTENTION
        assert "in Japanese" in world.prompts[0]
        assert (await client.delete(url, headers=head)).status == 200
