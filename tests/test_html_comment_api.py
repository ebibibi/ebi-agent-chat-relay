"""Exercise the HTML comment control plane through the registered HTTP routes."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.database.html_comment_repo import HtmlCommentRepository
from claude_discord.ext.api_server import ApiServer

PATH = "/console/api/files/42/" + "a" * 32 + "/report.html"
API = "/api/html-comments"
REPLY = {"thread_id": 42, "text": " Updated "}


@pytest.fixture
async def api(tmp_path):
    repo = HtmlCommentRepository(str(tmp_path / "comments.db"))
    await repo.init_db()
    server = ApiServer(repo=MagicMock(), bot=MagicMock(), html_comment_repo=repo)
    settings = SimpleNamespace(get=AsyncMock(return_value="on"))
    server.components = SimpleNamespace(backend_settings=SimpleNamespace(repo=settings))
    async with TestClient(TestServer(server.app)) as client:
        yield server, client


@pytest.fixture
async def url(api):
    server, _ = api
    anchor = {"kind": "text", "exact": "Title", "prefix": "", "suffix": "", "start": 0}
    comment = await server.html_comment_repo.create(42, PATH, anchor, "Edit", "reader")
    return f"{API}/{comment.id}/replies"


async def test_agent_reply_sets_needs_person(api, url):
    server, client = api
    response = await client.post(url, json=REPLY)
    assert response.status == 200
    comment = (await response.json())["comment"]
    assert comment["status"] == "needs_person"
    assert comment["replies"][-1]["role"] == "agent"
    assert comment["replies"][-1]["body"] == "Updated"
    listing = await client.get(API, params={"path": PATH})
    assert await listing.json() == {"comments": [comment]}
    server.components.backend_settings.repo.get.assert_awaited_with("console.preview.html_comments")


async def test_agent_reply_from_other_thread_is_403(api, url):
    _, client = api
    response = await client.post(url, json={**REPLY, "thread_id": 43})
    assert response.status == 403
    listing = await client.get(API, params={"path": PATH})
    assert len((await listing.json())["comments"][0]["replies"]) == 1


async def test_list_requires_commentable_path(api):
    _, client = api
    for path in ("", PATH.replace("/42/", "/0/"), PATH + ".txt"):
        assert (await client.get(API, params={"path": path})).status == 400


async def test_unavailable_without_repo_is_503(api, url):
    server, client = api
    server.html_comment_repo = None
    assert (await client.get(API, params={"path": PATH})).status == 503
    assert (await client.post(url, json=REPLY)).status == 503


@pytest.mark.parametrize("setting", ["off", None, OSError()])
async def test_preview_fails_closed(api, url, setting):
    server, client = api
    if setting is None:
        server.components = None
    else:
        get = server.components.backend_settings.repo.get
        if isinstance(setting, Exception):
            get.side_effect = setting
        else:
            get.return_value = setting
    for response in (await client.get(API), await client.post(url, data="invalid")):
        assert response.status == 404
        assert await response.json() == {"error": "Preview disabled"}


async def test_agent_reply_validation(api, url):
    _, client = api
    response = await client.post(url, json={"thread_id": True, "text": " "})
    assert response.status == 400
    error = (await response.json())["error"]
    assert "thread_id" in error and "text" in error
    assert (await client.post(url, data="invalid")).status == 400
    assert (await client.post(url, json=[])).status == 400
    assert (await client.post(f"{API}/missing/replies", json=REPLY)).status == 404
