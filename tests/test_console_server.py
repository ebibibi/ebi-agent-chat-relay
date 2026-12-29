"""The console listener: authentication, CSRF, the board and item changes."""

from __future__ import annotations

import base64
import hashlib
import re
from html.parser import HTMLParser
from unittest.mock import AsyncMock, MagicMock

import pytest

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import CSRF_HEADER, ConsoleServer, maybe_start_console
from claude_discord.console.work_repo import WorkItemRepository
from tests.console_http import console_api, console_http

TOKEN = "k" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WRITE = {**AUTH, CSRF_HEADER: "1"}


@pytest.fixture
async def client(tmp_path):
    repo = WorkItemRepository(str(tmp_path / "sessions.db"))
    await repo.init_db()
    api = console_api()
    console = ConsoleServer(api, repo, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    async with console_http(console) as c:
        yield c


def _scripts(html: str) -> list[tuple[list, str]]:
    """Each <script> in *html*: its attributes and its exact text."""

    class Parser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=False)
            self.found: list[tuple[list, str]] = []
            self.inside = False

        def handle_starttag(self, tag, attrs):
            if tag == "script":
                self.found.append((attrs, ""))
                self.inside = True

        def handle_endtag(self, tag):
            if tag == "script":
                self.inside = False

        def handle_data(self, data):
            if self.inside:
                attrs, text = self.found[-1]
                self.found[-1] = (attrs, text + data)

    parser = Parser()
    parser.feed(html)
    return parser.found


async def test_only_the_html_preview_frame_gets_its_own_policy(client) -> None:
    frame = await client.get("/static/html-frame.html")
    assert frame.status == 200
    csp = frame.headers["Content-Security-Policy"]
    # The delivered page's CSS applies; scripts other than the frame's own and the network do not.
    assert csp.startswith("sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; ")
    # The frame's only script is inline and allowed by its hash, so it needs no request of its own.
    html = await frame.text()
    scripts = _scripts(html)
    assert [attrs for attrs, _ in scripts] == [[]], "one inline script, nothing loaded by src"
    digest = base64.b64encode(hashlib.sha256(scripts[0][1].encode()).digest()).decode()
    assert f"default-src 'none'; script-src 'sha256-{digest}';" in csp
    assert "style-src 'unsafe-inline'" in csp and "connect-src" not in csp
    assert "frame-ancestors 'self'" in csp and frame.headers["X-Frame-Options"] == "SAMEORIGIN"
    for other in ("/", "/static/preview.js", "/static/app.js"):
        response = await client.get(other)
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        assert response.headers["X-Frame-Options"] == "DENY"


async def test_live_frame_policy(client, monkeypatch) -> None:
    from claude_discord.console import server
    from claude_discord.console.html_comments import VIEW_HEADERS

    # The scripted document is served by its own API route (html-comments/view), in one frame.
    monkeypatch.setattr(server.HTML_COMMENTS, "active", AsyncMock(return_value=True))
    assert (await client.get("/static/html-live-frame.html")).status == 404
    hosts = (
        "https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://unpkg.com "
        "https://fonts.googleapis.com https://fonts.gstatic.com https://code.jquery.com"
    )
    assert {
        "Content-Security-Policy": (
            "sandbox allow-scripts; default-src 'none'; "
            f"script-src 'unsafe-inline' 'unsafe-eval' {hosts}; "
            f"style-src 'unsafe-inline' {hosts}; font-src data: {hosts}; "
            f"img-src data: blob: {hosts}; "
            "connect-src 'none'; frame-src 'none'; frame-ancestors 'self'; "
            "base-uri 'none'; form-action 'none'"
        ),
        "X-Frame-Options": "SAMEORIGIN",
    } == VIEW_HEADERS


def test_live_frame_host_override(monkeypatch) -> None:
    from claude_discord.console.html_comments import _html_script_hosts

    monkeypatch.setenv(
        "CONSOLE_HTML_SCRIPT_HOSTS",
        "https://example.org ftp://x https://*.example.org https://user@host "
        "https://bad/path https://x; https://. 'self'",
    )
    assert _html_script_hosts() == "https://example.org"
    monkeypatch.setenv("CONSOLE_HTML_SCRIPT_HOSTS", "")
    assert _html_script_hosts() == ""


async def test_the_api_requires_authentication(client) -> None:
    assert (await client.get("/console/api/board")).status == 401
    assert (
        await client.get("/console/api/board", headers={"Authorization": "Bearer x"})
    ).status == 401


async def test_the_shell_is_served_with_security_headers(client) -> None:
    response = await client.get("/")
    assert response.status == 200
    assert "Ebi AI Console" in await response.text()
    csp = response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp
    # Markdown may embed HTTPS images; API connections stay limited to self and the CDN.
    img_src = next(d for d in csp.split(";") if d.strip().startswith("img-src")).split()
    assert "https:" in img_src and "*" not in img_src
    connect_src = next(d for d in csp.split(";") if d.strip().startswith("connect-src")).split()
    assert "https:" not in connect_src and "*" not in connect_src
    assert "default-src 'self'" in csp and "connect-src 'self'" in csp
    assert (await client.get("/static/app.js")).status == 200
    assert (await client.get("/static/markdown.js")).status == 200
    assert (await client.get("/static/recent.js")).status == 200
    assert (await client.get("/static/focus.js")).status == 200
    assert (await client.get("/static/places.js")).status == 200
    assert (await client.get("/static/slots.js")).status == 200
    assert (await client.get("/static/backend.js")).status == 200
    assert (await client.get("/static/preview.js")).status == 200


async def test_the_manifest_is_requested_with_cookies(client) -> None:
    # Browsers omit cookies here by default, so an authenticating proxy would redirect it (#2022).
    html = await (await client.get("/")).text()
    link = re.search(r'<link rel="manifest"[^>]*>', html)
    assert link is not None
    assert 'crossorigin="use-credentials"' in link[0]
    href = re.search(r'href="([^"]+)"', link[0])
    assert href is not None
    assert (await client.get(href[1])).status == 200


async def test_static_files_cannot_escape_the_directory(client) -> None:
    assert (await client.get("/static/..%2Fserver.py")).status == 404
    assert (await client.get("/static/server.py")).status == 404


async def test_mutations_require_the_csrf_header(client) -> None:
    response = await client.post("/console/api/items", json={"title": "x"}, headers=AUTH)
    assert response.status == 403


async def test_a_large_board_is_sent_gzipped_when_the_browser_accepts_it(client) -> None:
    # The board is polled every few seconds; uncompressed it reached ~400 KB.
    for n in range(20):
        title = f"Plan the long Sunday errand list number {n}"
        await client.post("/console/api/items", json={"title": title}, headers=WRITE)

    gzipped = await client.get("/console/api/board", headers={**AUTH, "Accept-Encoding": "gzip"})
    assert gzipped.headers.get("Content-Encoding") == "gzip"
    assert len((await gzipped.json())["items"]) == 20

    plain = await client.get("/console/api/board", headers={**AUTH, "Accept-Encoding": "identity"})
    assert "Content-Encoding" not in plain.headers
    assert len((await plain.json())["items"]) == 20


async def test_small_responses_are_not_compressed(client) -> None:
    response = await client.get("/console/api/board", headers={"Accept-Encoding": "gzip"})
    assert response.status == 401
    assert "Content-Encoding" not in response.headers


async def test_capture_then_board_then_patch(client) -> None:
    created = await client.post("/console/api/items", json={"title": "Plan Sunday"}, headers=WRITE)
    assert created.status == 201
    item_id = (await created.json())["item"]["id"]

    board = await (await client.get("/console/api/board", headers=AUTH)).json()
    [item] = board["items"]
    assert (item["id"], item["bucket"]) == (item_id, "todo")

    patched = await client.patch(
        f"/console/api/items/{item_id}", json={"priority": 0, "project": "relay"}, headers=WRITE
    )
    assert patched.status == 200
    assert (await patched.json())["item"]["priority"] == 0

    bad = await client.patch(f"/console/api/items/{item_id}", json={"priority": 9}, headers=WRITE)
    assert bad.status == 400

    done = await client.post(f"/console/api/items/{item_id}/done", json={}, headers=WRITE)
    assert (await done.json())["item"]["state"] == "done"


async def test_capture_can_be_pinned(client) -> None:
    created = await client.post(
        "/console/api/items", json={"title": "Plan Sunday", "pinned": True}, headers=WRITE
    )
    assert created.status == 201
    assert (await created.json())["item"]["pinned_at"]

    board = await (await client.get("/console/api/board", headers=AUTH)).json()
    [item] = board["items"]
    assert item["pinned_at"]


async def test_reply_is_refused_for_threads_not_on_the_board(client) -> None:
    response = await client.post(
        "/console/api/items/t123/reply", json={"text": "hi"}, headers=WRITE
    )
    assert response.status == 404


async def test_reply_needs_text(client) -> None:
    response = await client.post("/console/api/items/t123/reply", json={}, headers=WRITE)
    assert response.status == 400


async def test_the_body_must_be_an_object(client) -> None:
    response = await client.post("/console/api/items", json=["x"], headers=WRITE)
    assert response.status == 400


async def test_console_is_not_started_without_a_port(monkeypatch) -> None:
    monkeypatch.delenv("CCDB_CONSOLE_PORT", raising=False)
    assert await maybe_start_console(MagicMock()) is None


async def test_console_refuses_to_start_unauthenticated(monkeypatch) -> None:
    monkeypatch.setenv("CCDB_CONSOLE_PORT", "0")
    monkeypatch.setenv("CCDB_CONSOLE_PASSKEYS", "0")
    for name in (
        "CCDB_CONSOLE_TOKEN",
        "CCDB_CONSOLE_ACCESS_TEAM_DOMAIN",
        "CCDB_CONSOLE_ACCESS_AUD",
    ):
        monkeypatch.delenv(name, raising=False)
    assert await maybe_start_console(MagicMock()) is None


async def test_a_bad_port_does_not_take_the_bot_down(monkeypatch) -> None:
    monkeypatch.setenv("CCDB_CONSOLE_PORT", "not-a-port")
    monkeypatch.setenv("CCDB_CONSOLE_TOKEN", TOKEN)
    api = MagicMock()
    api.session_repo.db_path = ":memory:"
    assert await maybe_start_console(api) is None


async def test_starting_twice_at_once_is_refused(client, monkeypatch) -> None:
    import asyncio

    from claude_discord.console import server as srv

    created = await client.post("/console/api/items", json={"title": "x"}, headers=WRITE)
    item_id = (await created.json())["item"]["id"]
    gate = asyncio.Event()

    async def slow(self, item_id, body, who, **_):
        await gate.wait()
        return srv.web.json_response({}, status=201)

    monkeypatch.setattr(srv.ConsoleServer, "_start_locked", slow)
    first = asyncio.ensure_future(
        client.post(f"/console/api/items/{item_id}/start", json={}, headers=WRITE)
    )
    await asyncio.sleep(0.05)
    second = await client.post(f"/console/api/items/{item_id}/start", json={}, headers=WRITE)
    gate.set()
    assert second.status == 409
    assert (await first).status == 201


async def test_capture_with_start_hands_the_item_to_an_agent(client, monkeypatch) -> None:
    from claude_discord.console import server as srv

    seen: list[str] = []

    async def started(self, item_id, body, who, **_):
        seen.append(item_id)
        return srv.web.json_response({"item": {"id": "t42", "thread_id": "42"}}, status=201)

    monkeypatch.setattr(srv.ConsoleServer, "_start_locked", started)
    response = await client.post(
        "/console/api/items", json={"title": "Fix the build", "start": True}, headers=WRITE
    )
    assert response.status == 201
    assert (await response.json())["item"]["id"] == "t42"
    assert len(seen) == 1 and seen[0].startswith("c")


async def test_a_failed_start_keeps_the_capture(client) -> None:
    # The fixture has no session host, so the start cannot happen.
    response = await client.post(
        "/console/api/items", json={"title": "Fix the build", "start": True}, headers=WRITE
    )
    assert response.status == 201
    data = await response.json()
    assert data["start_error"] == "the console cannot run agents in this deployment"
    board = await (await client.get("/console/api/board", headers=AUTH)).json()
    [item] = board["items"]
    assert (item["id"], item["bucket"]) == (data["item"]["id"], "todo")


async def test_capture_without_start_only_writes_it_down(client, monkeypatch) -> None:
    from claude_discord.console import server as srv

    async def boom(self, item_id, body, who, **_):
        raise AssertionError("must not start")

    monkeypatch.setattr(srv.ConsoleServer, "_start_locked", boom)
    response = await client.post("/console/api/items", json={"title": "x"}, headers=WRITE)
    assert response.status == 201
    assert "start_error" not in await response.json()


async def test_start_must_be_a_boolean(client) -> None:
    response = await client.post(
        "/console/api/items", json={"title": "x", "start": "yes"}, headers=WRITE
    )
    assert response.status == 400


async def test_the_recent_view_is_in_the_nav_and_on_g_u(client) -> None:
    script = await (await client.get("/static/app.js")).text()
    assert '{ key: "recent" }' in script
    assert 'u: "recent"' in script


async def test_passkey_calls_carry_the_stored_token(client) -> None:
    # A browser signed in with the token has no session cookie; without the
    # header, Passkeys -> Add a device answers 401 (#979).
    script = await (await client.get("/static/auth.js")).text()
    call = script[script.index("async function call(") :]
    call = call[: call.index("\n  }\n")]
    assert 'localStorage.getItem("token")' in call
    assert "headers.Authorization = `Bearer ${token}`" in call


def test_log_values_cannot_forge_lines() -> None:
    from claude_discord.console.logsafe import q

    assert q("t1\nINFO forged\r\x1b[2J") == "t1 INFO forged  [2J"
    assert len(q("x" * 500)) == 200


async def test_human_console_reply_schedules_retitle_with_only_human_text(
    monkeypatch, tmp_path
) -> None:
    from pathlib import Path

    from claude_discord.console import server as srv
    from claude_discord.console.server import IDENTITY
    from claude_discord.turn_ai import TurnAI

    repo = WorkItemRepository(str(tmp_path / "sessions.db"))
    api = MagicMock()
    api.bot.cogs = {}
    console = ConsoleServer(api, repo, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    thread = MagicMock(id=123, parent_id=456)
    cog = MagicMock()
    cog.deliver_relayed_message = AsyncMock()
    console._workspace_brief = AsyncMock(return_value=None)
    console._conversation_key = AsyncMock(return_value=None)
    console._thread_for = AsyncMock(return_value=(thread, None))
    console._chat_cog = MagicMock(return_value=cog)
    console.work_repo.update = AsyncMock(return_value=None)
    console._meter_chat_reply = AsyncMock()
    monkeypatch.setattr(srv, "schedule_thread_outcome", lambda *args: None)
    pending = []
    monkeypatch.setattr(console, "_background", pending.append)

    human_text = "The deployment is ready; please check the migration logs."
    agent_text = "Read message.txt for the full user message and respond to it."
    ai = TurnAI(backend="codex", model="gpt-6-astra", effort="high")
    monkeypatch.setattr(
        srv,
        "parse_turn_ai",
        lambda raw: ai,
    )
    monkeypatch.setattr(
        console,
        "_json",
        AsyncMock(
            return_value=({"text": human_text, "request_id": 17, "ai": {"backend": "codex"}}, None)
        ),
    )
    monkeypatch.setattr(
        console,
        "_reply_files",
        lambda raw: ([("/uploads/report.txt", Path("/tmp/report.txt"))], None),
    )
    monkeypatch.setattr(console, "_attach_long_text", AsyncMock(return_value=(agent_text, None)))
    close_requests = AsyncMock()
    monkeypatch.setattr(console, "_close_requests", close_requests, raising=False)
    request = MagicMock()
    request.match_info = {"item_id": "t123"}
    request.__getitem__.side_effect = lambda key: "Ming" if key == IDENTITY else None

    response = await console.reply(request)
    await pending[0]

    assert response.status == 202
    cog._schedule_retitle.assert_called_once_with(thread, human_text)
    cog.deliver_relayed_message.assert_awaited_once()
    args, kwargs = cog.deliver_relayed_message.await_args
    assert args[0] == thread
    assert agent_text in args[1]
    assert "/uploads/report.txt" in args[1]
    assert kwargs["ai"] == ai
    close_requests.assert_awaited_once_with("t123", 17)


@pytest.mark.parametrize("delivery_status", [202, 409])
async def test_reply_preserves_raw_human_text_for_retitle_after_transformations(
    monkeypatch, delivery_status: int
) -> None:
    from pathlib import Path

    from aiohttp import web

    from claude_discord.console.server import IDENTITY

    console = ConsoleServer(
        MagicMock(),
        MagicMock(),
        ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)),
        port=0,
    )
    raw_text = "Please investigate this long incident report."
    agent_text = "Read message.txt for the full user message and respond to it."
    monkeypatch.setattr(
        console,
        "_json",
        AsyncMock(return_value=({"text": raw_text, "request_id": 17}, None)),
    )
    monkeypatch.setattr(
        console,
        "_reply_files",
        lambda raw: ([("/uploads/report.txt", Path("/tmp/report.txt"))], None),
    )
    monkeypatch.setattr(console, "_attach_long_text", AsyncMock(return_value=(agent_text, None)))
    monkeypatch.setattr(
        console, "_deliver", AsyncMock(return_value=web.Response(status=delivery_status))
    )
    close_requests = AsyncMock()
    monkeypatch.setattr(console, "_close_requests", close_requests, raising=False)
    request = MagicMock()
    request.match_info = {"item_id": "t123"}
    request.__getitem__.side_effect = lambda key: "Ming" if key == IDENTITY else None

    response = await console.reply(request)

    assert response.status == delivery_status
    console._deliver.assert_awaited_once()
    args, kwargs = console._deliver.await_args
    assert args[0] == "t123"
    assert args[1].startswith(agent_text)
    assert "/uploads/report.txt" in args[1]
    assert kwargs == {"metered": True, "ai": None, "retitle_text": raw_text, "note": None}
    if delivery_status < 300:
        close_requests.assert_awaited_once_with("t123", 17)
    else:
        close_requests.assert_not_awaited()


async def test_unmetered_console_delivery_does_not_schedule_retitle(monkeypatch, tmp_path) -> None:
    from claude_discord.console import server as srv

    repo = WorkItemRepository(str(tmp_path / "sessions.db"))
    api = MagicMock()
    api.bot.cogs = {}
    console = ConsoleServer(api, repo, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    thread = MagicMock(id=123, parent_id=456)
    cog = MagicMock()
    cog.deliver_relayed_message = AsyncMock()
    console._workspace_brief = AsyncMock(return_value=None)
    console._conversation_key = AsyncMock(return_value=None)
    console._thread_for = AsyncMock(return_value=(thread, None))
    console._chat_cog = MagicMock(return_value=cog)
    console.work_repo.update = AsyncMock(return_value=None)
    monkeypatch.setattr(srv, "schedule_thread_outcome", lambda *args: None)
    pending = []
    monkeypatch.setattr(console, "_background", pending.append)

    response = await console._deliver(
        "t123",
        "A canned agent prompt.",
        "Ming",
        metered=False,
        retitle_text="This must not count as a human reply.",
    )
    await pending[0]

    assert response.status == 202
    cog._schedule_retitle.assert_not_called()


async def test_pin_order_endpoint_and_write_guards(client) -> None:
    ids = []
    for title in ["A", "B", "C"]:
        r = await client.post(
            "/console/api/items", json={"title": title, "pinned": True}, headers=WRITE
        )
        ids.append((await r.json())["item"]["id"])
    url = f"/console/api/items/{ids[0]}/pin-order"
    body = {"target_id": ids[2], "placement": "before"}
    assert (await client.post(url, json=body)).status == 401
    assert (await client.post(url, json=body, headers=AUTH)).status == 403
    assert (await client.post(url, json=body, headers=WRITE)).status == 200
    r = await client.get("/console/api/board", headers=AUTH)
    items = {i["id"]: i for i in (await r.json())["items"]}
    assert [items[i]["pin_position"] for i in [ids[0], ids[2], ids[1]]] == [0, 1, 2]
    for bad in [
        {},
        {"target_id": []},
        {"target_id": "missing", "placement": "before"},
        {"target_id": ids[1], "placement": "bad"},
    ]:
        assert (await client.post(url, json=bad, headers=WRITE)).status == 400


async def test_the_html_brief_text_is_served_behind_authentication(client) -> None:
    assert (await client.get("/console/api/html-brief")).status == 401
    response = await client.get(
        "/console/api/html-brief?lang=en", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status == 200
    assert (await response.json())["template"].startswith("Summarize the recent conversation")


async def test_board_answers_unchanged_when_the_client_already_has_it(client) -> None:
    # Issue #1707: a poll that finds nothing new must not resend the whole board.
    await client.post("/console/api/items", json={"title": "Sort the receipts"}, headers=WRITE)
    first = await (await client.get("/console/api/board", headers=AUTH)).json()
    assert first["sig"] and first["done_scope"] == "recent"

    same = await (await client.get(f"/console/api/board?since={first['sig']}", headers=AUTH)).json()
    assert same["unchanged"] is True and same["sig"] == first["sig"] and "items" not in same

    await client.post("/console/api/items", json={"title": "Call the plumber"}, headers=WRITE)
    changed = await (
        await client.get(f"/console/api/board?since={first['sig']}", headers=AUTH)
    ).json()
    assert "unchanged" not in changed and len(changed["items"]) == 2


async def test_board_sends_every_finished_item_when_asked(client) -> None:
    await client.post("/console/api/items", json={"title": "Sort the receipts"}, headers=WRITE)
    recent = await (await client.get("/console/api/board", headers=AUTH)).json()
    full = await (await client.get("/console/api/board?done=all", headers=AUTH)).json()
    assert full["done_scope"] == "all"
    # A different scope is different content: its signature never answers the other.
    assert full["sig"] != recent["sig"]


async def test_the_page_names_each_asset_with_its_version(client) -> None:
    # Opening the Console must not download every script again (about seventy files).
    page = await (await client.get("/")).text()
    match = re.search(r'"/static/app\.js\?v=([0-9a-f]{16})"', page)
    assert match, "app.js is referenced with its content version"

    fresh = await client.get(f"/static/app.js?v={match[1]}")
    assert fresh.status == 200
    assert "immutable" in fresh.headers["Cache-Control"]
    assert fresh.headers["ETag"] == f'"{match[1]}"'

    stale = await client.get("/static/app.js?v=0000000000000000")
    assert stale.headers["Cache-Control"] == "private, no-cache"

    again = await client.get("/static/app.js", headers={"If-None-Match": f'"{match[1]}"'})
    assert again.status == 304 and not await again.read()


async def test_the_page_itself_is_never_cached(client) -> None:
    assert (await client.get("/")).headers["Cache-Control"] == "no-store"


async def test_every_asset_the_page_names_is_served(client) -> None:
    page = await (await client.get("/")).text()
    urls = set(re.findall(r'"(/static/[^"]+)"', page))
    assert len(urls) > 20
    for url in urls:
        assert (await client.get(url)).status == 200, url


async def test_only_the_consoles_own_pages_are_framed(client, monkeypatch) -> None:
    # ADR-0039 removed embedded goal dashboards: an old origin setting no longer widens frame-src.
    monkeypatch.setenv("CCDB_CONSOLE_FRAME_ORIGINS", "https://dash.example.com")
    csp = (await client.get("/")).headers["Content-Security-Policy"]
    frame_src = next(d for d in csp.split(";") if d.strip().startswith("frame-src")).split()
    assert frame_src == ["frame-src", "'self'"]
    assert "frame-ancestors 'none'" in csp
