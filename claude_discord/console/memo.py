"""Keep a result for as long as what it was computed from stays the same (#2006)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Hashable
from typing import Any

#: Bounds what the inputs cannot show: snoozes ending, due dates passing, a window moving on.
MAX_AGE_SECONDS = 30.0


class Memo:
    """The last result per key, reused while its inputs are equal and it is young enough."""

    def __init__(self, *, max_age: float = MAX_AGE_SECONDS) -> None:
        self._max_age = max_age
        self._held: dict[Hashable, tuple[Any, float, Any]] = {}

    async def get[T](self, key: Hashable, inputs: Any, compute: Callable[[], Awaitable[T]]) -> T:
        """*inputs* must be read before the call, so a change during *compute* is not missed.

        ``None`` means the inputs are unknown: compute, and keep nothing.
        """
        if inputs is None:
            self._held.pop(key, None)
            return await compute()
        started = time.monotonic()
        held = self._held.get(key)
        if held is not None and started - held[1] < self._max_age and held[0] == inputs:
            return held[2]
        value = await compute()
        self._held[key] = (inputs, started, value)
        return value
