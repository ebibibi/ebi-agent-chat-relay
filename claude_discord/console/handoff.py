"""Read-only evidence of Workspace actions carried by a Console conversation."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date
from typing import Any

from .workspace import due_on

_MARK = re.compile(r"<!-- ccdb:([a-zA-Z0-9_-]+) -->")


def instruction(item_id: str) -> str:
    return (
        "For each new or explicitly handed-off Workspace TODO from this conversation, "
        f"include the literal <!-- ccdb:{item_id} --> on its task line before any deadline "
        "or recurrence suffix. Preserve existing markers. Never tag unrelated tasks."
    )


def summarize(entries: list[dict[str, Any]], items: list[dict[str, Any]]) -> dict[str, Any]:
    """An empty match is unknown. Count zero open only with positive row evidence."""
    rows = {item["id"]: [] for item in items}
    sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    for item in items:
        if (
            item.get("workspace_reason") == "task"
            and item.get("note")
            and item.get("workspace_path")
        ):
            sources[item["workspace_path"], item["note"]].add(item["id"])
    today = date.today()
    for entry in entries:
        tasks = entry["tasks"]
        # /workspace/run saves the entire source text in note. Titles are truncated.
        counts = Counter(t["text"] for t in tasks)
        for task in tasks:
            text = task["text"]
            ids = set(_MARK.findall(text)).intersection(rows)
            if counts[text] == 1:
                ids.update(sources.get((entry["path"], text), set()))
            if not ids:
                continue
            label = _MARK.sub("", text).strip()
            due = due_on(label, today)
            for key in ids:
                rows[key].append(
                    {
                        "path": entry["path"],
                        "file": entry["file"],
                        "line": task["line"],
                        "text": label,
                        "done": task["done"],
                        "due": due.isoformat() if due else None,
                    }
                )
    result = {}
    for key, tasks in rows.items():
        pending = [t for t in tasks if not t["done"]]
        result[key] = {
            "tasks": tasks,
            "open": len(pending) if tasks else None,
            "earliest": min((t["due"] for t in pending if t["due"]), default=None),
        }
    return result
