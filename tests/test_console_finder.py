"""The AI thread finder: describe a thread, a read-only agent looks for it (#1921, #1972).

Nothing is stored and no thread is created: one agent run searches the way an ordinary
session would and answers with thread IDs. Only IDs that resolve to a real thread are
shown; a missing or failing agent falls back to the plain search; closing the dialog
cancels the run.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from claude_discord.console import finder_tool
from claude_discord.console.finder import (
    MAX_RESULTS,
    ClaudeAgent,
    ThreadFinder,
    board_rows,
    build_prompt,
    finder_agent,
    parse_answer,
    tool_command,
)
from tests.test_console_conversations import AUTH, WRITE, _start
from tests.test_console_conversations import env as conversation_env

env = conversation_env


def _item(item_id: str, title: str, thread_id: str | None = None, **extra: Any):
    return {"id": item_id, "title": title, "thread_id": thread_id, **extra}


def _hit(item_id: str, title: str, **extra: Any):
    return {"item": _item(item_id, title), "snippet": f"about {title}", **extra}


class FakeSearch:
    def __init__(self, results: list[dict[str, Any]]) -> None:
        self.results = results
        self.queries: list[str] = []

    async def __call__(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        return {"results": self.results, "partial": False}


def fake_resolve(items: list[dict[str, Any]]):
    async def resolve(refs):
        found = {}
        for ref in refs:
            for item in items:
                if ref in (item["id"], item.get("thread_id")):
                    found[ref] = item
        return found

    return resolve


class FakeAgent:
    def __init__(self, answer: str | None | Exception) -> None:
        self.answer = answer
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, prompt: str, *, workdir: str, timeout: float) -> str | None:
        board = Path(workdir, "board.jsonl").read_text(encoding="utf-8")
        self.calls.append({"prompt": prompt, "workdir": workdir, "board": board})
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


# -- reading the agent's answer ------------------------------------------------------


def test_parse_answer_takes_the_last_json_and_keeps_valid_unique_ids():
    raw = 'I looked. {"draft": 1}\n' + json.dumps(
        {
            "results": [
                {"thread_id": "1449000000000000001", "reason": " freee の 見積 "},
                {"thread_id": 1449000000000000002},
                {"item_id": "c42", "reason": "console"},
                {"thread_id": "1449000000000000001", "reason": "dup"},
                {"thread_id": "../../etc"},
                {"thread_id": "x" * 100},
                "junk",
            ]
        },
        ensure_ascii=False,
    )
    assert parse_answer(raw) == [
        ("1449000000000000001", "freee の 見積"),
        ("1449000000000000002", ""),
        ("c42", "console"),
    ]


def test_parse_answer_caps_results():
    raw = json.dumps({"results": [{"thread_id": f"14490000000000000{i:02}"} for i in range(9)]})
    assert len(parse_answer(raw) or []) == MAX_RESULTS


@pytest.mark.parametrize("raw", [None, "", "no json", '{"results": "t1"}', '{"other": []}'])
def test_parse_answer_rejects_unusable_answers(raw):
    assert parse_answer(raw) is None


def test_board_rows_are_json_lines_without_empty_fields():
    rows = board_rows([_item("t1", "freee 見積", "1", tags=[], note="n" * 500)])
    row = json.loads(rows.splitlines()[0])
    assert row["title"] == "freee 見積"
    assert "tags" not in row
    assert len(row["note"]) == 300


def test_prompt_names_the_helper_the_places_and_read_only():
    prompt = build_prompt("freee のやつ", today="2026-12-15", tool="T", places=["notes: /v"])
    assert "freee のやつ" in prompt and "T search" in prompt and "T messages" in prompt
    assert "notes: /v" in prompt and "do not try to change" in prompt


# -- the whole find --------------------------------------------------------------------


async def test_find_shows_only_threads_that_resolve():
    items = [_item("t1", "freee estimate", "1449000000000000001"), _item("c42", "console")]
    agent = FakeAgent(
        json.dumps(
            {
                "results": [
                    {"thread_id": "1449000000000000999", "reason": "invented"},
                    {"thread_id": "1449000000000000001", "reason": "先週の freee"},
                    {"item_id": "c42", "reason": "console one"},
                    {"item_id": "t1", "reason": "same thread again"},
                ]
            }
        )
    )
    finder = ThreadFinder(
        agent, FakeSearch([]), fake_resolve(items), board=_board(items), today=lambda: "TODAY"
    )
    found = await finder.find("先週の freee の見積もりのやつ")

    assert found["ai"] is True and found["notice"] is None
    assert [(r["item"]["id"], r["reason"]) for r in found["results"]] == [
        ("t1", "先週の freee"),
        ("c42", "console one"),
    ]
    call = agent.calls[0]
    assert "先週の freee の見積もりのやつ" in call["prompt"] and "TODAY" in call["prompt"]
    assert '"freee estimate"' in call["board"]
    # The scratch directory is gone afterwards.
    assert not os.path.exists(call["workdir"])


def _board(items):
    async def board():
        return items

    return board


@pytest.mark.parametrize("answer", [None, "garbage", RuntimeError("boom")])
async def test_find_falls_back_to_plain_search_when_the_agent_fails(answer):
    search = FakeSearch([_hit("t1", "freee"), _hit("a9", "deleted", archived=True)])
    found = await ThreadFinder(FakeAgent(answer), search, fake_resolve([])).find("freee 見積")
    assert found["ai"] is False and found["notice"] == "model_failed"
    assert search.queries == ["freee 見積"]
    assert [r["item"]["id"] for r in found["results"]] == ["t1"]


async def test_find_without_an_agent_is_plain_search():
    search = FakeSearch([_hit(f"t{i}", f"thread {i}") for i in range(9)])
    found = await ThreadFinder(None, search, fake_resolve([])).find("thread")
    assert found["notice"] == "model_unavailable"
    assert len(found["results"]) == MAX_RESULTS


async def test_an_empty_answer_is_an_empty_ai_result():
    found = await ThreadFinder(
        FakeAgent('{"results": []}'), FakeSearch([_hit("t1", "x")]), fake_resolve([])
    ).find("nothing")
    assert found["ai"] is True and found["results"] == []


# -- the agent process -------------------------------------------------------------------


def test_agent_argv_allows_only_reading_tools_and_the_helper():
    argv = ClaudeAgent("sh", model="sonnet", api_url="http://127.0.0.1:1").argv("PROMPT") or []
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob,Bash"
    allowed = argv[argv.index("--allowedTools") + 1 : argv.index("--permission-mode")]
    assert allowed == ["Read", "Grep", "Glob", f"Bash({tool_command()}:*)"]
    assert argv[argv.index("--permission-mode") + 1] == "default"
    assert argv[argv.index("--setting-sources") + 1] == ""
    for flag in ("--strict-mcp-config", "--no-session-persistence"):
        assert flag in argv
    assert argv[-2:] == ["--", "PROMPT"]
    assert not any("bypass" in part or "dangerously" in part for part in argv)


def test_agent_env_has_the_api_but_no_console_or_relay_secrets(monkeypatch):
    monkeypatch.setenv("CCDB_CONSOLE_TOKEN", "secret")
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "secret")
    env = ClaudeAgent("sh", model="m", api_url="http://127.0.0.1:9").env()
    assert env["CCDB_API_URL"] == "http://127.0.0.1:9"
    assert "CCDB_CONSOLE_TOKEN" not in env and "DISCORD_BOT_TOKEN" not in env


def _script(tmp_path: Path, body: str) -> str:
    path = tmp_path / "fake-claude"
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return str(path)


async def test_agent_returns_stdout_and_runs_in_the_workdir(tmp_path):
    agent = ClaudeAgent(_script(tmp_path, 'pwd; echo "$CCDB_API_URL"'), model="m", api_url="U")
    out = await agent("p", workdir=str(tmp_path), timeout=10)
    assert out is not None and str(tmp_path) in out and "U" in out


async def test_agent_failure_is_none(tmp_path):
    agent = ClaudeAgent(_script(tmp_path, "exit 3"), model="m", api_url=None)
    assert await agent("p", workdir=str(tmp_path), timeout=10) is None


async def test_agent_is_killed_with_its_children_on_timeout_and_cancel(tmp_path):
    marker = tmp_path / "child.pid"
    body = f"sleep 30 & echo $! > {marker}; wait"
    agent = ClaudeAgent(_script(tmp_path, body), model="m", api_url=None)
    assert await agent("p", workdir=str(tmp_path), timeout=0.5) is None
    await _gone(int(marker.read_text()))

    marker.unlink()
    task = asyncio.ensure_future(agent("p", workdir=str(tmp_path), timeout=30))
    for _ in range(50):
        if marker.exists() and marker.read_text().strip():
            break
        await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await _gone(int(marker.read_text()))


async def _gone(pid: int) -> None:
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"process {pid} is still running")


def test_finder_agent_follows_the_environment(tmp_path):
    api = SimpleNamespace(port=8123)
    assert finder_agent(api, {"CCDB_CONSOLE_FINDER": "0"}) is None
    assert finder_agent(api, {"CCDB_CONSOLE_FINDER_COMMAND": "no-such-cli-xyz"}) is None
    agent = finder_agent(
        api, {"CCDB_CONSOLE_FINDER_COMMAND": sys.executable, "CCDB_CONSOLE_FINDER_MODEL": "opus"}
    )
    assert agent is not None
    assert agent.env()["CCDB_API_URL"] == "http://127.0.0.1:8123"
    assert "opus" in (agent.argv("p") or [])


# -- the read-only helper ----------------------------------------------------------------


def test_helper_builds_only_the_two_get_urls():
    base = "http://127.0.0.1:1"
    url = finder_tool.build_url(base, ["search", "freee", "見積"])
    assert url is not None and url.startswith(f"{base}/api/search?q=freee+")
    assert "body=1" in url
    assert finder_tool.build_url(base, ["messages", "1449"]) == (
        f"{base}/api/threads/1449/messages?limit=30"
    )
    for bad in (
        [],
        ["search"],
        ["search", "x" * 501],
        ["messages", "../spawn"],
        ["messages", "1", "2"],
        ["spawn", "x"],
    ):
        assert finder_tool.build_url(base, bad) is None


def test_helper_refuses_a_non_local_api(monkeypatch, capsys):
    monkeypatch.setenv("CCDB_API_URL", "https://example.com")
    assert finder_tool.main(["search", "x"]) == 2


# -- the route ----------------------------------------------------------------------------


async def test_route_requires_auth_and_csrf(env):
    assert (await env.client.post("/console/api/find", json={"q": "x"})).status == 401
    assert (await env.client.post("/console/api/find", json={"q": "x"}, headers=AUTH)).status == 403
    cancel = "/console/api/find/cancel"
    assert (await env.client.post(cancel, headers=AUTH)).status == 403


@pytest.mark.parametrize("body", [{}, {"q": ""}, {"q": "  "}, {"q": "x" * 501}, {"q": 3}])
async def test_route_rejects_bad_queries(env, body):
    response = await env.client.post("/console/api/find", json=body, headers=WRITE)
    assert response.status == 400


async def test_route_finds_with_plain_search_when_no_agent_is_set(env):
    env.console.finder_agent = None
    item = await _start(env, "Quarterly freee estimate")
    response = await env.client.post("/console/api/find", json={"q": "freee"}, headers=WRITE)
    found = await response.json()
    assert found["notice"] == "model_unavailable"
    assert [r["item"]["id"] for r in found["results"]] == [item]


async def test_route_uses_the_agent_and_stores_nothing(env):
    item = await _start(env, "Quarterly freee estimate")
    before = len((await (await env.client.get("/console/api/board", headers=AUTH)).json())["items"])
    agent = FakeAgent(json.dumps({"results": [{"item_id": item, "reason": "the estimate"}]}))
    env.console.finder_agent = agent
    response = await env.client.post(
        "/console/api/find", json={"q": "that freee estimate"}, headers=WRITE
    )
    found = await response.json()
    assert found["ai"] is True
    assert [(r["item"]["id"], r["reason"]) for r in found["results"]] == [(item, "the estimate")]
    assert "Quarterly freee estimate" in agent.calls[0]["board"]
    after = len((await (await env.client.get("/console/api/board", headers=AUTH)).json())["items"])
    assert after == before


class SlowAgent:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.cancelled = False

    async def __call__(self, prompt: str, *, workdir: str, timeout: float) -> str | None:
        self.started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return None


async def test_route_cancel_stops_the_running_find(env):
    agent = SlowAgent()
    env.console.finder_agent = agent
    pending = asyncio.ensure_future(
        env.client.post("/console/api/find", json={"q": "slow"}, headers=WRITE)
    )
    await asyncio.wait_for(agent.started.wait(), 5)
    cancel = await env.client.post("/console/api/find/cancel", headers=WRITE)
    assert (await cancel.json()) == {"cancelled": True}
    response = await asyncio.wait_for(pending, 5)
    assert response.status == 409
    assert agent.cancelled is True
    again = await env.client.post("/console/api/find/cancel", headers=WRITE)
    assert (await again.json()) == {"cancelled": False}


async def test_search_resolve_keeps_only_threads_the_console_can_open(env):
    from claude_discord.console.search import SearchRoutes

    item = await _start(env, "Quarterly freee estimate")
    found = await SearchRoutes(env.console).resolve([item, "nope", "1449000000000000999"])
    assert list(found) == [item]
    assert found[item]["title"] == "Quarterly freee estimate"
