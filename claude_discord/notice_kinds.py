"""Where a notice goes, by what it asks of whom (``POST /api/notify`` ``kind``).

A notice without a conversation of its own used to land, one message each, in the
standing Notifications conversation. Things the person must do, failures an agent should
fix and plain news then share one feed, and the urgent one is buried. A sender now says
which it is:

- ``action``   — the person must act (an unanswered chat, a meeting in 20 minutes). Shown
  as a 📋 card on the secretary home; a newer notice with the same ``key`` replaces it.
- ``incident`` — an agent should investigate and fix it (a job failing repeatedly, a disk
  filling up). Opens an investigation thread; a repeat with the same ``key`` is added to
  that thread while it is open, at most once per cooldown.
- ``fyi``      — for information only. Kept and posted once a day as a single digest.

A notice without ``kind`` keeps the old behaviour. This module holds the parts that need
no I/O: parsing, the card, the prompts, the digest and the configuration.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, time
from typing import Any

from .decision_request import DecisionRequestSpec, Option

__all__ = [
    "FYI",
    "INCIDENT",
    "KINDS",
    "NOTICE_ORIGIN",
    "ACTION",
    "NoticeConfig",
    "NoticeError",
    "action_spec",
    "card_key",
    "digest_due",
    "digest_text",
    "incident_followup",
    "incident_prompt",
    "incident_thread_name",
    "parse_notice",
]

ACTION = "action"
INCIDENT = "incident"
FYI = "fyi"
KINDS = (ACTION, INCIDENT, FYI)

#: ``origin`` of the decision requests an ``action`` notice creates. A person's answer
#: to such a card closes it without starting a turn in the Notifications conversation.
NOTICE_ORIGIN = "notify"

MAX_KEY = 200
_CARD_KEY = re.compile(r"^[A-Za-z0-9_.:-]{1,40}$")
_TITLE_MAX = 80
_CONTEXT_MAX = 140
_THREAD_NAME_MAX = 90
_DIGEST_LINE_MAX = 200
_DETAIL_MAX = 3900

DEFAULT_DIGEST_TIME = time(8, 0)
DEFAULT_COOLDOWN_SECONDS = 3600
DEFAULT_MAX_OPEN_INCIDENTS = 3


class NoticeError(ValueError):
    """A ``kind`` or ``key`` the relay cannot route. The message is for the sender."""


@dataclass(frozen=True)
class Notice:
    kind: str
    #: Stable name of the matter; derived from the title when the sender gave none.
    key: str
    title: str
    message: str


def parse_notice(data: Mapping[str, Any], message: str) -> Notice | None:
    """The routed notice *data* describes, None when it has no ``kind``, or raise."""
    kind = data.get("kind")
    if kind is None:
        return None
    if kind not in KINDS:
        raise NoticeError(f"kind must be one of {', '.join(KINDS)}")
    raw_key = data.get("key")
    if raw_key is not None and (not isinstance(raw_key, str) or not raw_key.strip()):
        raise NoticeError("key must be a non-empty string")
    if isinstance(raw_key, str) and len(raw_key) > MAX_KEY:
        raise NoticeError(f"key must be at most {MAX_KEY} characters")
    raw_title = data.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    key = raw_key.strip() if isinstance(raw_key, str) else ""
    if not key and kind != FYI:
        # Without a key, the same title is the same matter: a job that sends one
        # failure notice every run must not open a thread per run.
        key = "auto:" + _digest(title or _first_line(message))
    return Notice(kind=kind, key=key, title=title, message=message)


def card_key(key: str) -> str:
    """A decision-request key for *key*: itself when it fits, else a stable hash."""
    if _CARD_KEY.match(key):
        return key
    return "notice:" + _digest(key)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _first_line(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip().strip("*#").strip()
        if stripped:
            return stripped
    return text.strip()


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# -- labels -----------------------------------------------------------------------------

_LABELS: dict[str, dict[str, str]] = {
    "ja": {
        "done": "済",
        "done_effect": "このカードを閉じる。同じ件の通知が来ればまた出る",
        "deadline": "通知に書かれた期限まで",
        "no_context": "自動処理からの通知です。詳しくは下の本文を読んでください",
        "about": "自動処理（ジョブ・監視）から、人が対応する必要がある通知が届きました。",
        "now": "通知が届いたのでカードにしました。同じ件の新しい通知が来ると置き換わります。",
        "ask": "書かれていることを自分で済ませてください。済んだら「済」を押します。",
        "choices": "済: カードを閉じる（AI は動きません）。",
        "recommendation": "通知の内容を確認して対応してください。",
        "deadline_detail": "期限は通知の本文に従います。押さなくても何も起きません。",
        "digest_title": "📰 お知らせのまとめ",
        "digest_count": "{n} 件",
        "incident_prefix": "🚨 ",
        "held": "（このあと同じ件の通知が {n} 回ありました）",
        "deferred": "（調査スレッドの上限に達したため、AI の調査は始めていません）",
    },
    "en": {
        "done": "Done",
        "done_effect": "Closes this card; a new notice about the same thing shows it again",
        "deadline": "As the notice says",
        "no_context": "A notice from automation; read the text below for the details",
        "about": "Automation (a job or a monitor) sent a notice a person has to act on.",
        "now": "The notice arrived, so it became a card. A newer notice with the same key "
        "replaces it.",
        "ask": "Do what the notice asks yourself, then press Done.",
        "choices": "Done: closes the card (no agent runs).",
        "recommendation": "Read the notice and act on it.",
        "deadline_detail": "The notice's own text says when; nothing happens if you do not "
        "press Done.",
        "digest_title": "📰 Daily digest",
        "digest_count": "{n} notices",
        "incident_prefix": "🚨 ",
        "held": "(the same notice came {n} more times since)",
        "deferred": "(no investigation started: the limit of open investigation threads "
        "was reached)",
    },
}


def labels(lang: str) -> dict[str, str]:
    return _LABELS.get(lang, _LABELS["en"])


# -- action -----------------------------------------------------------------------------


def action_spec(notice: Notice, lang: str) -> DecisionRequestSpec:
    """The 📋 card an ``action`` notice becomes.

    Built directly rather than through :func:`parse_request`: the sender wrote a
    notice, not a card, so lengths are clipped instead of refused.
    """
    t = labels(lang)
    head = notice.title or _first_line(notice.message)
    lines = [ln for ln in (_first_line(p) for p in notice.message.split("\n")) if ln]
    context = next((ln for ln in lines if ln != head), "") or t["no_context"]
    return DecisionRequestSpec(
        kind="action",
        key=card_key(notice.key),
        title=_clip(head, _TITLE_MAX),
        context=_clip(context, _CONTEXT_MAX),
        options=(Option(label=t["done"], effect=t["done_effect"], recommended=True),),
        deadline=t["deadline"],
        detail={
            "about": t["about"],
            "now": t["now"],
            "ask": t["ask"],
            "choices": t["choices"],
            "recommendation": t["recommendation"],
            "materials": notice.message[:_DETAIL_MAX],
            "deadline": t["deadline_detail"],
        },
    )


# -- incident ---------------------------------------------------------------------------


def incident_thread_name(notice: Notice, lang: str) -> str:
    head = notice.title or _first_line(notice.message)
    return _clip(labels(lang)["incident_prefix"] + head, _THREAD_NAME_MAX)


def incident_prompt(notice: Notice) -> str:
    """The first message of an investigation thread. English: it is read by an agent."""
    return (
        "An automated notice reported a failure. Investigate it and fix the cause.\n\n"
        f"Notice key: `{notice.key}`\n"
        f"Title: {notice.title or '(none)'}\n\n"
        "--- notice ---\n"
        f"{notice.message}\n"
        "--- end ---\n\n"
        "How to work:\n"
        "- Find the root cause from logs and the code before changing anything.\n"
        "- Fix it within your normal rules (worktree, issue, PR). Do not do anything "
        "destructive, irreversible, billable or customer-facing without asking.\n"
        "- If the same notice arrives again while you work, it is added to this thread.\n"
        "- When it is fixed and verified, mark this thread as a completion candidate.\n"
        "- If only the person can fix it, send them one decision request card "
        "(/waiting or /action) that says exactly what they need to do."
    )


def incident_followup(notice: Notice, held: int) -> str:
    """What a repeat of an open incident adds to its thread."""
    extra = (
        f" ({held} more repeat(s) were held back by the cooldown before this one)" if held else ""
    )
    return (
        f"The same failure was reported again (key `{notice.key}`){extra}.\n\n"
        "--- notice ---\n"
        f"{notice.message}\n"
        "--- end ---\n\n"
        "If you had already fixed it, check whether the fix holds; if this notice shows "
        "it does not, keep working on it."
    )


# -- fyi --------------------------------------------------------------------------------


@dataclass(frozen=True)
class DigestEntry:
    title: str
    message: str
    created_at: str


def digest_text(entries: Iterable[DigestEntry], lang: str) -> str:
    """One message for the day's ``fyi`` notices, oldest first."""
    t = labels(lang)
    items = list(entries)
    lines = [f"**{t['digest_title']}** — {t['digest_count'].format(n=len(items))}", ""]
    for entry in items:
        when = _local_hhmm(entry.created_at)
        head = entry.title or _first_line(entry.message)
        body = _first_line(entry.message) if entry.title else ""
        text = f"{head} — {body}" if body and body != head else head
        lines.append(f"- {when} {_clip(text, _DIGEST_LINE_MAX)}".rstrip())
    return "\n".join(lines)


def _local_hhmm(stamp: str) -> str:
    try:
        at = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return at.astimezone().strftime("%m/%d %H:%M")


def digest_due(now_local: datetime, at: time, last_day: str | None) -> bool:
    """Whether today's digest is due: past *at* and not yet posted today."""
    return now_local.time() >= at and last_day != now_local.date().isoformat()


# -- configuration ----------------------------------------------------------------------


@dataclass(frozen=True)
class NoticeConfig:
    digest_at: time = DEFAULT_DIGEST_TIME
    cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS
    max_open_incidents: int = DEFAULT_MAX_OPEN_INCIDENTS
    lang: str = "ja"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> NoticeConfig:
        """Read ``CCDB_NOTIFY_*``. A value that does not parse keeps the default."""
        env = os.environ if env is None else env
        return cls(
            digest_at=_parse_time(env.get("CCDB_NOTIFY_DIGEST_TIME"), DEFAULT_DIGEST_TIME),
            cooldown_seconds=_parse_int(
                env.get("CCDB_NOTIFY_INCIDENT_COOLDOWN_SECONDS"), DEFAULT_COOLDOWN_SECONDS, 0
            ),
            max_open_incidents=_parse_int(
                env.get("CCDB_NOTIFY_INCIDENT_MAX_OPEN"), DEFAULT_MAX_OPEN_INCIDENTS, 0
            ),
            lang="en" if (env.get("CCDB_NOTIFY_LANG") or "ja").strip() == "en" else "ja",
        )


def _parse_time(raw: str | None, default: time) -> time:
    if not raw:
        return default
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", raw)
    if match is None:
        return default
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return default
    return time(hour, minute)


def _parse_int(raw: str | None, default: int, low: int) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value >= low else default
