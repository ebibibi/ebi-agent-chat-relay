"""The Console's model picker uses the same discovery as Discord ``/model`` (#1834)."""

from __future__ import annotations

import pytest

from claude_discord.cogs.backend_command import SUGGESTED_MODELS
from claude_discord.console import commands


async def test_antigravity_models_come_from_agy(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _discovered(*, fallback: list[tuple[str, str]]) -> list[tuple[str, str]]:
        assert fallback == SUGGESTED_MODELS["antigravity"]
        return [("gemini-4-hydrogen-high", "Gemini 4 Hydrogen (High)")]

    monkeypatch.setattr(commands, "antigravity_model_choices", _discovered)

    assert await commands.model_choices("antigravity") == [
        {"value": "gemini-4-hydrogen-high", "label": "Gemini 4 Hydrogen (High)"}
    ]


async def test_antigravity_discovery_error_keeps_the_static_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _broken(*, fallback: list[tuple[str, str]]) -> list[tuple[str, str]]:
        raise RuntimeError("boom")

    monkeypatch.setattr(commands, "antigravity_model_choices", _broken)

    choices = await commands.model_choices("antigravity")

    assert [c["value"] for c in choices] == [v for v, _ in SUGGESTED_MODELS["antigravity"]]
