"""Stable tree layout, retaining the original setting key and API for older clients."""

from __future__ import annotations

import logging
import os
from typing import Any

from . import goal_tree as gt

__all__ = ["SETTING_KEY", "active", "choose", "status"]

logger = logging.getLogger(__name__)

#: Settings-table key of the person's choice: ``on`` or ``off``; absent = use deployment default.
SETTING_KEY = "console.preview.goal_tree"


def _usable(repo: Any) -> bool:
    return repo is not None and callable(getattr(repo, "get", None))


async def _chosen(repo: Any) -> bool | None:
    """The choice stored in the Console, or ``None`` when nobody chose (or it cannot be read)."""
    if not _usable(repo):
        return None
    try:
        value = await repo.get(SETTING_KEY)
    except Exception:
        logger.exception("goal tree preview: cannot read the Console setting")
        return False
    if value is None:
        return None
    return str(value).strip().lower() == "on"


async def active(repo: Any) -> bool:
    """An explicit on forces the tree. A saved choice overrides the fallback layout."""
    return (await status(repo))["enabled"]


async def status(repo: Any) -> dict[str, Any]:
    """``{"enabled", "forced", "chosen", "store"}`` for the Console's preview panel."""
    forced = gt.enabled()
    chosen = await _chosen(repo)
    return {
        "enabled": forced
        or (chosen if chosen is not None else not os.getenv(gt.SWITCH_ENV, "").strip()),
        "forced": forced,
        "chosen": chosen,
        "store": _usable(repo),
    }


async def choose(repo: Any, on: bool) -> None:
    """Store the person's choice. Raises ``RuntimeError`` without a settings store."""
    if not _usable(repo) or not callable(getattr(repo, "set", None)):
        raise RuntimeError("this deployment has no settings store")
    await repo.set(SETTING_KEY, "on" if on else "off")
