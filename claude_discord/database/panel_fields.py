"""Field rules shared by Console pages and switch groups."""

import re
from dataclasses import dataclass
from typing import Any

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")


@dataclass(frozen=True)
class PanelFields:
    error: type[ValueError]
    null_as_empty: bool = False

    def check_slug(self, slug: str) -> str:
        if not SLUG.fullmatch(slug):
            raise self.error("slug must be lowercase letters, digits and hyphens (at most 40)")
        return slug

    def object(self, body: Any, allowed: frozenset[str], what: str = "the body") -> dict[str, Any]:
        if not isinstance(body, dict):
            raise self.error(f"{what} must be a JSON object")
        unknown = sorted(set(body) - allowed)
        if unknown:
            raise self.error(f"unknown fields: {', '.join(unknown)}")
        return body

    def text(self, body: dict[str, Any], field: str, limit: int, *, required: bool = False) -> str:
        value = body.get(field, "")
        if value is None and self.null_as_empty:
            value = ""
        if not isinstance(value, str):
            raise self.error(f"{field} must be a string")
        text = value.strip()
        if required and not text:
            raise self.error(f"{field} is required")
        if len(text) > limit:
            raise self.error(f"{field} must be at most {limit} characters")
        return text
