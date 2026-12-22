"""Tests for backend-aware autocomplete on /model and /effort.

The old Claude-only ``/model-set`` / ``/effort-set`` commands (which hardcoded
Claude model choices) were removed in favour of the backend-aware ``/model`` and
``/effort`` commands. Those take free-text values; this module verifies the
autocomplete surfaces the *active backend's* suggestions so Codex users see
Codex models/efforts, not Claude ones.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import discord
import pytest

from claude_discord import model_catalog
from claude_discord.backend_options import (
    SUGGESTED_MODELS,
    VALID_EFFORTS,
)
from claude_discord.backend_settings import ALL_BACKENDS
from claude_discord.console import commands as console
from tests.backend_helpers import make_backend_command


@pytest.fixture(autouse=True)
def _offline_model_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the suite off the network: discovery degrades to the static list.

    Live discovery has its own tests in ``test_model_catalog.py``; here we only
    care that the autocomplete surfaces whatever it is handed.
    """

    async def _fallback_only(*, fallback: list[tuple[str, str]]) -> list[tuple[str, str]]:
        return fallback

    monkeypatch.setattr(model_catalog, "claude_model_choices", _fallback_only)
    # Codex discovery reads the host's own ~/.codex catalog, so leaving it on
    # would make these assertions depend on whoever ran the suite.
    monkeypatch.setenv("CCDB_MODEL_DISCOVERY", "0")


def _thread_interaction(thread_id: int) -> MagicMock:
    interaction = MagicMock()
    thread = MagicMock(spec=discord.Thread)
    thread.id = thread_id
    interaction.channel = thread
    return interaction


def _channel_interaction() -> MagicMock:
    interaction = MagicMock()
    interaction.channel = MagicMock()  # not a discord.Thread
    return interaction


class TestModelAutocomplete:
    async def test_claude_backend_suggests_claude_models(self, backend_settings) -> None:
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        choices = await cog._model_name_autocomplete(interaction, "")

        values = {c.value for c in choices}
        assert {"haiku", "sonnet", "opus", "fable"} <= values
        # No Codex models leaked in.
        assert not any(v.startswith("gpt-") for v in values)

    async def test_claude_backend_surfaces_discovered_models(
        self, monkeypatch: pytest.MonkeyPatch, backend_settings
    ) -> None:
        """A model that shipped after this release must appear without a code change."""

        async def _discovered(*, fallback: list[tuple[str, str]]) -> list[tuple[str, str]]:
            return [("opus", "Claude Opus 5 (alias)"), ("claude-opus-5", "Claude Opus 5")]

        monkeypatch.setattr(model_catalog, "claude_model_choices", _discovered)
        cog, _ = make_backend_command(backend_settings)

        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        assert [c.value for c in choices] == ["opus", "claude-opus-5"]

    async def test_codex_backend_ignores_claude_discovery(
        self, monkeypatch: pytest.MonkeyPatch, backend_settings
    ) -> None:
        """Codex must never be handed Claude ids, discovered or otherwise."""

        async def _discovered(*, fallback: list[tuple[str, str]]) -> list[tuple[str, str]]:
            raise AssertionError("Claude discovery must not run for the Codex backend")

        monkeypatch.setattr(model_catalog, "claude_model_choices", _discovered)
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)

        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        assert {c.value for c in choices} == {m for m, _ in SUGGESTED_MODELS["codex"]}

    async def test_codex_backend_suggests_codex_models(self, backend_settings) -> None:
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        choices = await cog._model_name_autocomplete(interaction, "")

        values = {c.value for c in choices}
        expected = {m for m, _ in SUGGESTED_MODELS["codex"]}
        assert values == expected
        # No Claude models leaked in.
        assert "sonnet" not in values

    async def test_codex_backend_suggests_latest_codex_model_first(self, backend_settings) -> None:
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        choices = await cog._model_name_autocomplete(interaction, "")

        assert choices[0].value == "gpt-6-astra"

    async def test_codex_backend_surfaces_discovered_models(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, backend_settings
    ) -> None:
        """A Codex generation the CLI already knows must not need a ccdb release."""
        monkeypatch.delenv("CCDB_MODEL_DISCOVERY", raising=False)
        monkeypatch.setenv("CODEX_HOME", str(tmp_path))
        (tmp_path / "models_cache.json").write_text(
            json.dumps(
                {
                    "models": [
                        {
                            "slug": "gpt-7",
                            "display_name": "GPT-7",
                            "description": "Newer than this release",
                            "visibility": "list",
                            "priority": 1,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)

        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        assert [c.value for c in choices] == ["gpt-7"]

    async def test_filters_by_current_substring(self, backend_settings) -> None:
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        choices = await cog._model_name_autocomplete(interaction, "op")

        assert [c.value for c in choices] == ["opus"]

    async def test_thread_backend_drives_suggestions(self, backend_settings) -> None:
        await backend_settings.set_backend("codex", thread_id=42)
        cog, _ = make_backend_command(backend_settings)
        interaction = _thread_interaction(42)

        choices = await cog._model_name_autocomplete(interaction, "")

        values = {c.value for c in choices}
        assert values == {m for m, _ in SUGGESTED_MODELS["codex"]}

    async def test_caps_at_25_choices(self, monkeypatch, backend_settings) -> None:
        models = [(f"model-{i}", "x" * 110) for i in range(30)]

        async def discover(*, fallback):
            return models

        monkeypatch.setattr(model_catalog, "claude_model_choices", discover)
        cog, _ = make_backend_command(backend_settings)
        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        assert [c.value for c in choices] == [value for value, _ in models[:25]]
        assert all(len(c.name) == 100 for c in choices)
        assert await console.model_choices("claude") == [
            {"value": value, "label": label} for value, label in models
        ]

    async def test_console_falls_back_if_discovery_raises(self, monkeypatch) -> None:
        def fail(*, fallback):
            raise RuntimeError("unavailable")

        monkeypatch.setattr(model_catalog, "pi_model_choices", fail)
        assert await console.model_choices("pi") == [
            {"value": value, "label": label} for value, label in SUGGESTED_MODELS["pi"]
        ]


class TestEffortAutocomplete:
    @pytest.mark.parametrize("backend", ALL_BACKENDS)
    async def test_backend_levels(self, backend_settings, backend: str) -> None:
        await backend_settings.set_backend(backend)
        cog, _ = make_backend_command(backend_settings)
        choices = await cog._effort_level_autocomplete(_channel_interaction(), "")
        levels = [c.value for c in choices]
        assert set(levels) == VALID_EFFORTS.get(backend, frozenset())
        assert levels == console.effort_levels(backend)

    async def test_effort_filters_by_substring(self, backend_settings) -> None:
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        choices = await cog._effort_level_autocomplete(interaction, "min")

        assert [c.value for c in choices] == ["minimal"]


class TestPiModelAutocomplete:
    """The pi backend had no suggestions at all, so its model was unreachable."""

    async def test_pi_backend_suggests_pi_models(self, backend_settings) -> None:
        await backend_settings.set_backend("pi")
        cog, _ = make_backend_command(backend_settings)

        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        values = {c.value for c in choices}
        assert values == {m for m, _ in SUGGESTED_MODELS["pi"]}
        # No Claude aliases leaked in: pi resolves a bare alias by its own
        # ranking, which is not a choice ccdb makes for the operator.
        assert "sonnet" not in values

    async def test_pi_suggestions_are_fully_qualified(self, backend_settings) -> None:
        await backend_settings.set_backend("pi")
        cog, _ = make_backend_command(backend_settings)

        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        assert all("/" in c.value for c in choices)

    async def test_pi_backend_surfaces_discovered_models(
        self, monkeypatch: pytest.MonkeyPatch, backend_settings
    ) -> None:
        """A provider the operator added to ~/.pi must appear without a code change."""

        def _discovered(*, fallback: list[tuple[str, str]]) -> list[tuple[str, str]]:
            return [("ollama/gpt-oss:120b", "gpt-oss 120B")]

        monkeypatch.setattr(model_catalog, "pi_model_choices", _discovered)
        await backend_settings.set_backend("pi")
        cog, _ = make_backend_command(backend_settings)

        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        assert [c.value for c in choices] == ["ollama/gpt-oss:120b"]

    async def test_pi_backend_ignores_claude_discovery(
        self, monkeypatch: pytest.MonkeyPatch, backend_settings
    ) -> None:
        async def _discovered(*, fallback: list[tuple[str, str]]) -> list[tuple[str, str]]:
            raise AssertionError("Claude discovery must not run for the pi backend")

        monkeypatch.setattr(model_catalog, "claude_model_choices", _discovered)
        await backend_settings.set_backend("pi")
        cog, _ = make_backend_command(backend_settings)

        choices = await cog._model_name_autocomplete(_channel_interaction(), "")

        assert choices
