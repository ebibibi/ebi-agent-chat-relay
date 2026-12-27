"""The inspector must never call text clean that it did not fully inspect (#2585)."""

from __future__ import annotations

import json

import pytest

from claude_code_core.privacy import LocalLlmInspector, inspector


def _stub(monkeypatch: pytest.MonkeyPatch, reply) -> list[str]:
    seen: list[str] = []

    async def fake_chat_json(*, user: str, max_chars: int = 12000, **_: object) -> str:
        sent = user[:max_chars]
        seen.append(sent)
        return reply(sent)

    monkeypatch.setattr(inspector, "chat_json", fake_chat_json)
    return seen


def _report_if_present(name: str):
    def reply(sent: str) -> str:
        found = [{"value": name, "kind": "org"}] if name in sent else []
        return json.dumps({"suspects": found})

    return reply


async def test_a_name_past_the_model_limit_is_still_found(monkeypatch):
    seen = _stub(monkeypatch, _report_if_present("Fabrikam"))
    result = await LocalLlmInspector().inspect("x" * 12000 + " Fabrikam")
    assert [s.value for s in result.suspects] == ["Fabrikam"]
    assert len(seen) > 1


async def test_a_name_across_a_chunk_boundary_is_found(monkeypatch):
    _stub(monkeypatch, _report_if_present("Fabrikam"))
    for offset in range(90, 102):
        result = await LocalLlmInspector(max_chars=100).inspect("x" * offset + "Fabrikam" * 1)
        assert not result.clean, offset


async def test_the_same_name_in_two_chunks_is_reported_once(monkeypatch):
    _stub(monkeypatch, _report_if_present("Fabrikam"))
    text = "Fabrikam" + "x" * 12000 + "Fabrikam"
    result = await LocalLlmInspector().inspect(text)
    assert len(result.suspects) == 1


@pytest.mark.parametrize(
    "reply",
    [
        "I see Fabrikam in there.",
        "",
        "{}",
        '{"suspects": "Fabrikam"}',
        '{"suspects": null}',
        '{"suspects": [42]}',
        '{"suspects": [{"name": "Fabrikam"}]}',
    ],
)
async def test_an_unusable_reply_is_not_clean(monkeypatch, reply):
    _stub(monkeypatch, lambda _sent: reply)
    result = await LocalLlmInspector().inspect("Fabrikam called")
    assert not result.available
    assert not result.clean


async def test_one_unusable_chunk_makes_the_whole_inspection_unavailable(monkeypatch):
    replies = iter(['{"suspects": []}', "not json"])
    _stub(monkeypatch, lambda _sent: next(replies))
    result = await LocalLlmInspector(max_chars=1000).inspect("y" * 1500)
    assert not result.available
