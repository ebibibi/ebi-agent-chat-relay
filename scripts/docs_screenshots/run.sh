#!/usr/bin/env bash
# Take the documentation screenshots of the Ebi AI Console from fictional sample data.
#
#   NODE_PATH=/path/to/node_modules scripts/docs_screenshots/run.sh [en|ja ...]
#
# Starts a throwaway Console from this checkout in an empty home directory, on ports that a
# running relay does not use (API 18099, Console 18100 by default). A stand-in replaces the
# agent CLI, so no account, quota or real conversation is involved. The vault and the items
# come from examples/demo/goals-<lang>. Images land in docs/images/guide/<lang>/.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(git -C "$here" rev-parse --show-toplevel)
API_PORT=${DOCS_SHOTS_API_PORT:-18099}
CONSOLE_PORT=${DOCS_SHOTS_CONSOLE_PORT:-18100}
langs=("$@")
[ ${#langs[@]} -gt 0 ] || langs=(en ja)

for port in "$API_PORT" "$CONSOLE_PORT"; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    echo "port $port is in use; set DOCS_SHOTS_API_PORT / DOCS_SHOTS_CONSOLE_PORT" >&2
    exit 2
  fi
done

pid=""
stop() {
  [ -n "$pid" ] || return 0
  kill -TERM -- "-$pid" 2>/dev/null || true
  for _ in $(seq 100); do kill -0 -- "-$pid" 2>/dev/null || break; sleep 0.2; done
  kill -KILL -- "-$pid" 2>/dev/null || true
  pid=""
}
trap stop EXIT

# start <env file> <log>
start() {
  (cd "$root" && exec setsid env -i HOME="$home" PATH="$home/bin:$PATH" LANG=C.UTF-8 \
    "$root/.venv/bin/ccdb" start --env "$1") >"$2" 2>&1 </dev/null &
  pid=$!
  for _ in $(seq 200); do
    curl -fs -o /dev/null -H "Authorization: Bearer $token" \
      "http://127.0.0.1:$CONSOLE_PORT/console/api/me" && return 0
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.3
  done
  echo "the Console did not start:" >&2
  cat "$2" >&2
  return 1
}

for lang in "${langs[@]}"; do
  scenario="$root/examples/demo/goals-$lang"
  [ -d "$scenario" ] || { echo "no scenario for $lang" >&2; exit 2; }
  home=$(mktemp -d)
  token=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  mkdir -p "$home/bin" "$home/work"
  install -m 755 "$here/agent.py" "$home/bin/claude"
  "$root/.venv/bin/python" -m claude_discord.demo reset --scenario "$scenario" \
    --vault "$home/vault" --data-root "$home/data"
  goals_note=$(cd "$home/vault" && find 02_Contexts -name 'goals.md' -o -name '目標.md' | head -1)
  base="CCDB_FRONTENDS=console
API_PORT=$API_PORT
CCDB_CONSOLE_PORT=$CONSOLE_PORT
CCDB_CONSOLE_TOKEN=$token
CCDB_DATA_ROOT=$home/data
CLAUDE_WORKING_DIR=$home/work"
  printf '%s\n' "$base" >"$home/standalone.env"
  printf '%s\nEBI_WORKSPACE_NOTES_FOLDER=%s\nCCDB_CONSOLE_GOALS_NOTE=%s\nCLAUDE_WORKING_DIR=%s\n' \
    "$base" "$home/vault" "$goals_note" "$home/vault" >"$home/workspace.env"
  out="$root/docs/images/guide/$lang"
  mkdir -p "$out"
  # $1 = phase, $2 = service log (holds the one-time setup code for the first passkey)
  shots() {
    local code
    code=$(grep -o 'setup code: [A-Z0-9-]*' "$2" | tail -1 | cut -d' ' -f3 || true)
    DOCS_SHOTS_BASE="http://localhost:$CONSOLE_PORT" DOCS_SHOTS_STATE="$home/browser.json" \
      DOCS_SHOTS_SETUP_CODE="$code" node "$here/shots.cjs" "$1" "$lang" "$out"
  }

  echo "== $lang: Console alone"
  start "$home/standalone.env" "$home/standalone.log"
  shots standalone "$home/standalone.log"
  stop

  echo "== $lang: with a goals note"
  start "$home/workspace.env" "$home/workspace.log"
  (set -a; . "$home/workspace.env"; set +a
   "$root/.venv/bin/python" -m claude_discord.demo seed --scenario "$scenario" \
     --url "http://127.0.0.1:$CONSOLE_PORT" --vault "$home/vault")
  shots workspace "$home/workspace.log"
  stop
  echo "logs: $home"
done
