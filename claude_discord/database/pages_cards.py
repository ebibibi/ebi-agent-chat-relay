"""One card per piece of content on a page (#1564).

Items that share a ``group`` (the video or article they promote) are one card, with a row per
item in the order they were registered. An item without a group is a card of its own, so a page
that never uses groups lists exactly what it listed before.

Cards come newest first or oldest first: on the open tab by when content was registered
(a card counts its newest row, so a row added to an old card brings it up), on the done
and skipped tabs by when it was resolved. A request without an order keeps each tab's
old default: open oldest first, resolved latest first.

Which tab a card is on follows its rows: **open** while any row is open (finished rows stay
on it, so the person sees what automation already posted), **done** once nothing is open and
something was done, **skipped** when every row was skipped.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from claude_code_core.sqlite_pool import connect as pooled_connect

from .pages_repo import (
    DEFAULT_ITEM_LIMIT,
    ITEM_COLUMNS,
    MAX_ITEM_LIMIT,
    STATE_DONE,
    STATE_OPEN,
    STATE_SKIPPED,
    Page,
    PageError,
    PageItem,
    PageNotFoundError,
    PageRepository,
    check_state,
    make_item,
)

ORDER_NEWEST = "newest"
ORDER_OLDEST = "oldest"
ORDERS = (ORDER_NEWEST, ORDER_OLDEST)


def check_order(order: str | None, state: str) -> str:
    """The order to list a tab in; a request without one keeps the order the tab always had."""
    if not order:
        return ORDER_OLDEST if state == STATE_OPEN else ORDER_NEWEST
    if order not in ORDERS:
        raise PageError(f"order must be one of {', '.join(ORDERS)}")
    return order


def _card_time(state: str, newest: bool) -> str:
    """Which of a card's times a tab sorts by."""
    if state != STATE_OPEN:
        return "resolved_at"
    return "latest_at" if newest else "created_at"


def _tab(states: set[str]) -> str:
    if STATE_OPEN in states:
        return STATE_OPEN
    return STATE_DONE if STATE_DONE in states else STATE_SKIPPED


def _card(group: str, items: list[PageItem]) -> dict[str, Any]:
    title = next((i.group_title for i in items if i.group_title), "") or next(
        (i.title for i in items if i.title), ""
    )
    return {
        "group": group,
        "title": title,
        "state": _tab({i.state for i in items}),
        "created_at": min(i.created_at for i in items),
        "latest_at": max(i.created_at for i in items),
        "resolved_at": max(i.resolved_at for i in items),
        "items": [i.as_dict() for i in items],
    }


async def list_cards(
    repo: PageRepository,
    slug: str,
    state: str = STATE_OPEN,
    limit: int = DEFAULT_ITEM_LIMIT,
    *,
    order: str | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """The cards on one tab, *order* ``newest`` or ``oldest`` first (see the module docstring).

    *limit* counts cards, taken from the front of that order. Each card carries every row of
    its group, whatever their state.
    """
    check_state(state)
    newest = check_order(order, state) == ORDER_NEWEST
    page = await repo.get_page(slug)
    if page is None:
        raise PageNotFoundError(f"unknown page: {slug}")
    count = max(1, min(limit, MAX_ITEM_LIMIT))
    groups = await _groups_on_tab(repo, page, state, count, newest=newest)
    column = "created_at" if state == STATE_OPEN else "resolved_at"
    sort = f"{column} {'DESC' if newest else 'ASC'}, key"
    async with pooled_connect(repo.db_path) as db:
        rows = list(
            await db.execute_fetchall(
                f"SELECT rowid, {ITEM_COLUMNS} FROM console_page_items"  # noqa: S608 (constants)
                " WHERE page_slug = ? AND group_key IN (SELECT value FROM json_each(?))"
                " ORDER BY rowid",
                (slug, json.dumps(groups)),
            )
        )
        rows += await db.execute_fetchall(
            f"SELECT rowid, {ITEM_COLUMNS} FROM console_page_items"  # noqa: S608 (constants)
            f" WHERE page_slug = ? AND group_key = '' AND state = ? ORDER BY {sort} LIMIT ?",
            (slug, state, count),
        )
    grouped: dict[str, list[PageItem]] = {}
    singles: list[tuple[str, list[PageItem]]] = []
    first: dict[str, int] = {}  # the card's first row, to break ties in registration order
    for rowid, *columns in rows:
        item = make_item(tuple(columns), page, now)
        if item.group:
            grouped.setdefault(item.group, []).append(item)
            first.setdefault(item.group, rowid)
        else:
            singles.append((f"\0{rowid}", [item]))
            first[f"\0{rowid}"] = rowid
    keyed = [
        (name, _card("" if name.startswith("\0") else name, items))
        for name, items in [*grouped.items(), *singles]
    ]
    when = _card_time(state, newest)
    keyed.sort(key=lambda pair: (pair[1][when], first[pair[0]]), reverse=newest)
    return [card for _, card in keyed[:count]]


async def _groups_on_tab(
    repo: PageRepository, page: Page, state: str, count: int, *, newest: bool
) -> list[str]:
    """The first *count* groups on a tab, in the order the tab lists them."""
    async with pooled_connect(repo.db_path) as db:
        rows = await db.execute_fetchall(
            "SELECT group_key, GROUP_CONCAT(DISTINCT state), MIN(created_at), MAX(resolved_at),"
            " MAX(created_at)"
            " FROM console_page_items WHERE page_slug = ? AND group_key != ''"
            " GROUP BY group_key",
            (page.slug,),
        )
    on_tab = [row for row in rows if _tab(set(row[1].split(","))) == state]
    column = {"created_at": 2, "resolved_at": 3, "latest_at": 4}[_card_time(state, newest)]
    on_tab.sort(key=lambda row: (row[column], row[0]), reverse=newest)
    return [row[0] for row in on_tab[:count]]
