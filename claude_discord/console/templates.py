"""Deployment overrides for the Console's reply templates."""

import logging
import os
from collections.abc import Mapping
from pathlib import Path

MAX_TEMPLATE_CHARS = 4000


def template_override(
    env: Mapping[str, str] | None, key: str, logger: logging.Logger, label: str
) -> str | None:
    """Read on every request so edits to a configured file take effect immediately."""
    env = os.environ if env is None else env
    path = (env.get(key) or "").strip()
    if not path:
        return None
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        logger.warning("%s: %s=%s is not readable; using the built-in template", label, key, path)
        return None
    return text[:MAX_TEMPLATE_CHARS] + "\n" if text else None
