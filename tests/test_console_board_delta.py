"""A poll carries only the board items that changed (#2020)."""

from __future__ import annotations

import json
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_discord.console.board_delta import (
    BoardVersions,
    digest_signature,
    item_delta,
    item_digests,
)

from .test_console_board_reads import AUTH, _connect, _talk, console  # noqa: F401

STATIC = Path(__file__).parent.parent / "claude_discord" / "console" / "static"


def merge(items: list[dict[str, Any]], delta: dict[str, Any]) -> list[dict[str, Any]]:
    """The documented way to apply a delta."""
    gone = {c["item"]["id"] for c in delta["changed"]} | set(delta["removed"])
    merged = [i for i in items if i["id"] not in gone]
    for change in delta["changed"]:
        ids = [i["id"] for i in merged]
        at = 0 if change["after"] is None else ids.index(change["after"]) + 1
        merged.insert(at, change["item"])
    return merged


def _random_step(rnd: random.Random) -> tuple[list[dict], list[dict]]:
    old = [{"id": f"t{n}", "v": 0} for n in range(rnd.randrange(8, 40))]
    new = [dict(i) for i in old]
    for _ in range(rnd.randrange(0, 4)):
        roll = rnd.random()
        item = new.pop(rnd.randrange(len(new)))
        if roll < 0.7:  # changed, and moved as a newer activity moves it
            new.insert(rnd.randrange(len(new) + 1), {**item, "v": rnd.random()})
        if roll > 0.5:
            new.insert(rnd.randrange(len(new) + 1), {"id": f"n{rnd.random()}", "v": 1})
    return old, new


def _cases() -> list[tuple[list[dict], list[dict], dict]]:
    cases = []
    for seed in range(300):
        old, new = _random_step(random.Random(seed))
        delta = item_delta(new, item_digests(old), item_digests(new))
        assert delta is not None
        cases.append((old, new, delta))
    return cases


def test_a_delta_rebuilds_the_list_in_order() -> None:
    for old, new, delta in _cases():
        assert merge(old, delta) == new


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_rebuilds_the_same_list() -> None:
    script = (
        "globalThis.window={};require(process.argv[1]);"
        "const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));"
        "console.log(JSON.stringify(cases.map(([o,,d])=>window.ConsoleBoardDelta.merge(o,d))))"
    )
    cases = _cases()
    done = subprocess.run(
        ["node", "-e", script, str(STATIC / "boarddelta.js")],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert json.loads(done.stdout) == [new for _, new, _ in cases]


def test_what_a_delta_cannot_express_is_refused() -> None:
    old = [{"id": f"t{n}", "v": 0} for n in range(6)]
    swapped = [old[1], old[0], *old[2:]]  # nothing changed but the order
    assert item_delta(swapped, item_digests(old), item_digests(swapped)) is None
    assert digest_signature(item_digests(old)) != digest_signature(item_digests(swapped))
    rewritten = [{**i, "v": 1} for i in old]
    assert item_delta(rewritten, item_digests(old), item_digests(rewritten)) is None
    repeated = [*old, old[0]]
    assert item_delta(repeated, item_digests(old), item_digests(repeated)) is None


def test_only_recent_versions_of_the_same_scope_are_known() -> None:
    items = [{"id": "t1"}]
    versions = BoardVersions(keep=2)
    for sig in ("a", "b", "c"):
        versions.remember(False, sig, item_digests(items))

    def known(since: str, *, all_done: bool = False) -> bool:
        payload = {"items": items}
        return versions.delta(payload, all_done=all_done, since=since, sig="c") is not None

    assert known("b")
    assert not known("a")
    assert not known("b", all_done=True)


async def test_polls_carry_only_what_changed(console) -> None:  # noqa: F811
    with _connect(console) as db:
        for key in range(1, 21):
            _talk(db, key, active=key / 10)
    async with TestClient(TestServer(console.app)) as client:

        async def board(query: str = "") -> dict:
            async with client.get(f"/console/api/board{query}", headers=AUTH) as res:
                assert res.status == 200
                return await res.json()

        first = await board()
        with _connect(console) as db:
            _talk(db, 30, active=0.55)
            db.execute("UPDATE console_conversations SET name = 'renamed' WHERE thread_key = 3")
            db.execute("DELETE FROM console_conversations WHERE thread_key = 7")
        step = await board(f"?delta=1&since={first['sig']}")
        assert "items" not in step
        assert {c["item"]["id"] for c in step["delta"]["changed"]} == {"t30", "t3"}
        assert step["delta"]["removed"] == ["t7"]
        whole = await board()
        assert whole["sig"] == step["sig"]
        assert merge(first["items"], step["delta"]) == whole["items"]
        # Everything but the list is in both.
        assert whole.keys() - step.keys() == {"items"}

        assert (await board(f"?delta=1&since={step['sig']}"))["unchanged"] is True
        assert "items" in await board(f"?since={first['sig']}")  # an older page
        assert "items" in await board("?delta=1&since=unknown")
