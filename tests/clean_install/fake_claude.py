#!/usr/bin/env python3
"""Stands in for the ``claude`` CLI: no network, no login. Counts the turns of each session.

The count proves that a conversation really continued: a lost session answers "turn 1" again.
"""

import json
import os
import sys
import uuid
from pathlib import Path


def emit(**message: object) -> None:
    print(json.dumps(message), flush=True)


def main(args: list[str]) -> int:
    if "--version" in args:
        print("2.1.0 (Claude Code)")
        return 0
    if "stream-json" not in args:
        print("{}")
        return 0
    store = Path.home() / ".fake-claude"
    store.mkdir(exist_ok=True)
    resumed = args[args.index("--resume") + 1] if "--resume" in args else None
    session = resumed or str(uuid.uuid4())
    counter = store / session
    if resumed and not counter.exists():
        error = f"No conversation found with session ID: {session}"
        emit(type="result", subtype="error_during_execution", is_error=True, result="",
             errors=[error], session_id=session)  # fmt: skip
        return 1
    turn = int(counter.read_text()) + 1 if counter.exists() else 1
    # The relay may stop this process at any moment; the next one must not find an empty file.
    written = store / f"{session}.{os.getpid()}"
    written.write_text(str(turn))
    written.replace(counter)
    prompt = sys.stdin.readline().strip()
    text = f"Stand-in reply, turn {turn}."
    emit(type="system", subtype="init", session_id=session, model="stand-in", tools=[])
    if prompt:
        print(prompt, flush=True)  # --replay-user-messages
    content = [{"type": "text", "text": text}]
    message = {"role": "assistant", "model": "stand-in", "content": content}
    emit(type="assistant", session_id=session, message=message)
    emit(type="result", subtype="success", is_error=False, result=text, session_id=session,
         duration_ms=5, usage={"input_tokens": 1, "output_tokens": 1})  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
