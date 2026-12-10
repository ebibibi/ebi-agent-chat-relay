"""Whether the goal tree preview (ADR-0042) is on, and the Console setting that turns it on.

The preview is on when the operator sets ``CCDB_CONSOLE_GOAL_TREE`` (it then cannot be turned
off from the Console) or when a person turned it on in the Console's development preview panel.
The person's choice lives in the settings table, so it applies at once without a restart.

Off is the default and the safe answer: a missing settings store, a value other than ``on`` and
an unreadable table all read as off, so nobody gets the preview without asking for it.
"""

from __future__ import annotations

import logging
from typing import Any

from . import goal_tree as gt

__all__ = ["SETTING_KEY", "active", "choose", "status"]

logger = logging.getLogger(__name__)

#: Settings-table key of the person's choice: ``on`` or ``off``; absent = off.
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
        return None
    if value is None:
        return None
    return str(value).strip().lower() == "on"


async def active(repo: Any) -> bool:
    """Whether the preview is on for this deployment right now."""
    return gt.enabled() or bool(await _chosen(repo))


async def status(repo: Any) -> dict[str, Any]:
    """``{"enabled", "forced", "chosen", "store"}`` for the Console's preview panel."""
    forced = gt.enabled()
    chosen = await _chosen(repo)
    return {
        "enabled": forced or bool(chosen),
        "forced": forced,
        "chosen": chosen,
        "store": _usable(repo),
    }


async def choose(repo: Any, on: bool) -> None:
    """Store the person's choice. Raises ``RuntimeError`` without a settings store."""
    if not _usable(repo) or not callable(getattr(repo, "set", None)):
        raise RuntimeError("this deployment has no settings store")
    await repo.set(SETTING_KEY, "on" if on else "off")
