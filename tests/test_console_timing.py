"""How long the Console takes, measured on the server and reported by the browser (#2532)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console import page_loads, timing
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.page_loads import PageLoadLog, parse_load, summarize_loads
from claude_discord.console.server import ConsoleServer
from claude_discord.console.timing import LoopLag, RequestTimer, RouteTimings, percentiles
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.human_activity import last_human_activity
from tests.console_http import console_api, console_http

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}
URL = "/console/api/timing"
LOAD = {
    "type": "reload",
    "view": "goals",
    "ttfb": 40,
    "ready": 300,
    "board": 900,
    "drawn": 1200,
    "calls": [{"route": "GET /board", "ms": 600, "server_ms": 550}],
}
KNOWN = frozenset({"GET /board"})


# -- numbers ---------------------------------------------------------------------------------


def test_percentiles_are_nearest_rank_and_empty_has_none():
    assert percentiles([]) is None
    assert percentiles([5]) == {"p50": 5, "p90": 5, "max": 5}
    assert percentiles(list(range(100, 0, -1))) == {"p50": 50, "p90": 90, "max": 100}


def test_a_route_keeps_a_bounded_number_of_samples():
    routes = RouteTimings(samples=10)
    for ms in range(1000):
        routes.record("GET /board", ms, 0)
    routes.record("GET /me", 1, 0)
    slowest, fastest = routes.summary()
    assert slowest == {
        "route": "GET /board", "count": 1000, "p50": 994, "p90": 998, "max": 999, "lag_p90": 0,
    }  # fmt: skip
    assert fastest["route"] == "GET /me"


async def test_loop_lag_sees_a_blocked_loop_even_before_its_next_tick():
    lag = LoopLag(interval=0.01)
    lag.start()
    try:
        await asyncio.sleep(0.03)
        started = asyncio.get_running_loop().time()
        time.sleep(0.08)  # noqa: ASYNC251 - blocking the loop is what is measured
        assert lag.worst_since(started) >= 50
        await asyncio.sleep(0.03)
        assert lag.worst_since(started) >= 50
        assert lag.worst_since(asyncio.get_running_loop().time()) < 50
        assert lag.summary()["max"] >= 50
    finally:
        lag.stop()


# -- the server side -------------------------------------------------------------------------


@pytest.fixture
async def timed():
    """A small app with the timer installed: client and timer."""
    timer = RequestTimer("/api")

    async def slow(request: web.Request) -> web.Response:
        await asyncio.sleep(0.03)
        return web.json_response({})

    async def broken(request: web.Request) -> web.Response:
        raise RuntimeError("boom")

    async def page(request: web.Request) -> web.Response:
        return web.Response(text="shell")

    async def big(request: web.Request) -> web.Response:
        response = web.Response(body=b"x" * 100, content_type="text/plain")
        compress = response._do_start_compression

        async def slow_compress(coding):
            await asyncio.sleep(0.05)
            await compress(coding)

        response._do_start_compression = slow_compress
        response.enable_compression(web.ContentCoding.gzip)
        return response

    app = web.Application()
    app.router.add_get("/api/items/{item_id}/slow", slow)
    app.router.add_get("/api/broken", broken)
    app.router.add_get("/api/big", big)
    app.router.add_get("/", page)
    timer.install(app)
    async with TestClient(TestServer(app)) as client:
        yield client, timer


def _timing(response) -> tuple[str, float]:
    header = response.headers["Server-Timing"]
    match = re.fullmatch(r'app;desc="([^"]+)";dur=([\d.]+), loop;dur=[\d.]+', header)
    assert match, header
    return match[1], float(match[2])


async def test_an_api_answer_says_how_long_it_took_by_route_shape(timed):
    client, timer = timed
    route, ms = _timing(await client.get("/api/items/t123/slow?q=secret"))
    assert route == "GET /items/{item_id}/slow"
    assert ms >= 25
    assert "t123" not in json.dumps(timer.routes.summary())
    assert "secret" not in json.dumps(timer.routes.summary())


async def test_compression_counts_and_the_shell_is_not_measured(timed):
    client, timer = timed
    assert _timing(await client.get("/api/big"))[1] >= 45
    assert "Server-Timing" not in (await client.get("/")).headers
    assert [r["route"] for r in timer.routes.summary()] == ["GET /big"]


async def test_a_crash_is_measured_and_an_unknown_path_is_not_named(timed):
    client, timer = timed
    assert _timing(await client.get("/api/broken"))[0] == "GET /broken"
    assert _timing(await client.get("/api/private-name"))[0] == "unmatched"
    assert [r["route"] for r in timer.routes.summary()] == ["GET /broken"]


async def test_slow_requests_are_logged_without_ids_and_not_on_every_poll(
    timed, monkeypatch, caplog
):
    client, _ = timed
    monkeypatch.setattr(timing, "SLOW_MS", 10)
    with caplog.at_level(logging.WARNING, logger=timing.__name__):
        for _ in range(3):
            await client.get("/api/items/t123/slow?q=secret")
        assert len(caplog.records) == 1
        monkeypatch.setattr(timing, "SLOW_LOG_SECONDS", 0)
        await client.get("/api/items/t123/slow")
    first, second = (r.getMessage() for r in caplog.records)
    assert re.search(r"GET /items/\{item_id\}/slow took \d+ ms", first)
    assert "event loop" in first
    assert "2 more" in second
    assert "t123" not in caplog.text and "secret" not in caplog.text


async def test_a_failure_while_measuring_never_reaches_the_answer(timed, monkeypatch, caplog):
    client, timer = timed
    monkeypatch.setattr(timer.routes, "record", None)
    response = await client.get("/api/items/t1/slow")
    assert response.status == 200
    assert "could not be measured" in caplog.text


# -- what the browser reports ----------------------------------------------------------------


def test_only_known_names_and_numbers_are_kept():
    load = parse_load(
        {
            **LOAD,
            "title": "private",
            "view": "page:private-name",
            "type": "private",
            "calls": [{"route": "GET /items/t123", "ms": 5, "server_ms": None, "url": "private"}],
        },
        KNOWN,
    )
    assert "private" not in json.dumps(load) and "t123" not in json.dumps(load)
    assert load["view"] == load["type"] == load["calls"][0]["route"] == "other"


@pytest.mark.parametrize(
    "change",
    [
        {"ttfb": -1},
        {"board": "900"},
        {"drawn": True},
        {"drawn": page_loads.MAX_MS + 1},
        {"calls": None},
        {"calls": [LOAD["calls"][0]] * (page_loads.MAX_CALLS + 1)},
        {"calls": ["GET /board"]},
        {"calls": [{"route": "GET /board", "ms": None}]},
        {"view": 3},
    ],
)
def test_a_malformed_record_is_refused(change):
    with pytest.raises(ValueError):
        parse_load({**LOAD, **change}, KNOWN)


def test_a_page_closed_before_it_was_drawn_still_counts():
    now = time.time()
    done = {**LOAD, "at": now}
    left = {**LOAD, "at": now, "board": None, "drawn": None}
    old = {**LOAD, "at": now - 30 * 86400, "drawn": 99999}
    summary = summarize_loads([old, done, left], now)
    assert summary["count"] == 2
    assert summary["not_drawn"] == 1
    assert summary["drawn"] == {"p50": 1200, "p90": 1200, "max": 1200}
    assert summary["ttfb"]["p50"] == 40
    assert [(d["count"], d["drawn"]["p50"]) for d in summary["daily"]] == [(2, 1200)]
    assert len(summary["recent"]) == 2


async def test_the_log_survives_a_restart_and_stays_small(tmp_path):
    path = tmp_path / "loads.jsonl"
    log = PageLoadLog(path, keep=5)
    for n in range(23):
        await log.add({**LOAD, "at": n})
    assert len(path.read_text().splitlines()) <= 10
    assert [r["at"] for r in await PageLoadLog(path, keep=5).read()] == [18, 19, 20, 21, 22]


async def test_an_unreadable_file_costs_only_the_history(tmp_path, caplog):
    path = tmp_path / "loads.jsonl"
    path.write_text('{"at": 1\n[]\n' + json.dumps({**LOAD, "at": 2}) + "\n")
    assert [r["at"] for r in await PageLoadLog(path).read()] == [2]
    blocked = PageLoadLog(tmp_path / "missing" / "loads.jsonl")
    await blocked.add({**LOAD, "at": 3})
    assert [r["at"] for r in await blocked.read()] == [3]
    assert "could not be saved" in caplog.text


# -- the Console -----------------------------------------------------------------------------


@pytest.fixture
async def client(tmp_path):
    work = WorkItemRepository(str(tmp_path / "work.db"))
    await work.init_db()
    auth = ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN))
    async with console_http(ConsoleServer(console_api(), work, auth, port=0)) as http:
        yield http


async def test_the_console_reads_back_what_the_browser_and_the_server_measured(client, tmp_path):
    database = (tmp_path / "work.db").stat().st_mtime_ns
    active = last_human_activity()
    assert (await client.post(URL, json=LOAD, headers=WRITE)).status == 204
    # Opening the page is not a change a person made, and must not drop the cached board.
    assert last_human_activity() == active
    assert (tmp_path / "work.db").stat().st_mtime_ns == database
    assert (await client.get("/console/api/me", headers=AUTH)).status == 200
    data = await (await client.get(URL, headers=AUTH)).json()
    assert data["page_loads"]["count"] == 1
    assert data["page_loads"]["recent"][0]["calls"] == LOAD["calls"]
    assert "GET /me" in [r["route"] for r in data["api"]["routes"]]
    assert data["event_loop"] is None or set(data["event_loop"]) == {"p50", "p90", "max"}


async def test_reports_need_a_sign_in_and_a_valid_body(client):
    refused = await client.get(URL)
    assert refused.status == 401
    assert "Server-Timing" in refused.headers
    assert (await client.post(URL, json=LOAD, headers=AUTH)).status == 403
    assert (await client.post(URL, json={**LOAD, "ttfb": "x"}, headers=WRITE)).status == 400
    assert (await client.post(URL, data="no", headers=WRITE)).status == 400
