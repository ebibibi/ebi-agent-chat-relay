"""The only command the Console finder's agent may run (#1972): two read-only lookups.

    finder_tool.py search <words…>     GET $CCDB_API_URL/api/search?q=…&body=1
    finder_tool.py messages <thread_id> GET $CCDB_API_URL/api/threads/<id>/messages?limit=30

It accepts nothing else: no method, URL, header or file can be chosen by the caller,
so allowing this script lets the agent read the relay and never change it.
Standard library only, so it starts fast under ``python -I``.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

MAX_QUERY_CHARS = 500
MESSAGE_LIMIT = 30
MAX_OUTPUT_CHARS = 20000
TIMEOUT_SECONDS = 30


def build_url(base: str, args: list[str]) -> str | None:
    """The GET URL for *args*, or None when they are not one of the two lookups."""
    if len(args) < 2:
        return None
    command, rest = args[0], args[1:]
    if command == "search":
        query = " ".join(" ".join(rest).split())
        if not query or len(query) > MAX_QUERY_CHARS:
            return None
        params = urllib.parse.urlencode({"q": query, "body": "1", "limit": "30"})
        return f"{base}/api/search?{params}"
    if command == "messages" and len(rest) == 1 and rest[0].isdigit() and len(rest[0]) <= 25:
        return f"{base}/api/threads/{rest[0]}/messages?limit={MESSAGE_LIMIT}"
    return None


def main(argv: list[str]) -> int:
    base = (os.environ.get("CCDB_API_URL") or "").rstrip("/")
    if not base.startswith(("http://127.0.0.1:", "http://localhost:")):
        print("finder_tool: the relay API is not available", file=sys.stderr)
        return 2
    url = build_url(base, argv)
    if url is None:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        print(f"finder_tool: HTTP {exc.code}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"finder_tool: {exc}", file=sys.stderr)
        return 1
    # The relay escapes non-ASCII; plain text is shorter for the agent to read.
    with contextlib.suppress(ValueError):
        body = json.dumps(json.loads(body), ensure_ascii=False)
    print(body[:MAX_OUTPUT_CHARS])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
