"""Turn table rows into objects once per change instead of once per read (#2531).

Reading a whole table is cheap: SQLite hands over thousands of rows in a few milliseconds.
Building a Python object from each one is not, and between two reads nearly all rows are the
same. :class:`RowCache` keeps the object made from each row and makes a new one only when
the row differs, so it needs no triggers or change log and sees writes of any process.

The objects are shared between reads and must be immutable (frozen dataclasses).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable


class RowCache[T]:
    """The objects made from the rows of one query, by the value of the *key* column."""

    def __init__(self, key: str, make: Callable[[sqlite3.Row], T]) -> None:
        self._key = key
        self._make = make
        self._held: dict[object, tuple[sqlite3.Row, T]] = {}

    def objects(self, rows: Iterable[sqlite3.Row]) -> dict[object, T]:
        """Key to object for every row, in row order. Rows no longer read are forgotten."""
        before = self._held
        now: dict[object, tuple[sqlite3.Row, T]] = {}
        for row in rows:
            key = row[self._key]
            held = before.get(key)
            # sqlite3.Row compares its column names and values, so a migration counts too.
            now[key] = held if held is not None and held[0] == row else (row, self._make(row))
        self._held = now
        return {key: made for key, (_, made) in now.items()}
