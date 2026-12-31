"""How the relay and its embedded HTTP servers stop."""

#: Seconds a request in progress gets to finish when the relay stops. aiohttp waits 60 by
#: default, which one open browser tab could turn into a minute of downtime per restart.
STOP_GRACE_SECONDS = 5.0

_stopping = False


def note_stopping(stopping: bool = True) -> None:
    """The process was told to stop: agents that end now were ended with it."""
    global _stopping  # noqa: PLW0603
    _stopping = stopping


def is_stopping() -> bool:
    return _stopping
