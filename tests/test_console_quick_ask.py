"""Ephemeral Console questions."""

from unittest.mock import AsyncMock

import pytest

from tests.console_sessions import AUTH, WRITE
from tests.console_sessions import env as env

URL = "/console/api/quick-ask"


@pytest.mark.parametrize(
    "body",
    [
        {"question": "Hi", "model": "--tools"},
        {"question": "Hi", "model": []},
        {"question": "  "},
        {"question": "x" * 2001},
        {"question": "Hi", "history": [{"answer": "a"}]},
        {"question": "Hi", "history": [{"question": "q", "answer": "a"}] * 5},
    ],
)
async def test_invalid(env, body):
    assert (await env.client.post(URL, headers=WRITE, json=body)).status == 400


async def test_claude_failure(env, monkeypatch):
    monkeypatch.setattr("claude_discord.console.quick_ask.ask_model", AsyncMock(return_value=None))
    response = await env.client.post(URL, headers=WRITE, json={"question": "Hi"})
    assert response.status == 502
    assert (await response.json())["error"]


async def test_ask(env, monkeypatch):
    fake = AsyncMock(return_value=" Paris ")
    monkeypatch.setattr("claude_discord.console.quick_ask.ask_model", fake)
    body = {"question": "Capital?", "history": [{"question": "Which country?", "answer": "France"}]}
    assert (await env.client.post(URL, headers=AUTH, json=body)).status == 403
    response = await env.client.post(URL, headers=WRITE, json=body)
    assert await response.json() == {"answer": "Paris"}
    assert "France" in fake.call_args.args[0]
    assert fake.call_args.kwargs["model"] == "haiku"
    assert fake.call_args.kwargs["web_search"]
    assert not env.runs
