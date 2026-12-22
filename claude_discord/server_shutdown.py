"""How the embedded HTTP servers stop."""

#: Seconds a request in progress gets to finish when the relay stops. aiohttp waits 60 by
#: default, which one open browser tab could turn into a minute of downtime per restart.
STOP_GRACE_SECONDS = 5.0
