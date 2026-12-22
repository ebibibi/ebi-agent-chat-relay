#!/usr/bin/env python3
"""Stands in for the ``claude`` CLI while the documentation screenshots are taken.

No network, no login, no quota. It answers in the language of the request with a short,
fictional reply chosen by keywords, so the screenshots show a conversation that reads
naturally. Based on tests/clean_install/fake_claude.py.
"""

import json
import re
import sys
import uuid
from pathlib import Path

REPLIES = [
    (
        ("plan", "計画"),
        (
            "Here is a first plan. Nothing is changed until you approve it.\n\n"
            "1. **This week** — write the release checklist from the last three releases.\n"
            "2. **Next release** — Priya runs it; you only watch the channel.\n"
            "3. **Before your holiday** — remove the two steps that still need your login.\n\n"
            "Shall I start with step 1?",
            "最初の計画です。承認いただくまで何も変更しません。\n\n"
            "1. **今週** — 直近3回のリリースからチェックリストを書く\n"
            "2. **次のリリース** — 田中さんが回し、あなたは見ているだけにする\n"
            "3. **休暇の前に** — まだあなたの権限が必要な2つの手順をなくす\n\n"
            "1から始めますか？",
        ),
    ),
    (
        ("first", "最初", "まず"),
        (
            "Start with the release checklist: only you can write it today, and it "
            "unblocks the other two steps. I drafted an outline from the last three releases. "
            "Shall I turn it into a checklist for Priya?",
            "まずリリースのチェックリストからがおすすめです。今日あなたにしか書けないもので、"
            "ほかの2つの手順もこれで進められます。直近3回のリリースから骨組みを作りました。"
            "田中さん向けのチェックリストに仕上げましょうか？",
        ),
    ),
    (
        ("meeting", "会議", "定例"),
        (
            "Three recurring meetings end after 17:30. Two of them can move to the morning without "
            "changing anyone else's day. I drafted the invitations; nothing has been sent.",
            "17時半以降に終わる定例が3つあります。そのうち2つは、ほかの人の予定を変えずに朝へ移せます。"
            "招待の文面を下書きしました。まだ送っていません。",
        ),
    ),
]
DEFAULT = (
    "Done. I kept the notes as they were and listed what I found below. Tell me if you want "
    "me to go further.",
    "できました。ノートはそのままにして、分かったことを下にまとめました。続けるなら教えてください。",
)


def emit(**message: object) -> None:
    print(json.dumps(message), flush=True)


def reply_for(prompt: str) -> str:
    japanese = bool(re.search(r"[\u3040-\u30ff]", prompt))
    lowered = prompt.lower()
    for keys, (english, ja) in REPLIES:
        if any(key in lowered for key in keys):
            return ja if japanese else english
    return DEFAULT[1] if japanese else DEFAULT[0]


def main(args: list[str]) -> int:
    if "--version" in args:
        print("2.1.0 (Claude Code)")
        return 0
    if "stream-json" not in args:
        print("{}")
        return 0
    resumed = args[args.index("--resume") + 1] if "--resume" in args else None
    session = resumed or str(uuid.uuid4())
    store = Path.home() / ".stand-in"
    store.mkdir(exist_ok=True)
    (store / session).touch()
    line = sys.stdin.readline().strip()
    try:
        prompt = json.loads(line)["message"]["content"]
        if isinstance(prompt, list):
            prompt = " ".join(str(part.get("text", "")) for part in prompt)
    except (ValueError, KeyError, TypeError):
        prompt = line
    text = reply_for(str(prompt)[-4000:])
    emit(type="system", subtype="init", session_id=session, model="stand-in", tools=[])
    if line:
        print(line, flush=True)  # --replay-user-messages
    content = [{"type": "text", "text": text}]
    message = {"role": "assistant", "model": "stand-in", "content": content}
    emit(type="assistant", session_id=session, message=message)
    emit(type="result", subtype="success", is_error=False, result=text, session_id=session,
         duration_ms=5, usage={"input_tokens": 1, "output_tokens": 1})  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
