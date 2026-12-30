"""Send only the board items that changed since the version a client holds (#2020).

While an agent works, something on the board always differs, so an "unchanged" answer
alone leaves nearly every poll carrying the whole list. The server remembers a digest per
item for the last few versions it answered with; that is enough to name what changed.
"""

from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from typing import Any

#: Versions kept per scope: several tabs, the hidden ones polling every 30 seconds.
KEEP_VERSIONS = 24

#: Item id to digest, in board order.
Digests = dict[str, bytes]


def item_digest(item: dict[str, Any]) -> bytes:
    text = json.dumps(item, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.blake2b(text.encode("utf-8"), digest_size=12).digest()


def item_digests(items: list[dict[str, Any]]) -> Digests:
    return {item["id"]: item_digest(item) for item in items}


class ItemDigests:
    """:func:`item_digests`, computed again only for the items that differ from last time.

    The items it is given are kept to compare with, so nobody may change them afterwards.
    """

    def __init__(self) -> None:
        self._held: dict[str, tuple[dict[str, Any], bytes]] = {}

    def of(self, items: list[dict[str, Any]]) -> Digests:
        now = {}
        for item in items:
            held = self._held.get(item["id"])
            same = held is not None and held[0] == item
            now[item["id"]] = held if same else (item, item_digest(item))
        self._held = now
        return {item_id: digest for item_id, (_, digest) in now.items()}


def digest_signature(digests: Digests) -> str:
    """One value for every item and their order."""
    whole = hashlib.sha256()
    for item_id, digest in digests.items():
        whole.update(json.dumps(item_id).encode("utf-8"))
        whole.update(digest)
    return whole.hexdigest()


def item_delta(
    items: list[dict[str, Any]], before: Digests, after: Digests
) -> dict[str, Any] | None:
    """What turns the list *before* describes into *items*; None when only a full list can.

    Each changed item names the item it follows (None: it comes first). Applied in order to
    the old list without the changed and removed items, that rebuilds *items* exactly,
    provided the untouched ones kept their order.
    """
    if len(after) != len(items):
        return None  # a repeated id: positions would be ambiguous
    untouched = [i for i, digest in after.items() if before.get(i) == digest]
    if untouched != [i for i, digest in before.items() if after.get(i) == digest]:
        return None
    if 2 * len(untouched) < len(items):
        return None  # most of it moved; the full list is simpler and about as small
    changed = []
    previous: str | None = None
    for item in items:
        if before.get(item["id"]) != after[item["id"]]:
            changed.append({"after": previous, "item": item})
        previous = item["id"]
    return {"changed": changed, "removed": [i for i in before if i not in after]}


class BoardVersions:
    """The digests of the last few boards answered, per scope and signature."""

    def __init__(self, *, keep: int = KEEP_VERSIONS) -> None:
        self._keep = keep
        self._held: dict[bool, OrderedDict[str, Digests]] = {}

    def remember(self, all_done: bool, sig: str, digests: Digests) -> None:
        held = self._held.setdefault(all_done, OrderedDict())
        held[sig] = digests
        held.move_to_end(sig)
        while len(held) > self._keep:
            held.popitem(last=False)

    def delta(
        self, payload: dict[str, Any], *, all_done: bool, since: str, sig: str
    ) -> dict[str, Any] | None:
        """*payload* with ``delta`` in place of ``items``, or None to send it whole."""
        held = self._held.get(all_done, {})
        before, after = held.get(since), held.get(sig)
        if before is None or after is None:
            return None
        delta = item_delta(payload["items"], before, after)
        if delta is None:
            return None
        return {**{k: v for k, v in payload.items() if k != "items"}, "delta": delta}
