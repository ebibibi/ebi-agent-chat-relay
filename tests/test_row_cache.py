"""Rows become objects once per change (#2531)."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from claude_code_core.row_cache import RowCache


def test_only_changed_rows_are_made_again() -> None:
    made: list[int] = []

    def make(row: sqlite3.Row) -> tuple:
        made.append(row["id"])
        return tuple(row)

    cache = RowCache("id", make)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT)")
        db.executemany("INSERT INTO t VALUES (?, ?)", [(1, "a"), (2, "b"), (3, "c")])

        def read() -> dict:
            made.clear()
            return cache.objects(db.execute("SELECT * FROM t ORDER BY id").fetchall())

        first = read()
        assert made == [1, 2, 3]
        assert read() == first and made == []
        db.execute("UPDATE t SET name = 'B' WHERE id = 2")
        db.execute("DELETE FROM t WHERE id = 1")
        db.execute("INSERT INTO t VALUES (4, 'd')")
        assert read() == {2: (2, "B"), 3: (3, "c"), 4: (4, "d")}
        assert made == [2, 4]
        # A row that went away and came back is read, not remembered.
        db.execute("INSERT INTO t VALUES (1, 'a')")
        assert read()[1] == (1, "a") and made == [1]
        # A migration changes what a row holds even where its old values stay.
        db.execute("ALTER TABLE t ADD COLUMN tag TEXT")
        assert read()[3] == (3, "c", None) and made == [1, 2, 3, 4]
