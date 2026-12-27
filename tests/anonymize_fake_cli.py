"""A stand-in for the Claude CLI, for computers that do not have it.

It keeps the parts anonymization depends on: the endpoint comes from the
environment and ``--settings`` beats it, a turn is a loop of streamed requests
and local tools, and ``--resume`` sends the stored history again.
"""

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

args = sys.argv[1:]


def option(name):
    return args[args.index(name) + 1] if name in args else None


def emit(**event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


settings = json.loads(Path(option("--settings")).read_text()) if option("--settings") else {}
env = {**os.environ, **settings.get("env", {})}
session = option("--resume") or str(uuid.uuid4())
store = Path(env["CLAUDE_CONFIG_DIR"]) / f"{session}.json"
messages = json.loads(store.read_text()) if store.exists() else []


def ask():
    body = {
        "model": "claude-sonnet-5-6",
        "max_tokens": 100,
        "stream": True,
        "system": [{"type": "text", "text": f"Working directory: {os.getcwd()}"}],
        "messages": messages,
    }
    request = urllib.request.Request(
        env["ANTHROPIC_BASE_URL"] + "/v1/messages?beta=true",
        json.dumps(body).encode(),
        {"content-type": "application/json", "x-api-key": "not-a-key"},
    )
    blocks = {}
    with urllib.request.urlopen(request) as answer:
        for line in answer:
            if not line.startswith(b"data:"):
                continue
            event = json.loads(line[5:])
            if event["type"] == "content_block_start":
                blocks[event["index"]] = {**event["content_block"], "json": ""}
            elif event["type"] == "content_block_delta":
                delta = event["delta"]
                block = blocks[event["index"]]
                for source, target in (("text", "text"), ("partial_json", "json")):
                    if source in delta:
                        block[target] += delta[source]
    result = []
    for block in blocks.values():
        source = block.pop("json")
        if block["type"] == "tool_use":
            block["input"] = json.loads(source)
        result.append(block)
    return result


def run_tool(name, given):
    if name == "Bash":
        return subprocess.run(
            given["command"], shell=True, capture_output=True, text=True, check=False
        ).stdout
    path = Path(given["file_path"])
    text = path.read_text()
    if name == "Edit":
        assert given["old_string"] in text
        path.write_text(text.replace(given["old_string"], given["new_string"]))
        return "edited"
    return text


line = json.loads(sys.stdin.readline())
messages.append({"role": "user", "content": line["message"]["content"]})
emit(type="system", subtype="init", session_id=session)
final, error = "", None
while True:
    try:
        content = ask()
    except urllib.error.HTTPError as exc:
        final, error = exc.read().decode(), True
        break
    except (urllib.error.URLError, OSError):
        # As the real CLI does: keep trying for longer than anyone waits.
        import time

        time.sleep(600)
    messages.append({"role": "assistant", "content": content})
    emit(type="assistant", session_id=session, message={"role": "assistant", "content": content})
    calls = [b for b in content if b["type"] == "tool_use"]
    if not calls:
        final = "".join(b.get("text", "") for b in content)
        break
    results = [
        {
            "type": "tool_result",
            "tool_use_id": b["id"],
            "content": run_tool(b["name"], b["input"]),
        }
        for b in calls
    ]
    messages.append({"role": "user", "content": results})
store.parent.mkdir(parents=True, exist_ok=True)
store.write_text(json.dumps(messages))
emit(
    type="result",
    subtype="error" if error else "success",
    is_error=bool(error),
    result=re.sub(r"\s+$", "", final),
    session_id=session,
    usage={"input_tokens": 1, "output_tokens": 1},
)
