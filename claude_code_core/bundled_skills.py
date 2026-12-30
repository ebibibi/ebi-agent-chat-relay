"""Skills that ship inside the package (#2778).

They live in a Claude Code plugin directory next to this file. Claude Code and pi are pointed at
it on every start, so nothing is copied into a user's own skill folders and an update of the
package updates the skills. Codex has no option for that; it reads the same text from the relay
(``GET /api/skills/<name>``).
"""

from __future__ import annotations

from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent / "agent_plugin"
SKILLS_DIR = PLUGIN_DIR / "skills"


def _shipped() -> dict[str, Path]:
    return {path.parent.name: path for path in SKILLS_DIR.glob("*/SKILL.md")}


def skill_names() -> list[str]:
    """Names of the shipped skills. Empty when the package was installed without them."""
    return sorted(_shipped())


def read_skill(name: str) -> str | None:
    """The text of one shipped skill, or None. *name* only selects; no path is built from it."""
    path = _shipped().get(name)
    return path.read_text(encoding="utf-8") if path is not None else None
