"""ccdb-ask: send the person a decision card from arguments, not hand-written JSON (#1946).

Usage (the relay's agent guide prints the absolute path of this file)::

    python3 ask_cli.py waiting \\
        --title "Publish release 5.3 now?" \\
        --context "CI is green; a release can be rolled back in a minute." \\
        --option "Merge and publish :: merge PR 12 and deploy; revertable" --recommend 1 \\
        --option "Wait for Monday :: ship with the next batch" \\
        --deadline "Today 18:00; otherwise Monday"

A choice that needs a value names its kind as a third part:
``--option "Another day :: reply with the day you enter :: date"``. ``--multi`` lets the
person check several options; ``--input date|text|number|time|datetime`` asks for one value
(with ``--suggest`` chips). Detail parts the card already states are filled by the relay;
add ``--now`` and ``--materials`` (or ``--materials-file``) for what only you know.

Standard library only, so it runs with any ``python3``: the thread and the relay come from
``$DISCORD_THREAD_ID`` and ``$CCDB_API_URL``. The relay accepts every card (it repairs what it
must and says so in ``warnings``); this tool prints the card's id and those warnings.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

MARKERS = {"waiting": "waiting", "question": "waiting", "review": "review", "action": "action"}
MARKERS.update(task="action")
INPUT_KINDS = ("text", "date", "time", "datetime", "number")
SEPARATOR = "::"


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ccdb-ask",
        description="Send the person a decision card (Ebi Agent Chat Relay).",
    )
    p.add_argument(
        "marker",
        choices=sorted(MARKERS),
        help="waiting: a question or choice; review: something to look at; action: a task "
        "only the person can do",
    )
    p.add_argument("--title", required=True, help="what to decide, one sentence")
    p.add_argument("--context", required=True, help="what this is about, from zero")
    p.add_argument(
        "--option",
        action="append",
        default=[],
        metavar="LABEL :: WHAT YOU WILL DO [:: VALUE KIND]",
        help="a button: its label, then what you do when it is chosen (scope, reversible, "
        "cost). Add ':: date' (or text, number, time, datetime) when the choice needs a value",
    )
    p.add_argument(
        "--recommend",
        type=int,
        action="append",
        default=[],
        metavar="N",
        help="the recommended option, counted from 1 (repeatable with --multi)",
    )
    p.add_argument("--deadline", default="", help="by when, and what happens without an answer")
    kind = p.add_mutually_exclusive_group()
    kind.add_argument("--multi", action="store_true", help="the person may check several options")
    kind.add_argument("--input", choices=INPUT_KINDS, help="the person types one value")
    p.add_argument("--suggest", action="append", default=[], help="a suggestion chip (--input)")
    p.add_argument("--placeholder", default="", help="hint inside the value field (--input)")
    p.add_argument("--multiline", action="store_true", help="a text area (--input text)")
    p.add_argument("--key", default="", help="names the card; needed for a second open card")
    for part in ("about", "now", "ask", "choices", "recommendation", "materials"):
        p.add_argument(f"--{part}", default=None, help=f"detail.{part}")
    p.add_argument("--materials-file", type=Path, help="read detail.materials from a file")
    p.add_argument("--due-at", help="ISO 8601 time with offset, when there is a real deadline")
    p.add_argument("--auth", action="store_true", help="the card is a sign-in wait")
    p.add_argument("--ai-minutes", type=int, help="agent work an answer unblocks, in minutes")
    p.add_argument("--if-no-answer-after", help="ISO 8601: proceed with the recommendation then")
    p.add_argument("--scope", help="the approved scope that allows --if-no-answer-after")
    p.add_argument("--thread", default=os.environ.get("DISCORD_THREAD_ID", ""))
    p.add_argument("--api", default=os.environ.get("CCDB_API_URL", ""))
    p.add_argument("--dry-run", action="store_true", help="print the request, send nothing")
    return p


def _option(text: str, index: int, recommended: list[int]) -> dict[str, Any]:
    parts = [part.strip() for part in text.split(SEPARATOR)]
    label = parts[0]
    effect = parts[1] if len(parts) > 1 and parts[1] else label
    option: dict[str, Any] = {"label": label, "effect": effect}
    if index + 1 in recommended:
        option["recommended"] = True
    if len(parts) > 2 and parts[2]:
        option["input"] = parts[2] if parts[2] in INPUT_KINDS else "text"
    return option


def build_request(args: argparse.Namespace) -> dict[str, Any]:
    """The JSON body of the mark, from parsed arguments."""
    body: dict[str, Any] = {
        "title": args.title,
        "context": args.context,
        "options": [_option(o, i, args.recommend) for i, o in enumerate(args.option)],
        "deadline": args.deadline,
    }
    if args.multi:
        body["type"] = "multi"
    elif args.input:
        body["type"] = "input"
        value: dict[str, Any] = {"kind": args.input}
        if args.suggest:
            value["suggestions"] = args.suggest
        if args.placeholder:
            value["placeholder"] = args.placeholder
        if args.multiline:
            value["multiline"] = True
        body["input"] = value
    if args.key:
        body["key"] = args.key
    detail = {
        part: getattr(args, part)
        for part in ("about", "now", "ask", "choices", "recommendation", "materials")
        if getattr(args, part)
    }
    if args.materials_file is not None:
        detail["materials"] = args.materials_file.read_text(encoding="utf-8")
    body["detail"] = detail
    if args.due_at:
        body["due_at"] = args.due_at
    if args.auth or args.ai_minutes is not None:
        unblocks: dict[str, Any] = {"kind": "auth" if args.auth else "other"}
        if args.ai_minutes is not None:
            unblocks["ai_minutes"] = args.ai_minutes
        body["unblocks"] = unblocks
    if args.if_no_answer_after:
        body["if_no_answer"] = {"after": args.if_no_answer_after, "scope": args.scope or ""}
    return body


def send(api: str, thread: str, marker: str, body: dict[str, Any]) -> tuple[int, Any]:
    url = f"{api.rstrip('/')}/api/threads/{thread}/{marker}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method="POST", headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    try:
        return status, json.loads(raw.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return status, {"raw": raw.decode("utf-8", "replace")}


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    marker = MARKERS[args.marker]
    body = build_request(args)
    if args.dry_run:
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0
    if not args.api or not args.thread:
        print(
            "ccdb-ask: set CCDB_API_URL and DISCORD_THREAD_ID (or --api/--thread)", file=sys.stderr
        )
        return 2
    try:
        status, reply = send(args.api, args.thread, marker, body)
    except (urllib.error.URLError, OSError) as exc:
        print(f"ccdb-ask: the relay could not be reached: {exc}", file=sys.stderr)
        return 1
    if not 200 <= status < 300:
        print(f"ccdb-ask: HTTP {status}: {json.dumps(reply, ensure_ascii=False)}", file=sys.stderr)
        return 1
    print(f"card sent (request_id {reply.get('request_id', '?')}, marker {marker})")
    for warning in [*reply.get("warnings", []), *filter(None, [reply.get("warning")])]:
        print(f"  note: {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
