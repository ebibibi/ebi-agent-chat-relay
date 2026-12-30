"""The inspector must never call text clean that it did not fully inspect (#2585)."""

from __future__ import annotations

import io
import json

import pytest

from claude_code_core.privacy import (
    AnonymizationRules,
    Anonymizer,
    AuditLog,
    InspectionPolicy,
    InspectionResult,
    LocalLlmInspector,
    MappingStore,
    PrivacyGateway,
    Suspect,
    inspector,
    local_llm,
)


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


@pytest.mark.parametrize("reported", ["fabrikam  ltd", "FABRIKAM LTD", "Ｆａｂｒｉｋａｍ Ltd"])
async def test_a_name_reported_in_another_spelling_is_mapped_back_to_the_text(
    monkeypatch, reported
):
    _stub(monkeypatch, lambda _sent: json.dumps({"suspects": [reported]}))
    result = await LocalLlmInspector().inspect("call Fabrikam Ltd today")
    assert [s.value for s in result.suspects] == ["Fabrikam Ltd"]


async def test_terms_past_the_adoption_limit_still_block():
    names = [f"Fabrikam{chr(65 + i // 26)}{chr(65 + i % 26)}" for i in range(40)]

    class Inspector:
        model = "fake"

        async def inspect(self, text: str) -> InspectionResult:
            return InspectionResult(suspects=tuple(Suspect(n) for n in names if n in text))

    gateway = PrivacyGateway(
        anonymizer=Anonymizer(rules=AnonymizationRules.from_dict({}), store=MappingStore()),
        inspector=Inspector(),  # type: ignore[arg-type]
        policy=InspectionPolicy.ADOPT,
        audit=AuditLog(None),
    )
    outcome = await gateway.guard(" ".join(names))
    assert not outcome.allowed


@pytest.mark.parametrize(
    ("window", "count", "fits"),
    [
        (32768, {"prompt_eval_count": 3200}, True),
        (32768, {"prompt_eval_count": 16384}, False),
        (2048, {"prompt_eval_count": 2048}, False),
        (2048, {}, False),
        (32768, {}, True),
    ],
)
async def test_a_prompt_the_model_may_have_cut_is_not_clean(monkeypatch, window, count, fits):
    sent: dict = {}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_: object) -> None:
            return None

    def fake_urlopen(request, timeout):
        if request.full_url.endswith("/api/show"):
            return Response(json.dumps({"model_info": {"x.context_length": window}}).encode())
        sent.update(json.loads(request.data))
        body = {"message": {"content": '{"suspects": []}'}, **count}
        return Response(json.dumps(body).encode())

    monkeypatch.setattr(local_llm.urllib.request, "urlopen", fake_urlopen)
    local_llm._model_window.cache_clear()
    result = await LocalLlmInspector().inspect("Fabrikam called" + " x" * 3000)
    local_llm._model_window.cache_clear()
    assert sent["options"]["num_ctx"] > 12000
    assert result.available is fits


async def test_every_spelling_of_a_reported_name_is_reported(monkeypatch):
    _stub(monkeypatch, lambda _sent: json.dumps({"suspects": ["Fabrikam"]}))
    result = await LocalLlmInspector().inspect("Fabrikam, FABRIKAM and fabrikam")
    assert [s.value for s in result.suspects] == ["Fabrikam", "FABRIKAM", "fabrikam"]


@pytest.mark.parametrize("written", ["ガゼル商会", "ｶﾞｾﾞﾙ商会", "カ\u3099セ\u3099ル商会"])
async def test_voiced_kana_are_found_in_every_encoding(monkeypatch, written):
    _stub(monkeypatch, lambda _sent: json.dumps({"suspects": ["ガゼル商会"]}))
    result = await LocalLlmInspector().inspect(f"{written}様")
    assert [s.value for s in result.suspects] == [written]
