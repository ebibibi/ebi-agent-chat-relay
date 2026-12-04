"""Which unanswered cards may proceed with their recommendation: the owner's scope list (#1478).

A decision card waits for the person. For some kinds of work that wait costs more than it
protects: the agent recommends a reversible choice ("write the draft, publish nothing") and the
card sits for days. The owner may list such kinds of work in advance, as *scopes*; a card that
names an approved scope in ``if_no_answer`` proceeds with its recommended option once its time
has passed.

Two rules hold regardless of configuration:

* **Off until the owner turns it on.** With no scope file and nothing switched on in the
  Console every card waits, as it always did. A file that cannot be read or fails validation
  turns the whole feature *off* (Console switches included), never on: the harm of a broken
  guard here is work proceeding without consent.
* **Silence never approves publishing, sending, payment, deletion or production changes.**
  A scope whose key names one of those is refused when the file is loaded, whatever the owner
  wrote, so a typo in the list cannot turn silence into consent for them.

The owner can switch scopes from the Console (#1759) instead of writing the file. The Console
offers only :data:`CATALOG`, a fixed list of reversible kinds of work, so nothing a browser
sends can add a scope. A switch stored in the settings table wins over the file for its key
(turning a file scope *off* is always allowed, it is the safe direction); scopes only the file
lists keep working and are shown read-only.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .database.settings_repo import SettingsRepository

logger = logging.getLogger(__name__)

ENV_FILE = "CCDB_DECISION_DEFAULTS_FILE"

_SCOPE_KEY = re.compile(r"^[A-Za-z0-9_.:-]{1,40}$")
_TOKEN = re.compile(r"[A-Za-z]+")
MAX_LABEL = 120

#: Words a scope key may not contain: silence is never consent for these.
FORBIDDEN_WORDS = frozenset(
    {
        "publish",
        "public",
        "send",
        "mail",
        "email",
        "post",
        "pay",
        "payment",
        "purchase",
        "billing",
        "charge",
        "delete",
        "remove",
        "destroy",
        "prod",
        "production",
        "release",
    }
)


class DefaultPolicyError(ValueError):
    """The scope file is not usable; the feature stays off."""


@dataclass(frozen=True)
class DefaultPolicy:
    """The approved scopes: key → the one-line description the owner approved."""

    scopes: dict[str, str] = field(default_factory=dict)


def forbidden_word(key: str) -> str | None:
    """The forbidden word *key* contains, if any (case-insensitive, per word)."""
    for token in _TOKEN.findall(key.lower()):
        if token in FORBIDDEN_WORDS:
            return token
    return None


def load_policy(path: str | os.PathLike[str]) -> DefaultPolicy:
    """Read and validate the scope file, or raise :class:`DefaultPolicyError`."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DefaultPolicyError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("scopes"), dict):
        raise DefaultPolicyError('the file must be {"scopes": {"<key>": {"label": "..."}}}')
    scopes: dict[str, str] = {}
    for key, entry in data["scopes"].items():
        if not isinstance(key, str) or not _SCOPE_KEY.match(key):
            raise DefaultPolicyError(f"scope key {key!r} must be 1-40 letters, digits or _.:-")
        word = forbidden_word(key)
        if word is not None:
            raise DefaultPolicyError(
                f"scope {key!r} names {word!r}: silence never approves publishing, sending, "
                "payment, deletion or production changes"
            )
        label = entry.get("label") if isinstance(entry, dict) else None
        if not isinstance(label, str) or not label.strip() or len(label) > MAX_LABEL:
            raise DefaultPolicyError(f"scope {key!r} needs a label of 1-{MAX_LABEL} characters")
        scopes[key] = label.strip()
    return DefaultPolicy(scopes=scopes)


def policy_from_env() -> DefaultPolicy | None:
    """The configured policy, or ``None`` (feature off) when unset or unusable."""
    path = os.environ.get(ENV_FILE, "").strip()
    if not path:
        return None
    try:
        policy = load_policy(path)
    except DefaultPolicyError as exc:
        logger.error("decision defaults are OFF: %s", exc)
        return None
    return policy if policy.scopes else None


#: The scopes the Console may switch on: reversible work only. Keys match the documented
#: example file, so an existing file and the Console agree on what ``drafts`` means.
CATALOG: dict[str, str] = {
    "drafts": "Write drafts, manuscripts, notes and documents; publish or send nothing",
    "readonly_checks": "Read-only investigation and checks: change no system",
}

#: Settings-table key of one Console switch: ``on`` or ``off``; absent = follow the file.
SETTING_PREFIX = "decision_defaults.scope."


def _file_policy() -> tuple[DefaultPolicy | None, str | None, bool]:
    """``(policy, error, configured)`` of the scope file. *error* set = the feature is off."""
    path = os.environ.get(ENV_FILE, "").strip()
    if not path:
        return None, None, False
    try:
        return load_policy(path), None, True
    except DefaultPolicyError as exc:
        logger.error("decision defaults are OFF: %s", exc)
        return None, str(exc), True


async def _switches(repo: SettingsRepository | None) -> dict[str, bool]:
    """The Console switches: catalog key → on/off. An unreadable switch reads as off."""
    if repo is None:
        return {}
    out: dict[str, bool] = {}
    for key in CATALOG:
        try:
            raw = await repo.get(SETTING_PREFIX + key)
        except Exception:
            logger.exception("decision defaults: cannot read the Console switch %s", key)
            # Unknown is not consent: an unreadable switch is off, even over the file.
            out[key] = False
            continue
        if raw in ("on", "off"):
            out[key] = raw == "on"
    return out


def _combine(file: DefaultPolicy | None, switches: dict[str, bool]) -> DefaultPolicy:
    file_scopes = file.scopes if file is not None else {}
    scopes = {k: v for k, v in file_scopes.items() if switches.get(k, True)}
    for key, on in switches.items():
        if on and key in CATALOG:
            scopes[key] = file_scopes.get(key, CATALOG[key])
    return DefaultPolicy(scopes=scopes)


async def resolve_policy(repo: SettingsRepository | None) -> DefaultPolicy | None:
    """The effective policy: the scope file and the Console switches, or ``None`` (off).

    A broken file turns everything off, the Console switches included: the file is the
    operator's word, and a guard that cannot be read is not consent.
    """
    file, error, _ = _file_policy()
    if error is not None:
        return None
    policy = _combine(file, await _switches(repo))
    return policy if policy.scopes else None


async def set_switch(repo: SettingsRepository, key: str, enabled: bool | None) -> None:
    """Switch catalog scope *key*; ``None`` removes the switch so the file decides again."""
    if key not in CATALOG:
        raise ValueError(f"{key!r} cannot be switched from the Console")
    if enabled is None:
        await repo.delete(SETTING_PREFIX + key)
    else:
        await repo.set(SETTING_PREFIX + key, "on" if enabled else "off")


async def status(repo: SettingsRepository | None) -> dict[str, Any]:
    """What the Console shows: each scope, whether it is on and what decided it."""
    file, error, configured = _file_policy()
    switches = await _switches(repo)
    file_scopes = file.scopes if file is not None else {}
    effective = {} if error is not None else _combine(file, switches).scopes
    rows: list[dict[str, Any]] = []
    for key, label in CATALOG.items():
        source = "console" if key in switches else ("file" if key in file_scopes else "default")
        rows.append(
            {
                "key": key,
                "label": file_scopes.get(key, label),
                "enabled": key in effective,
                "source": source,
                "switchable": True,
            }
        )
    rows.extend(
        {
            "key": key,
            "label": label,
            "enabled": key in effective,
            "source": "file",
            "switchable": False,
        }
        for key, label in file_scopes.items()
        if key not in CATALOG
    )
    return {
        "enabled": bool(effective),
        "scopes": rows,
        "file": {"configured": configured, "error": error},
        "store": repo is not None,
    }
