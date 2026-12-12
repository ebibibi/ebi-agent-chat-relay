"""How the Console first shows the controls that exist because of how LLMs work (#1760).

The thread view folds the backend / model / effort pickers into one "🤖 Auto: …" line; the
context-window percentage and the usage strip are never folded (#1938). Each browser remembers
whether the person opened it; this module only decides what a browser that has
never chosen starts with.

``CCDB_CONSOLE_AI_DETAILS``:

* unset / ``folded`` — fold them (the default; a new person sees one line, not six controls)
* ``open`` — show them all, as the Console did before #1760 (an operator whose users all tune
  models every day)

Anything else is logged and treated as unset, so a typo never hides or breaks the page.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping

logger = logging.getLogger(__name__)

AI_DETAILS_ENV = "CCDB_CONSOLE_AI_DETAILS"
AI_DETAILS_FOLDED = "folded"
AI_DETAILS_OPEN = "open"
_CHOICES = frozenset({AI_DETAILS_FOLDED, AI_DETAILS_OPEN})


def ai_details_default(env: Mapping[str, str] | None = None) -> str:
    """``"folded"`` or ``"open"``: what a browser without its own choice starts with."""
    env = os.environ if env is None else env
    raw = (env.get(AI_DETAILS_ENV) or "").strip().lower()
    if not raw:
        return AI_DETAILS_FOLDED
    if raw not in _CHOICES:
        logger.warning(
            "console: %s=%r is not one of %s; folding the AI details",
            AI_DETAILS_ENV,
            raw[:40],
            ", ".join(sorted(_CHOICES)),
        )
        return AI_DETAILS_FOLDED
    return raw


def ui_defaults(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """The operator's display defaults, as ``GET /api/me`` returns them under ``ui``."""
    return {"ai_details": ai_details_default(env)}
