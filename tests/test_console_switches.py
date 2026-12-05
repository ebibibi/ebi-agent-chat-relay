"""Console switches: registered over /api/switches, flipped in the Console (ADR-0038)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from unittest.mock import MagicMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.switches_repo import (
    MAX_GROUPS,
    MAX_SWITCHES,
    SwitchError,
    SwitchNotFoundError,
    SwitchRepository,
)
from claude_discord.ext import switches_api

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, "X-Console-Request": "1"}

Handler = Callable[[web.Request, SwitchRepository], Awaitable[web.Response]]

DEFINITION = {
    "title": "Delivery",
    "description": "How posts go out",
    "switches": [
        {"id": "direct", "label": "Post directly", "default": True},
        {
            "id": "relay",
            "label": "Ask the relay service",
            "description": "by mail",
            "default": False,
        },
    ],
}


@pytest.fixture
async def repo(tmp_path) -> SwitchRepository:
    switches = SwitchRepository(str(tmp_path / "sessions.db"))
    await switches.init_db()
    return switches


@pytest.fixture
async def rest(repo):
    def route(handler: Handler):
        async def wrapped(request: web.Request) -> web.Response:
            return await handler(request, repo)

        return wrapped

    app = web.Application()
    app.router.add_get("/api/switches", route(switches_api.handle_list_groups))
    app.router.add_get("/api/switches/{slug}", route(switches_api.handle_get_group))
    app.router.add_put("/api/switches/{slug}", route(switches_api.handle_put_group))
    app.router.add_delete("/api/switches/{slug}", route(switches_api.handle_delete_group))
    app.router.add_patch("/api/switches/{slug}/{switch_id}", route(switches_api.handle_set_value))
    async with TestClient(TestServer(app)) as client:
        yield client


@pytest.fixture
async def console(tmp_path, repo):
    work = WorkItemRepository(str(tmp_path / "sessions.db"))
    await work.init_db()
    api = MagicMock()
    api.default_channel_id = None
    api.lineage_repo = None
    api.session_repo = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    api.switch_repo = repo
    server = ConsoleServer(api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    async with TestClient(TestServer(server.app)) as client:
        yield client


async def test_an_unset_switch_reads_its_default(repo) -> None:
    group = await repo.put_group("delivery", DEFINITION)

    assert [(s.id, s.value, s.set) for s in group.switches] == [
        ("direct", True, False),
        ("relay", False, False),
    ]
    assert group.switches[1].description == "by mail"


async def test_registering_again_keeps_what_a_person_set(repo) -> None:
    await repo.put_group("delivery", DEFINITION)
    await repo.set_value("delivery", "relay", {"value": True}, changed_by="person")

    changed = {**DEFINITION, "title": "Delivery routes"}
    changed["switches"] = [
        {"id": "relay", "label": "Relay (renamed)", "default": False},
        {"id": "direct", "label": "Post directly", "default": True},
    ]
    group = await repo.put_group("delivery", changed)

    assert group.title == "Delivery routes"
    assert [s.id for s in group.switches] == ["relay", "direct"]
    relay = group.switches[0]
    assert (relay.label, relay.value, relay.set, relay.changed_by) == (
        "Relay (renamed)",
        True,
        True,
        "person",
    )
    assert relay.changed_at


async def test_a_switch_left_out_of_the_definition_is_dropped_with_its_value(repo) -> None:
    await repo.put_group("delivery", DEFINITION)
    await repo.set_value("delivery", "relay", {"value": True})
    await repo.put_group("delivery", {**DEFINITION, "switches": DEFINITION["switches"][:1]})
    group = await repo.put_group("delivery", DEFINITION)

    relay = next(s for s in group.switches if s.id == "relay")
    assert (relay.value, relay.set) == (False, False)


async def test_setting_the_default_still_counts_as_set(repo) -> None:
    await repo.put_group("delivery", DEFINITION)
    switch = await repo.set_value("delivery", "direct", {"value": True, "changed_by": "job"})

    assert (switch.value, switch.set, switch.changed_by) == (True, True, "job")


@pytest.mark.parametrize(
    ("slug", "body", "message"),
    [
        ("Bad", DEFINITION, "slug"),
        ("ok", {**DEFINITION, "extra": 1}, "unknown fields"),
        ("ok", {**DEFINITION, "title": ""}, "title is required"),
        ("ok", {**DEFINITION, "switches": []}, "non-empty"),
        ("ok", {**DEFINITION, "switches": [{"id": "a b", "label": "x"}]}, "id must be"),
        ("ok", {**DEFINITION, "switches": [{"id": "a", "label": ""}]}, "label is required"),
        (
            "ok",
            {**DEFINITION, "switches": [{"id": "a", "label": "x", "default": "yes"}]},
            "default",
        ),
        (
            "ok",
            {**DEFINITION, "switches": [{"id": "a", "label": "x"}, {"id": "a", "label": "y"}]},
            "duplicate",
        ),
        (
            "ok",
            {
                **DEFINITION,
                "switches": [{"id": f"s{i}", "label": "x"} for i in range(MAX_SWITCHES + 1)],
            },
            "at most",
        ),
        ("ok", {**DEFINITION, "switches": [{"id": "a", "label": "x", "code": "1"}]}, "unknown"),
    ],
)
async def test_invalid_definitions_are_refused(repo, slug, body, message) -> None:
    with pytest.raises(SwitchError, match=message):
        await repo.put_group(slug, body)


async def test_the_number_of_groups_is_limited(repo) -> None:
    for i in range(MAX_GROUPS):
        await repo.put_group(f"g{i}", DEFINITION)
    await repo.put_group("g0", DEFINITION)  # re-registering an existing group is fine

    with pytest.raises(SwitchError, match="at most"):
        await repo.put_group("one-more", DEFINITION)


async def test_a_value_must_be_a_boolean_and_name_a_known_switch(repo) -> None:
    await repo.put_group("delivery", DEFINITION)
    with pytest.raises(SwitchError, match="true or false"):
        await repo.set_value("delivery", "relay", {"value": 1})
    with pytest.raises(SwitchNotFoundError):
        await repo.set_value("delivery", "missing", {"value": True})
    with pytest.raises(SwitchNotFoundError):
        await repo.get_group("missing")


async def test_rest_round_trip(rest) -> None:
    assert (await rest.get("/api/switches")).status == 200
    assert (await rest.get("/api/switches/delivery")).status == 404

    put = await rest.put("/api/switches/delivery", json=DEFINITION)
    assert put.status == 200
    assert (await put.json())["switches"][0]["value"] is True

    patch = await rest.patch(
        "/api/switches/delivery/direct", json={"value": False, "changed_by": "watcher"}
    )
    assert patch.status == 200
    assert (await patch.json())["changed_by"] == "watcher"

    group = await (await rest.get("/api/switches/delivery")).json()
    assert group["slug"] == "delivery"
    direct = group["switches"][0]
    assert {k: direct[k] for k in ("id", "default", "value", "set")} == {
        "id": "direct",
        "default": True,
        "value": False,
        "set": True,
    }
    listed = await (await rest.get("/api/switches")).json()
    assert [g["slug"] for g in listed["groups"]] == ["delivery"]

    assert (await rest.patch("/api/switches/delivery/direct", json={"value": "no"})).status == 400
    assert (await rest.put("/api/switches/delivery", data="{")).status == 400
    assert (await rest.delete("/api/switches/delivery")).status == 200
    assert (await rest.delete("/api/switches/delivery")).status == 404
    assert (await rest.get("/api/switches/delivery")).status == 404


async def test_rest_without_a_repository_answers_503() -> None:
    request = MagicMock()
    response = await switches_api.handle_list_groups(request, None)
    assert response.status == 503


async def test_console_lists_and_flips_with_the_sign_in_as_changer(console, repo) -> None:
    await repo.put_group("delivery", DEFINITION)

    listed = await console.get("/console/api/switches", headers=AUTH)
    assert listed.status == 200
    assert (await listed.json())["groups"][0]["switches"][1]["value"] is False

    changed = await console.patch(
        "/console/api/switches/delivery/relay",
        json={"value": True, "changed_by": "forged"},
        headers=WRITE,
    )
    assert changed.status == 200
    switch = (await changed.json())["switch"]
    assert switch["value"] is True
    assert switch["changed_by"] != "forged"
    assert (await repo.get_group("delivery")).switches[1].value is True


async def test_console_requires_sign_in_and_the_write_header(console, repo) -> None:
    await repo.put_group("delivery", DEFINITION)

    assert (await console.get("/console/api/switches")).status == 401
    no_header = await console.patch(
        "/console/api/switches/delivery/relay", json={"value": True}, headers=AUTH
    )
    assert no_header.status in (400, 403)
    assert (await repo.get_group("delivery")).switches[1].set is False
    missing = await console.patch(
        "/console/api/switches/delivery/nope", json={"value": True}, headers=WRITE
    )
    assert missing.status == 404
