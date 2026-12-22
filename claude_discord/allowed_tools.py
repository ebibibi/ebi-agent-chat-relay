"""Allowed-tool settings shared by the launcher, Discord and text commands."""

from __future__ import annotations

SETTING_ALLOWED_TOOLS = "allowed_tools"
KNOWN_TOOLS: list[str] = [
    "Bash",
    "Read",
    "Write",
    "Edit",
    "Glob",
    "Grep",
    "WebFetch",
    "WebSearch",
    "NotebookEdit",
]


def parse_tool_list(raw: str) -> list[str]:
    """Keep order and duplicates. A stored empty list is distinct from no override."""
    return [tool.strip() for tool in raw.split(",") if tool.strip()]
