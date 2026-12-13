"""ccdb-ask builds a card from arguments and sends it to the relay (#1946)."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from claude_discord import ask_cli
from claude_discord.decision_accept import accept_request

ARGS = [
    "waiting",
    "--title",
    "訪問日をいつにするか",
    "--context",
    "先方から在宅日の候補を聞かれている。返信はあとで直せる。",
    "--option",
    "1/4（月）午前 :: この日で返信を送る",
    "--option",
    "別の日 :: 入れた日で返信を送る :: date",
    "--recommend",
    "1",
    "--deadline",
    "今週中。決まらなければ返信しない",
    "--now",
    "下書きはできている",
]


def test_the_request_is_a_card_the_relay_takes_as_it_is() -> None:
    body = ask_cli.build_request(ask_cli._parser().parse_args(ARGS))
    assert body["options"][0] == {
        "label": "1/4（月）午前",
        "effect": "この日で返信を送る",
        "recommended": True,
    }
    assert body["options"][1]["input"] == "date"
    accepted = accept_request(body, kind="waiting")
    assert accepted.coerced == [], accepted.warnings
    assert accepted.spec.detail["now"] == "下書きはできている"


def test_input_and_multi_cards(tmp_path: Path) -> None:
    materials = tmp_path / "m.md"
    materials.write_text("# 下書き\n本文", encoding="utf-8")
    args = ask_cli._parser().parse_args(
        [
            "action",
            "--title",
            "確認する年分を教えてください",
            "--context",
            "freee の帳簿を1年分だけ読み取ります。入力は変えません。",
            "--input",
            "number",
            "--suggest",
            "2025",
            "--suggest",
            "2026",
            "--materials-file",
            str(materials),
        ]
    )
    body = ask_cli.build_request(args)
    assert body["type"] == "input" and body["input"]["suggestions"] == ["2025", "2026"]
    assert body["detail"]["materials"].startswith("# 下書き")
    spec = accept_request(body, kind="action").spec
    assert spec.type == "input" and spec.input.kind == "number"


def test_dry_run_runs_with_a_bare_python(tmp_path: Path) -> None:
    script = Path(ask_cli.__file__)
    result = subprocess.run(
        [sys.executable, "-I", str(script), *ARGS, "--dry-run"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=True,
    )
    assert json.loads(result.stdout)["title"] == "訪問日をいつにするか"


def test_it_posts_to_the_thread_marker_and_prints_the_warnings(capsys) -> None:
    seen: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            seen["path"] = self.path
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            out = json.dumps({"request_id": 7, "warnings": ["detail filled"]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.handle_request, daemon=True).start()
    api = f"http://127.0.0.1:{server.server_port}"
    code = ask_cli.main([*ARGS, "--api", api, "--thread", "123"])
    server.server_close()
    assert code == 0
    assert seen["path"] == "/api/threads/123/waiting"
    assert seen["body"]["title"] == "訪問日をいつにするか"
    out = capsys.readouterr().out
    assert "request_id 7" in out and "detail filled" in out


def test_without_a_relay_it_says_what_is_missing(monkeypatch, capsys) -> None:
    monkeypatch.delenv("CCDB_API_URL", raising=False)
    assert ask_cli.main([*ARGS, "--api", "", "--thread", ""]) == 2
    assert "CCDB_API_URL" in capsys.readouterr().err
