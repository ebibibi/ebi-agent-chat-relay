"""Model suggestions and effort levels shared by Discord and the Console."""

from __future__ import annotations

from claude_code_core.antigravity_runner import VALID_AGY_EFFORTS
from claude_code_core.codex_runner import VALID_CODEX_EFFORTS
from claude_code_core.pi_runner import VALID_PI_THINKING

from . import model_catalog

VALID_EFFORTS: dict[str, frozenset[str]] = {
    "claude": frozenset({"low", "medium", "high", "xhigh", "max"}),
    "codex": VALID_CODEX_EFFORTS,
    "local": VALID_CODEX_EFFORTS,
    # pi calls this "thinking" and includes an explicit "off".
    "pi": VALID_PI_THINKING,
    "antigravity": VALID_AGY_EFFORTS,
}

# Derive each backend's menu from the levels its runner accepts.
_EFFORT_SCALE = ("off", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")
EFFORT_ORDER = {
    backend: [level for level in _EFFORT_SCALE if level in valid]
    for backend, valid in VALID_EFFORTS.items()
}


def effort_levels(backend: str) -> list[str]:
    """Give each caller its own list in menu order."""
    return list(EFFORT_ORDER.get(backend) or sorted(VALID_EFFORTS.get(backend, frozenset())))


# Suggestions only: the model fields remain free text.
SUGGESTED_MODELS: dict[str, list[tuple[str, str]]] = {
    "claude": [
        ("haiku", "fastest, cheapest (alias — newest Haiku)"),
        ("sonnet", "balanced (alias — newest Sonnet)"),
        ("opus", "most capable (alias — newest Opus)"),
        ("fable", "token-efficient frontier (alias — newest Fable)"),
    ],
    # Fallback only — the live list comes from the Codex CLI's own catalog
    # (codex_model_choices). Kept short and generation-current so a host that
    # has never run the CLI still sees something selectable.
    "codex": [
        ("gpt-6-astra", "GPT-6-Astra — most capable"),
        ("gpt-5.6-sol", "GPT-5.6-Sol"),
        ("gpt-5.5", "GPT-5.5"),
    ],
    "local": [
        ("gpt-oss:120b", "gpt-oss 120B (tool use, needs real VRAM)"),
        ("qwen3.5:35b", "Qwen3.5 35B"),
    ],
    # Fallback only — the live list comes from pi's own on-disk catalog
    # (pi_model_choices), which is the only place the operator's hand-declared
    # providers appear. Always fully qualified: pi's bare --model is a fuzzy
    # pattern, so an unqualified id lets pi pick the provider.
    "pi": [
        ("anthropic/claude-opus-5", "Claude Opus 5"),
        ("openai-codex/gpt-6-astra", "GPT-6-Astra"),
    ],
    # Fallback only — the live list comes from `agy models` (antigravity_model_choices).
    "antigravity": [
        ("gemini-4-hydrogen-xhigh", "Gemini 4 Hydrogen (XHigh)"),
        ("gemini-4-hydrogen-high", "Gemini 4 Hydrogen (High)"),
        ("gemini-4-hydrogen-medium", "Gemini 4 Hydrogen (Medium)"),
        ("gemini-4-hydrogen-low", "Gemini 4 Hydrogen (Low)"),
    ],
}


async def model_suggestions(backend: str) -> list[tuple[str, str]]:
    """Return unfiltered model IDs and descriptions before surface-specific formatting."""
    fallback = SUGGESTED_MODELS.get(backend, [])
    if backend == "claude":
        return await model_catalog.claude_model_choices(fallback=fallback)
    if backend == "codex":
        return model_catalog.codex_model_choices(fallback=fallback)
    if backend == "pi":
        return model_catalog.pi_model_choices(fallback=fallback)
    if backend == "antigravity":
        return await model_catalog.antigravity_model_choices(fallback=fallback)
    return fallback
