"""Add literal names without replacing hand-written patterns."""

import json
import secrets
from threading import Lock

from .mapping import write_private
from .rules import AnonymizationRules
from .session_config import SessionConfig

_lock = Lock()


def add_name(namespace: str, value: str, category: str) -> None:
    if (
        category not in ("person", "org")
        or not 1 <= len(value.strip()) <= 160
        or not value.isprintable()
    ):
        raise ValueError
    value = value.strip()
    with _lock:
        folder = SessionConfig.from_env().namespace_dir(namespace)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = folder / "rules.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"builtins": []}
        if not isinstance(data, dict) or not isinstance(data.setdefault("terms", []), list):
            raise ValueError
        for term in data["terms"]:
            if term == value or isinstance(term, dict) and term.get("value") == value:
                raise ValueError
        data["terms"].append({"value": value, "category": category})
        AnonymizationRules.from_dict(data)
        tmp = folder / secrets.token_hex(16)
        try:
            write_private(tmp, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
