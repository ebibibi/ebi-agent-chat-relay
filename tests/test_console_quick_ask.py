"""The Ask AI window: gated by its preview, starting a thread on the picked AI."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord.console import quick_ask
from tests.console_sessions import AUTH, WRITE
from tests.console_sessions import env as env

URL = "/console/api/quick-ask"
PREVIEW = "/console/api/preview/quick-ask"


class Settings(dict):
    async def get(self, key):
        return super().get(key)

    async def set(self, key, value):
        self[key] = value


@pytest.fixture(autouse=True)
def store(env):
    env.console.api.components = SimpleNamespace(backend_settings=SimpleNamespace(repo=Settings()))


@pytest.fixture
async def on(env):
    assert (await env.client.post(PREVIEW, headers=WRITE, json={"enabled": True})).status == 200
    return env


async def test_off_by_default(env):
    assert not (await (await env.client.get(PREVIEW, headers=AUTH)).json())["enabled"]
    assert (await env.client.get(URL + "/ai", headers=AUTH)).status == 404
    assert (await env.client.post(PREVIEW, headers=AUTH, json={"enabled": True})).status == 403
    await env.client.post(PREVIEW, headers=WRITE, json={"enabled": True})
    assert (await env.client.get(URL + "/ai", headers=AUTH)).status == 200
    await env.client.post(PREVIEW, headers=WRITE, json={"enabled": False})
    assert (await env.client.get(URL + "/ai", headers=AUTH)).status == 404
    # The one-shot answer is gone: the window talks to an ordinary thread.
    assert (await env.client.post(URL, headers=WRITE, json={"question": "Hi"})).status == 404


async def test_catalog(env, on, monkeypatch):
    monkeypatch.setattr(
        quick_ask, "model_choices", AsyncMock(return_value=[{"value": "m", "label": "M"}])
    )
    data = await (await env.client.get(URL + "/ai", headers=AUTH)).json()
    assert data["backends"] == ["claude", "codex", "pi", "antigravity"]
    assert (data["backend"], data["model"], data["models"]) == (
        "claude",
        "haiku",
        [{"value": "m", "label": "M"}],
    )
    data = await (await env.client.get(URL + "/ai?backend=antigravity", headers=AUTH)).json()
    assert data["model"] is None and "high" in data["efforts"]
    assert (await env.client.get(URL + "/ai?backend=local", headers=AUTH)).status == 400


async def test_first_question_starts_on_the_chosen_ai(env, monkeypatch):
    from tests.console_sessions import settle

    settings = SimpleNamespace(pin_thread=AsyncMock())
    monkeypatch.setattr(env.console, "_backend_settings", lambda: settings)
    bad = {"title": "Q", "start": True, "ai": {"backend": "claude", "model": "-p x"}}
    assert (await env.client.post("/console/api/items", headers=WRITE, json=bad)).status == 400
    ai = {"backend": "antigravity", "model": "gemini-helium-low"}
    body = {"title": "Q", "note": "quoted", "start": True, "ai": ai}
    response = await env.client.post("/console/api/items", headers=WRITE, json=body)
    assert response.status == 201
    await settle(env.host)
    key = int((await response.json())["item"]["thread_id"])
    settings.pin_thread.assert_awaited_once_with(
        key, "antigravity", "gemini-helium-low", None, None
    )
    assert len(env.runs) == 1


async def test_window_follows_its_thread(env, monkeypatch):
    """What the window reads: the question as human, the answer as agent, replies in turn."""
    from tests.console_sessions import settle

    settings = SimpleNamespace(pin_thread=AsyncMock())
    monkeypatch.setattr(env.console, "_backend_settings", lambda: settings)
    body = {"title": "France?", "note": "Capital only.", "start": True, "ai": {"backend": "claude"}}
    created = await env.client.post("/console/api/items", headers=WRITE, json=body)
    item = (await created.json())["item"]["id"]
    await settle(env.host)
    url = f"/console/api/items/{item}/messages?limit=50"
    kinds = [
        (m["kind"], m["content"])
        for m in (await (await env.client.get(url, headers=AUTH)).json())["messages"]
    ]
    assert kinds == [
        ("human", "France?\n\nCapital only."),
        ("agent", "answer to: France?\n\nCapital only."),
    ]
    reply = await env.client.post(
        f"/console/api/items/{item}/reply", headers=WRITE, json={"text": "And?"}
    )
    assert reply.status == 202
    await settle(env.host)
    messages = (await (await env.client.get(url, headers=AUTH)).json())["messages"]
    assert [m["kind"] for m in messages] == ["human", "agent", "human", "agent"]
    assert (await env.client.get("/console/api/items/t999999/messages", headers=AUTH)).status == 404
