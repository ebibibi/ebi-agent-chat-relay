"""Short-lived local view of the latest accepted anonymized request per thread."""

import asyncio

_recent: dict[str, bytes] = {}


def remember(thread: str, body: bytes) -> None:
    _recent.pop(thread, None)
    if len(body) > 4 * 1024 * 1024:
        return
    if len(_recent) >= 8:
        del _recent[next(iter(_recent))]
    _recent[thread] = body
    # Do not keep body references in timer closures.
    asyncio.get_running_loop().call_later(600, _expire, thread, id(body))


def _expire(thread: str, identity: int) -> None:
    if id(_recent.get(thread)) == identity:
        _recent.pop(thread, None)


def latest(thread: str) -> str | None:
    body = _recent.get(thread)
    return body.decode("utf-8", "replace") if body else None
