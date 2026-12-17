"""Load the standalone example like an operator, using only temporary Console data."""

import os
import shutil
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from claude_discord.console.board import ThreadSnapshot
from tests.test_console_boards import API, AUTH, WRITE, preview
from tests.test_console_boards import _close_pooled_connections as pooled
from tests.test_console_boards import console as board_console
from tests.test_console_boards import repo as pages

close_connections = pooled
console = board_console
repo = pages
URL = API + "/pages/work-status/board"


@pytest.fixture(autouse=True)
def provider_directory(monkeypatch, tmp_path):
    directory = tmp_path / "providers"
    directory.mkdir()
    source = Path(__file__).parents[1] / "examples/work-status/work_status.py"
    shutil.copy(source, directory)
    monkeypatch.setenv("CCDB_BOARD_PROVIDERS_DIR", str(directory))


@pytest.fixture
async def installed(console):
    server = console.console_server
    assert "work-status" in server.providers.providers
    assert (await console.get(URL, headers=AUTH)).status == 404
    await preview(console, True)
    return server


async def read(console, language="en"):
    response = await console.get(URL + "?lang=" + language, headers=AUTH)
    assert response.status == 200, await response.text()
    board = (await response.json())["board"]
    assert board["state"] == "ready"
    return board


async def test_empty_and_capture(console, installed):
    assert "No open work" in str(await read(console))
    assert "作業はありません" in str(await read(console, "ja"))
    response = await console.post(
        API + "/items", headers=WRITE, json={"title": "Plan", "note": "PRIVATE"}
    )
    assert response.status == 201
    board = await read(console)
    assert "Plan" in str(board) and "/#focus/c" in str(board)
    assert "PRIVATE" not in str(board)


async def test_limits_and_privacy(console, installed, monkeypatch):
    items = [
        dict(
            id=f"t{i}",
            thread_id=str(i),
            status="waiting",
            title="Task " + str(i),
            last_activity_at=f"2026-01-01T00:{i // 60:02}:{i % 60:02}Z",
            note="PRIVATE",
        )
        for i in range(1, 1101)
    ]
    items.extend(
        [
            items[-1],
            dict(id="t2000", status="done", title="PRIVATE"),
            dict(id="t2001", status="standing", title="PRIVATE"),
            dict(id="t2002", status="someday", title="PRIVATE"),
            dict(id="t2003", status="review", decision_deferred=True, title="Later"),
            dict(id="t2004", status="candidate", title="Check"),
            dict(id="t2005", status="idle", awaiting_job=True, title="Build"),
            dict(id="t2006", status="action", title="Sign"),
            dict(id="t2007", status="error", title="Retry"),
            dict(id="t2008", status="idle", queued=True, title="Next"),
            dict(id="t2009", status="idle", title="Stopped"),
            dict(id="t2010", status="review", title="Review"),
            dict(id="t2011", status="running", title="Run", cards=["PRIVATE"] * 2),
        ]
    )
    monkeypatch.setattr(installed, "_board_items", AsyncMock(return_value=items))
    board = await read(console)
    assert "PRIVATE" not in str(board)
    assert installed.providers.counts["work-status"] == 1109
    groups = {s["id"]: s for s in board["sections"]}
    assert "1100" in groups["waiting"]["title"]
    links = groups["waiting"]["widgets"][0]["items"]
    assert len(links) == 30 and links[0]["url"] == "/#focus/t1100"
    assert "Later" in str(groups["later"])
    assert "Build" in str(groups["job"])
    assert str(board).count("/#focus/t2011") == 1


async def test_threads(console, installed, monkeypatch):
    snapshots = [ThreadSnapshot(41, "❓ Choose a date"), ThreadSnapshot(42, "Compile report")]
    monkeypatch.setattr(installed, "_thread_snapshots", AsyncMock(return_value=snapshots))
    monkeypatch.setattr(installed.api, "_running_thread_ids", lambda: {42})
    board = await read(console, "ja")
    assert "判断待ち" in str(board) and "実行中" in str(board)
    if os.environ.get("WORK_STATUS_SHOTS"):
        await check_browser(console, Path(os.environ["WORK_STATUS_SHOTS"]))


async def check_browser(console, directory):
    from playwright.async_api import async_playwright

    root = str(console.make_url("/"))

    async def local(route):
        if route.request.url.startswith(root):
            await route.continue_(headers={**route.request.headers, **AUTH})
        else:
            await route.abort()

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        for width, height, locale, target in [(1366, 850, "en-US", 41), (390, 844, "ja-JP", 42)]:
            page = await browser.new_page(viewport=dict(width=width, height=height), locale=locale)
            await page.route("**/*", local)
            page.set_default_timeout(6000)
            await page.goto(root + "#page/work-status")
            link = page.locator(f'#page-board a[href="/#focus/t{target}"]')
            await link.wait_for()
            await page.screenshot(path=directory / f"{width}.png")
            assert await page.evaluate("document.body.scrollWidth <= innerWidth")
            await link.click()
            await page.wait_for_url(root + f"#focus/t{target}")
            await page.close()
        await browser.close()
