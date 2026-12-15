"""The board of a page whose ``kind`` is ``board``: one snapshot, replaced as a whole (ADR-0048).

A board belongs to a page that exists and has that kind. Writing one raises the page's board
version, which travels with the page list on every Console refresh, so an open board is fetched
again only when it was written again.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from claude_code_core.sqlite_pool import connect as pooled_connect

from .board_schema import BoardError, check_board
from .pages_repo import (
    KIND_BOARD,
    Page,
    PageError,
    PageNotFoundError,
    PageRepository,
    now_stamp,
)


@dataclass(frozen=True)
class StoredBoard:
    page: Page
    #: ``None`` until a first board is written.
    body: dict[str, Any] | None
    updated_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "page": {"slug": self.page.slug, "title": self.page.title},
            "board": self.body,
            "updated_at": self.updated_at,
        }


async def _board_page(repo: PageRepository, slug: str) -> Page:
    page = await repo.get_page(slug)
    if page is None:
        raise PageNotFoundError(f"unknown page: {slug}")
    if page.kind != KIND_BOARD:
        raise PageError(f"the page '{slug}' is a list; only a page of kind 'board' has a board")
    return page


async def put_board(repo: PageRepository, slug: str, raw: Any) -> tuple[Page, tuple[str, ...]]:
    """Replace the board of *slug*; answers the page and what was not understood."""
    await _board_page(repo, slug)
    try:
        checked = check_board(raw)
    except BoardError as exc:
        raise PageError(str(exc)) from exc
    body = json.dumps(checked.body, separators=(",", ":"))
    async with pooled_connect(repo.db_path) as db:
        # Selecting from the page keeps a board from outliving a page deleted meanwhile.
        cursor = await db.execute(
            """
            INSERT INTO console_page_boards (page_slug, body, open_count, updated_at, version)
            SELECT slug, ?, ?, ?, 1 FROM console_pages WHERE slug = ? AND kind = ?
            ON CONFLICT(page_slug) DO UPDATE SET
                body = excluded.body, open_count = excluded.open_count,
                updated_at = excluded.updated_at, version = version + 1
            """,
            (body, checked.count, now_stamp(), slug, KIND_BOARD),
        )
        await db.commit()
    if cursor.rowcount == 0:
        raise PageNotFoundError(f"unknown page: {slug}")
    return await _board_page(repo, slug), checked.warnings


async def get_board(repo: PageRepository, slug: str) -> StoredBoard:
    page = await _board_page(repo, slug)
    async with pooled_connect(repo.db_path) as db:
        rows = list(
            await db.execute_fetchall(
                "SELECT body, updated_at FROM console_page_boards WHERE page_slug = ?", (slug,)
            )
        )
    if not rows:
        return StoredBoard(page, None, "")
    return StoredBoard(page, json.loads(rows[0][0]), rows[0][1])
