"""Web Push: tell a person's phone when something needs them, with the Console closed (#1812).

The Console's in-page signals (``static/notify.js``) only reach an open tab. This sends a Web
Push message to every device the person subscribed, for the moments that need them and nothing
else:

* a new decision request (a card) in a thread;
* a thread entering ❓ ``waiting``, 👀 ``review``, 📋 ``action`` or ⚠️ ``error``;
* an agent's explicit alert (``POST /api/threads/{id}/push``).

A finished turn is *not* pushed: that is the in-page toast's job. Inside the person's quiet
hours (:class:`.night.NightSettings`) only their urgent conditions and alerts sent with
``urgent: true`` are pushed, the same rule the in-page chime follows.

**Off unless a VAPID key is configured** (``CCDB_VAPID_PRIVATE_KEY_FILE``). Without one — or
without the ``pywebpush`` package — nothing here runs and the Console behaves exactly as before.
Subscribing is per device and opt-in, from the Console, behind its authentication. A message
carries only a thread's title and its state; the device opens the Console for the rest.

Generate a key with ``python -m claude_discord.console.push keygen <path>``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..background import BackgroundWorker, repeat
from .board import item_title
from .console_state import ConsoleStateRepository
from .night import NightSettings

logger = logging.getLogger(__name__)

ENV_KEY_FILE = "CCDB_VAPID_PRIVATE_KEY_FILE"
ENV_SUBJECT = "CCDB_VAPID_SUBJECT"
DEFAULT_SUBJECT = "mailto:admin@localhost"
#: The Console state key the subscriptions are stored under (JSON list).
STATE_PUSH = "push_subscriptions"
#: Board statuses that are pushed when a thread enters them.
PUSH_STATUSES = frozenset({"waiting", "review", "action", "error"})
#: Events that are not a board status.
EVENT_DECISION = "decision"
EVENT_ALERT = "alert"
EVENT_TEST = "test"
INTERVAL_SECONDS = 20
MAX_SUBSCRIPTIONS = 20
MAX_ENDPOINT_CHARS = 1000
MAX_KEY_CHARS = 200
MAX_TITLE_CHARS = 80
MAX_ALERT_CHARS = 120
#: An agent may alert about the same thread at most once per this many seconds.
ALERT_COOLDOWN_SECONDS = 30
#: How long a push service keeps a message for a device that is offline.
TTL_SECONDS = 12 * 3600
#: Push services the server will post to. A subscription names a URL the server calls, so it
#: is restricted to the services browsers actually use (FCM, Apple, Mozilla, Windows).
PUSH_HOSTS = (
    "fcm.googleapis.com",
    "android.googleapis.com",
    "push.apple.com",
    "push.services.mozilla.com",
    "notify.windows.com",
)
_B64URL = re.compile(r"^[A-Za-z0-9_-]+=*$")

ICONS = {
    "waiting": "❓",
    "review": "👀",
    "action": "📋",
    "error": "⚠️",
    EVENT_DECISION: "❓",
    EVENT_ALERT: "🔔",
    EVENT_TEST: "🔔",
}
LABELS: dict[str, dict[str, str]] = {
    "ja": {
        "waiting": "返事待ち",
        "review": "確認待ち",
        "action": "あなたの作業待ち",
        "error": "エラー",
        EVENT_DECISION: "判断カード",
        EVENT_ALERT: "お知らせ",
        EVENT_TEST: "テスト通知です。この端末にプッシュが届きます。",
    },
    "en": {
        "waiting": "waiting for your reply",
        "review": "waiting for your review",
        "action": "waiting for your action",
        "error": "failed",
        EVENT_DECISION: "decision request",
        EVENT_ALERT: "alert",
        EVENT_TEST: "Test notification. This device receives pushes.",
    },
}

Send = Callable[[Mapping[str, Any], str], Awaitable[int]]


class PushError(ValueError):
    """A subscription or alert that cannot be accepted."""


# -- configuration -----------------------------------------------------------------


@dataclass(frozen=True)
class VapidConfig:
    """The deployment's VAPID identity: the signing key, its public half, the contact."""

    key_file: Path
    public_key: str
    subject: str


def _public_point(vapid: Any, encoding: Any, public_format: Any) -> bytes:
    """The key's public half as the browser's ``applicationServerKey`` (an uncompressed point)."""
    if vapid.public_key is None:
        raise ValueError("the VAPID key has no public half")
    return vapid.public_key.public_bytes(encoding.X962, public_format.UncompressedPoint)


def load_vapid(env: Mapping[str, str] | None = None) -> VapidConfig | None:
    """The VAPID configuration, or None (push off) when it is missing or unusable."""
    env = os.environ if env is None else env
    raw = (env.get(ENV_KEY_FILE) or "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    # Checked here, not left to py_vapid: Vapid.from_file() writes a fresh key when the file is
    # missing, which would silently invalidate every subscribed device.
    if not path.is_file():
        logger.warning("push: %s=%s does not exist; push is off", ENV_KEY_FILE, path)
        return None
    try:
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from py_vapid import Vapid, b64urlencode
    except ImportError:
        logger.warning("push: %s is set but pywebpush is not installed; push is off", ENV_KEY_FILE)
        return None
    try:
        vapid = Vapid.from_file(str(path))
        point = _public_point(vapid, Encoding, PublicFormat)
    except Exception:
        logger.warning("push: %s=%s is not a readable VAPID key; push is off", ENV_KEY_FILE, path)
        return None
    subject = (env.get(ENV_SUBJECT) or "").strip() or DEFAULT_SUBJECT
    if not subject.startswith(("mailto:", "https://")):
        logger.warning(
            "push: %s must start with mailto: or https://; using the default", ENV_SUBJECT
        )
        subject = DEFAULT_SUBJECT
    return VapidConfig(key_file=path, public_key=b64urlencode(point), subject=subject)


def generate_key(path: Path) -> str:
    """Write a new VAPID private key (PEM, mode 0600) to *path*; return the public key."""
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    from py_vapid import Vapid, b64urlencode

    if path.exists():
        raise FileExistsError(f"{path} exists; refusing to overwrite a key devices depend on")
    vapid = Vapid()
    vapid.generate_keys()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(vapid.private_pem())
    return b64urlencode(_public_point(vapid, Encoding, PublicFormat))


# -- subscriptions -----------------------------------------------------------------


def clean_subscription(body: Any) -> dict[str, Any]:
    """The browser's ``PushSubscription.toJSON()``, validated; raises :class:`PushError`."""
    if not isinstance(body, dict):
        raise PushError("subscription must be an object")
    endpoint = body.get("endpoint")
    if not isinstance(endpoint, str) or len(endpoint) > MAX_ENDPOINT_CHARS:
        raise PushError("subscription.endpoint must be a URL")
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not any(host == h or host.endswith("." + h) for h in PUSH_HOSTS):
        raise PushError("subscription.endpoint is not a known push service")
    keys = body.get("keys")
    if not isinstance(keys, dict):
        raise PushError("subscription.keys is required")
    cleaned: dict[str, str] = {}
    for name in ("p256dh", "auth"):
        value = keys.get(name)
        if not isinstance(value, str) or len(value) > MAX_KEY_CHARS or not _B64URL.match(value):
            raise PushError(f"subscription.keys.{name} must be base64url")
        cleaned[name] = value
    return {"endpoint": endpoint, "keys": cleaned}


class PushSubscriptions:
    """The subscribed devices, stored as one JSON list in the Console state table."""

    def __init__(self, store: ConsoleStateRepository) -> None:
        self._store = store
        self._lock = asyncio.Lock()

    async def all(self) -> list[dict[str, Any]]:
        raw = await self._store.get_state(STATE_PUSH)
        if not raw:
            return []
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("push: stored subscriptions are not JSON; starting empty")
            return []
        return [s for s in value if isinstance(s, dict) and s.get("endpoint")]

    async def add(self, subscription: dict[str, Any], *, who: str, lang: str) -> None:
        async with self._lock:
            kept = [s for s in await self.all() if s["endpoint"] != subscription["endpoint"]]
            entry = {
                **subscription,
                "who": who,
                "lang": "en" if lang == "en" else "ja",
                "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            # The newest devices win; a person rarely has this many.
            kept = [*kept, entry][-MAX_SUBSCRIPTIONS:]
            await self._store.set_state(STATE_PUSH, json.dumps(kept))

    async def remove(self, endpoints: Iterable[str]) -> int:
        gone = set(endpoints)
        async with self._lock:
            current = await self.all()
            kept = [s for s in current if s["endpoint"] not in gone]
            if len(kept) != len(current):
                await self._store.set_state(STATE_PUSH, json.dumps(kept) if kept else None)
        return len(current) - len(kept)


# -- what to push ------------------------------------------------------------------


@dataclass(frozen=True)
class PushEvent:
    """One thing to tell the person about."""

    item_id: str
    title: str
    kind: str  # a board status in PUSH_STATUSES, or EVENT_DECISION / EVENT_ALERT / EVENT_TEST
    status: str = ""  # the item's board status, for the quiet-hours rule
    text: str = ""  # an alert's own line
    urgent: bool = False
    url: str = ""  # where it leads, when that is not an item


@dataclass
class BoardMemory:
    """What the previous pass saw: each item's status and the open requests' ids."""

    statuses: dict[str, str] = field(default_factory=dict)
    requests: set[str] = field(default_factory=set)


def detect(
    memory: BoardMemory | None,
    items: Iterable[Mapping[str, Any]],
    requests: Iterable[Mapping[str, Any]],
) -> tuple[list[PushEvent], BoardMemory]:
    """The events between the last pass and this one. The first pass is a baseline, not news."""
    items = list(items)
    by_thread = {str(i.get("thread_id")): i for i in items if i.get("thread_id")}
    now = BoardMemory(
        statuses={str(i["id"]): str(i.get("status") or "") for i in items if i.get("id")},
        requests={str(r.get("id")) for r in requests if r.get("id") is not None},
    )
    if memory is None:
        return [], now
    events: dict[str, PushEvent] = {}
    for item in items:
        item_id, status = str(item.get("id") or ""), str(item.get("status") or "")
        if not item_id or status not in PUSH_STATUSES or memory.statuses.get(item_id) == status:
            continue
        if item.get("bucket") == "snoozed":
            continue
        events[item_id] = PushEvent(item_id, item_title(item), status, status=status)
    for request in requests:
        if str(request.get("id")) in memory.requests:
            continue
        item = by_thread.get(str(request.get("thread_id")))
        if item is None:
            continue
        item_id = str(item["id"])
        # A card says more than the status it came with: one message, about the card.
        events[item_id] = PushEvent(
            item_id, item_title(item), EVENT_DECISION, status=str(item.get("status") or "")
        )
    return list(events.values()), now


def audible(
    events: Iterable[PushEvent], settings: NightSettings | None, at: datetime
) -> list[PushEvent]:
    """*events* minus what the person's quiet hours hold back."""
    events = list(events)
    if settings is None or not settings.in_quiet(at):
        return events
    return [
        e
        for e in events
        if e.urgent or settings.is_urgent({"status": e.status or e.kind, "title": e.title})
    ]


def payload(event: PushEvent, lang: str) -> str:
    """The message a device shows: the thread's title and its state, nothing more."""
    labels = LABELS.get(lang, LABELS["ja"])
    icon = ICONS.get(event.kind, "🔔")
    title = event.title[:MAX_TITLE_CHARS] or "Ebi AI Console"
    if event.kind == EVENT_TEST:
        title, body = "Ebi AI Console", labels[EVENT_TEST]
    elif event.text:
        body = f"{icon} {event.text[:MAX_ALERT_CHARS]}"
    else:
        body = f"{icon} {labels.get(event.kind, event.kind)}"
    url = event.url or (f"/#focus/{event.item_id}" if event.item_id else "/")
    tag = f"relay-{event.item_id}" if event.item_id else "relay-test"
    return json.dumps({"title": title, "body": body, "tag": tag, "url": url}, ensure_ascii=False)


# -- sending -----------------------------------------------------------------------


def webpush_sender(config: VapidConfig) -> Send:
    """A :data:`Send` that posts through pywebpush; answers the push service's HTTP status."""
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush

    vapid = Vapid.from_file(str(config.key_file))

    def post(subscription: Mapping[str, Any], data: str) -> int:
        info = {"endpoint": subscription["endpoint"], "keys": dict(subscription["keys"])}
        try:
            webpush(
                info,
                data,
                vapid_private_key=vapid,
                vapid_claims={"sub": config.subject},
                ttl=TTL_SECONDS,
                headers={"Urgency": "high"},
                timeout=10,
            )
        except WebPushException as exc:
            response = getattr(exc, "response", None)
            return int(getattr(response, "status_code", 0) or 0)
        return 201

    async def send(subscription: Mapping[str, Any], data: str) -> int:
        return await asyncio.to_thread(post, subscription, data)

    return send


class PushNotifier(BackgroundWorker):
    """Watches the board and pushes what needs the person to every subscribed device."""

    def __init__(
        self,
        subscriptions: PushSubscriptions,
        config: VapidConfig,
        *,
        board: Callable[[], Awaitable[list[dict[str, Any]]]],
        requests: Callable[[], Awaitable[list[dict[str, Any]]]],
        quiet: Callable[[], Awaitable[NightSettings | None]],
        send: Send | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.subscriptions = subscriptions
        self.config = config
        self._board = board
        self._requests = requests
        self._quiet = quiet
        self._send = send or webpush_sender(config)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._memory: BoardMemory | None = None
        self._alerted: dict[str, float] = {}

    @property
    def public_key(self) -> str:
        return self.config.public_key

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.ensure_future(self._loop())

    async def _loop(self) -> None:
        await repeat(
            lambda: self.tick(),
            lambda: INTERVAL_SECONDS,
            logger,
            "push: a pass failed; trying again next time",
        )

    async def tick(self) -> int:
        """One pass: diff the board, push what is new. Answers how many messages were sent."""
        items = await self._board()
        requests = await self._requests()
        events, self._memory = detect(self._memory, items, requests)
        if not events:
            return 0
        return await self._deliver(audible(events, await self._quiet(), self._clock()))

    async def alert(self, item_id: str, title: str, text: str, *, urgent: bool) -> int:
        """An agent's explicit alert. Raises :class:`PushError` while the cooldown runs."""
        now = time.monotonic()
        last = self._alerted.get(item_id)
        if last is not None and now - last < ALERT_COOLDOWN_SECONDS:
            raise PushError("an alert for this thread was sent moments ago")
        self._alerted[item_id] = now
        event = PushEvent(item_id, title, EVENT_ALERT, text=text.strip(), urgent=urgent)
        return await self._deliver(audible([event], await self._quiet(), self._clock()))

    async def routine_failure(self, key: str, status: str) -> int:
        """The engine already deduplicates incidents across runs and restarts."""
        event = PushEvent(f"routine-{key}", "Routine failed", EVENT_ALERT, text=f"{key} ({status})")
        return await self._deliver(audible([event], await self._quiet(), self._clock()))

    async def job_notice(self, key: str | None, name: str, status: str) -> int:
        """How a private job ended, or (without a *key*) that nothing runs them any more.

        The job's name and status only: its output may hold anything.
        """
        event = PushEvent(
            f"job-{key}" if key else "jobs-engine",
            name if key else "Private jobs",
            EVENT_ALERT,
            text=status if key else f"The engine is {status}. No private job starts.",
            url="/#schedules",
        )
        return await self._deliver(audible([event], await self._quiet(), self._clock()))

    async def test(self, who: str) -> int:
        """A test message to *who*'s own devices, ignoring quiet hours."""
        return await self._deliver([PushEvent("", "", EVENT_TEST)], who=who)

    async def _deliver(self, events: list[PushEvent], *, who: str | None = None) -> int:
        if not events:
            return 0
        targets = [s for s in await self.subscriptions.all() if who is None or s.get("who") == who]
        sent, gone = 0, []
        for subscription in targets:
            lang = str(subscription.get("lang") or "ja")
            for event in events:
                try:
                    status = await self._send(subscription, payload(event, lang))
                except Exception:
                    logger.exception("push: delivery to a device failed")
                    continue
                if status in (404, 410):
                    # The browser dropped the subscription; stop posting to it.
                    gone.append(subscription["endpoint"])
                    break
                if 200 <= status < 300:
                    sent += 1
                else:
                    logger.warning("push: the push service answered %s", status)
        if gone:
            await self.subscriptions.remove(gone)
        return sent


def main(argv: list[str] | None = None) -> int:
    """``python -m claude_discord.console.push keygen <path>``: make a VAPID key."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2 or args[0] != "keygen":
        print("usage: python -m claude_discord.console.push keygen <path-to-private-key.pem>")
        return 2
    path = Path(args[1]).expanduser()
    try:
        public = generate_key(path)
    except FileExistsError as exc:
        print(exc)
        return 1
    print(f"private key: {path} (mode 0600; keep it out of any repository)")
    print(f"public key:  {public}")
    print(f"set {ENV_KEY_FILE}={path} and restart the relay")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
