"""Workspace binding and response handling for threads started from Console content."""

import json
import logging
from typing import Any

from aiohttp import web


def capture_fields(title: str, note: str, path: str | None, reason: str) -> dict[str, Any]:
    """An explicitly chosen folder takes precedence over automatic placement."""
    fields: dict[str, Any] = {"title": title, "note": note}
    if path is not None:
        fields |= {
            "workspace_path": path,
            "workspace_source": "pinned",
            "workspace_reason": reason,
        }
    return fields


def started_item_id(response: web.Response, logger: logging.Logger, source: str) -> str | None:
    """Only a newly started thread may be linked to its source."""
    if response.status != 201:
        return None
    try:
        data = json.loads(response.text or "{}")
    except ValueError:
        logger.warning("console: a started %s answered without JSON", source)
        return None
    if not isinstance(data, dict):
        return None
    return (data.get("item") or {}).get("id")
