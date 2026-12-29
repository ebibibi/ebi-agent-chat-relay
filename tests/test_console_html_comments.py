"""Exercise the authenticated HTML review endpoints with a real comment store."""

import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.html_comments import VIEW_HEADERS, inline_images, insert_overlay
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from claude_discord.database.html_comment_repo import HtmlCommentRepository
from tests.console_http import console_api, console_http
from tests.panel_clients import AUTH, TOKEN, WRITE

URL = "/console/api/html-comments"
VIEW = URL + "/view"
OVERLAY = (Path(__file__).parents[1] / "claude_discord/console/static/html_overlay.js").read_text()
SWITCH = "/console/api/preview/html-comments"
REF = "/console/api/files/42/" + "a" * 32 + "/report%20one.html"
ANCHOR = {
    "kind": "text",
    "exact": "quote\n```\nend",
    "prefix": "before",
    "suffix": "after",
    "start": 6,
}
CREATE = {"path": REF, "anchor": ANCHOR, "body": "Change this"}


@pytest.fixture
async def review(tmp_path):
    work = WorkItemRepository(str(tmp_path / "db"))
    await work.init_db()
    api = console_api()
    api.html_comment_repo = HtmlCommentRepository(str(tmp_path / "db"))
    await api.html_comment_repo.init_db()
    settings = SimpleNamespace(get=AsyncMock(return_value="on"), set=AsyncMock())
    api.components = SimpleNamespace(backend_settings=SimpleNamespace(repo=settings))
    server = ConsoleServer(api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    file = tmp_path / "42" / ("a" * 32) / "report one.html"
    file.parent.mkdir(parents=True)
    file.write_text("hello")
    server.sessions = SimpleNamespace(frontend=SimpleNamespace(files_dir=tmp_path))
    server._deliver = AsyncMock(return_value=web.Response(status=202))
    async with console_http(server) as client:
        client.api = api
        yield client, settings, file, server._deliver


async def test_routes_404_while_switch_off(review):
    client, settings, _, _ = review
    settings.get.return_value = None
    assert not (await (await client.get(SWITCH, headers=AUTH)).json())["enabled"]
    for method, suffix in [
        ("GET", ""),
        ("POST", ""),
        ("POST", "/x/replies"),
        ("POST", "/x/resolve"),
        ("GET", "/view?path=" + REF),
    ]:
        res = await client.request(method, URL + suffix, headers=WRITE)
        assert res.status == 404 and (await res.json())["error"] == "Preview disabled"
    assert (await client.post(SWITCH, headers=WRITE, json={"enabled": True})).status == 200
    settings.set.assert_awaited_once_with("console.preview.html_comments", "on")


async def test_get_returns_html_only_when_revision_changes(review):
    client, _, file, _ = review
    params = {"path": REF}
    rev = hashlib.sha256(b"hello").hexdigest()
    data = await (await client.get(URL, params=params, headers=AUTH)).json()
    assert data == {
        "thread": "t42",
        "html": "hello",
        "revision": rev,
        "comments": [],
        "working": False,
    }
    params["since"] = rev
    await client.post(URL, json=CREATE, headers=WRITE)
    data = await (await client.get(URL, params=params, headers=AUTH)).json()
    assert "html" not in data and len(data["comments"]) == 1
    file.write_text('<img src="plot.png">')
    (file.parent / "plot.png").write_bytes(b"abc")
    data = await (await client.get(URL, params=params, headers=AUTH)).json()
    assert data["revision"] != rev and "data:image/png;base64,YWJj" in data["html"]


async def test_get_reports_whether_the_owning_thread_is_working(review):
    client = review[0]
    client.api._running_thread_ids.return_value = {42}
    data = await (await client.get(URL, params={"path": REF}, headers=AUTH)).json()
    assert data["working"] is True
    client.api._running_thread_ids.return_value = {7}
    data = await (await client.get(URL, params={"path": REF}, headers=AUTH)).json()
    assert data["working"] is False


async def test_get_refuses_upload_key_and_discord_urls(review):
    client, _, file, _ = review
    file.unlink()
    other = file.parents[2] / "other.html"
    other.write_text("private")
    file.symlink_to(other)
    for path in [REF, REF.replace("/42/", "/0/"), "https://cdn.discordapp.com/a.html", "a.html"]:
        assert (await client.get(URL, headers=AUTH, params={"path": path})).status == 404
        assert (await client.post(URL, headers=WRITE, json={**CREATE, "path": path})).status == 404


async def test_get_oversize_is_413(review):
    client, _, file, _ = review
    file.write_bytes(b"x" * (10 * 1024 * 1024))
    assert (await client.get(URL, headers=AUTH, params={"path": REF})).status == 200
    file.write_bytes(b"x" * (10 * 1024 * 1024 + 1))
    assert (await client.get(URL, headers=AUTH, params={"path": REF})).status == 413


async def test_get_invalid_utf8_decodes_with_replacement(review):
    client, _, file, _ = review
    file.write_bytes(b"x\xff")
    res = await client.get(URL, headers=AUTH, params={"path": REF})
    assert (await res.json())["html"] == "x\ufffd"


def test_inline_images_unique_basename_only(tmp_path):
    first, second = (tmp_path / "42" / (c * 32) for c in "ab")
    for folder in (first, second):
        folder.mkdir(parents=True)
        (folder / "chart.png").write_bytes(b"abc")
    (first / "ok.jpg").write_bytes(b"abc")
    (first / "link.jpg").symlink_to(first / "ok.jpg")
    (first / "big.gif").write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    unchanged = """<img src="chart.png"><img src=link.jpg><img src=big.gif>
    <img src="//host/ok.jpg"><img src="/ok.jpg"><img src="https://host/ok.jpg">
    <script>const s = 'url(ok.jpg)'</script><p>url(ok.jpg)</p>"""
    html = """<IMG SRC='dir/ok.jpg'><style>a{background:url("ok.jpg")}</style>
    <p style="background:url(./ok.jpg)">"""
    assert inline_images(unchanged + html, tmp_path, "42") == unchanged + html.replace(
        "dir/ok.jpg", "ok.jpg"
    ).replace("./ok.jpg", "ok.jpg").replace("ok.jpg", "data:image/jpeg;base64,YWJj")
    assert inline_images(html, tmp_path, "../42") == html


def test_repeated_images_have_a_total_budget(tmp_path):
    folder = tmp_path / "42" / ("a" * 32)
    folder.mkdir(parents=True)
    (folder / "a.png").write_bytes(b"x" * 1024 * 1024)
    result = inline_images("<img src=a.png>" * 24, tmp_path, "42")
    assert "data:image/png" in result and len(result) < 20_000_000


async def test_create_delivers_message_to_thread(review):
    client, _, file, deliver = review
    res = await client.post(URL, headers=WRITE, json=CREATE)
    assert res.status == 201
    comment = (await res.json())["comment"]
    target, message, who = deliver.await_args.args
    assert target == "t42" and who == comment["replies"][0]["who"]
    assert deliver.await_args.kwargs == {"metered": True}
    assert str(file) in message and comment["id"] in message and "needs_agent" in message
    quoted = message.split("````")[1]
    assert all(ANCHOR[key] in quoted for key in ("prefix", "exact", "suffix"))
    assert "Change this" in message and "in place" in message
    assert f"/api/html-comments/{comment['id']}/replies" in message


async def test_writes_need_csrf_header(review):
    client, *_ = review
    for path in (SWITCH, URL, URL + "/x/replies", URL + "/x/resolve"):
        assert (await client.post(path, headers=AUTH, json=CREATE)).status == 403


async def test_person_reply_reopens_resolved(review):
    client, _, _, deliver = review
    deliver.return_value = web.Response(status=503)
    result = await (await client.post(URL, json=CREATE, headers=WRITE)).json()
    assert result["delivery"] == "failed"
    url = URL + "/" + result["comment"]["id"]
    res = await client.post(url + "/resolve", headers=WRITE)
    assert (await res.json())["comment"]["status"] == "resolved"
    assert deliver.await_count == 1
    deliver.side_effect = RuntimeError()
    res = await client.post(url + "/replies", json={"body": "Again"}, headers=WRITE)
    data = await res.json()
    assert data["comment"]["status"] == "needs_agent" and data["delivery"] == "failed"
    assert len(data["comment"]["replies"]) == 2 and "Again" in deliver.await_args.args[1]


async def test_element_delivery_and_validation(review):
    client, _, _, deliver = review
    for invalid in [{"anchor": {}}, {"body": "  "}]:
        res = await client.post(URL, json={**CREATE, **invalid}, headers=WRITE)
        assert res.status == 400
    deliver.assert_not_awaited()
    anchor = {
        "kind": "element",
        "tag": "img",
        "selector": "#chart",
        "text": "sales\n````",
        "box": [0, 0, 1, 1],
    }
    res = await client.post(URL, json={**CREATE, "anchor": anchor}, headers=WRITE)
    assert res.status == 201
    quote = deliver.await_args.args[1].split("`````")[1]
    assert "#chart" in quote and "sales\n````" in quote


def test_images_never_follow_directory_symlinks(tmp_path):
    root = tmp_path / "files"
    (root / "42").mkdir(parents=True)
    outside = tmp_path / "private"
    outside.mkdir()
    (outside / "secret.png").write_bytes(b"abc")
    (root / "42" / ("b" * 32)).symlink_to(outside)
    (root / "43").symlink_to(tmp_path)
    html = "<img src=secret.png>"
    for key in ("42", "43"):
        assert inline_images(html, root, key) == html


def test_inline_images_long_whitespace_before_boolean_attribute_and_tag_end(tmp_path):
    folder = tmp_path / "42" / ("a" * 32)
    folder.mkdir(parents=True)
    (folder / "plot.png").write_bytes(b"abc")
    spaces = " " * 100_000
    html = f"<img{spaces}hidden src='plot.png'{spaces}>"
    assert inline_images(html, tmp_path, "42") == html.replace(
        "plot.png", "data:image/png;base64,YWJj"
    )


async def test_view_serves_the_document_with_the_overlay_under_the_sandbox_policy(review):
    client, _, file, _ = review
    page = "<!doctype html>\n<html lang=en><head><title>t</title></head><p><img src=plot.png>"
    file.write_text(page)
    (file.parent / "plot.png").write_bytes(b"abc")
    res = await client.get(VIEW, params={"path": REF, "rev": "x"}, headers=AUTH)
    assert res.status == 200
    assert res.headers["Content-Type"] == "text/html; charset=utf-8"
    head = "<!doctype html>\n<html lang=en><head>"
    script = "<script>" + OVERLAY + "</script>"
    rest = page[len(head) :].replace("plot.png", "data:image/png;base64,YWJj")
    assert await res.text() == head + script + rest
    # The policy the document runs under; the Console's own framing ban must not apply.
    assert res.headers["Content-Security-Policy"] == VIEW_HEADERS["Content-Security-Policy"]
    assert res.headers["Content-Security-Policy"].startswith("sandbox allow-scripts; ")
    assert "frame-ancestors 'self'" in res.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" not in res.headers["Content-Security-Policy"]
    assert res.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert res.headers["Cache-Control"] == "no-store"
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    # The URL names the file; it must not leave in a Referer.
    assert res.headers["Referrer-Policy"] == "no-referrer"


async def test_view_refuses_what_the_comment_api_refuses(review):
    client, _, file, _ = review
    assert (await client.get(VIEW, params={"path": REF})).status == 401
    for path in [REF.replace("/42/", "/0/"), REF.replace(".html", ".txt"), "a.html", ""]:
        assert (await client.get(VIEW, params={"path": path}, headers=AUTH)).status == 404
    assert (await client.get(VIEW, headers=AUTH)).status == 404
    file.write_bytes(b"x" * (10 * 1024 * 1024 + 1))
    assert (await client.get(VIEW, params={"path": REF}, headers=AUTH)).status == 413
    file.write_bytes(b"x\xff")
    res = await client.get(VIEW, params={"path": REF}, headers=AUTH)
    assert (await res.text()).endswith("</script>x\ufffd")


@pytest.mark.parametrize(
    ("page", "at"),
    [
        ("<p>x", 0),
        ("\ufeff<!DOCTYPE html><p>x", len("\ufeff<!DOCTYPE html>")),
        ("<!doctype html><!-- c --> <HTML a='>'>\n<head\tid=x>t", 50),
        ("<html><head>t", len("<html><head>")),
        # Ambiguous markup falls back to the doctype boundary.
        ("<!doctype html><head <b>", len("<!doctype html>")),
        ("<!doctype html><p><head>", len("<!doctype html>")),
        ("<!-- <head> --><p>", 0),
    ],
)
def test_insert_overlay_placement(page, at):
    assert insert_overlay(page, "o()") == page[:at] + "<script>o()</script>" + page[at:]


def test_overlay_cannot_leave_script_data_state():
    # Either sequence would let the reviewed page's markup end or reopen the overlay script.
    assert "</script" not in OVERLAY.lower() and "<!--" not in OVERLAY
    with pytest.raises(ValueError):
        insert_overlay("<p>", "a('</SCRIPT>')")
    with pytest.raises(ValueError):
        insert_overlay("<p>", "a('<!--')")
