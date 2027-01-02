#!/usr/bin/env bash
# Clean-machine test: install as the README says, use the Console in a browser, restart it,
# then upgrade from the newest release, roll back and upgrade again.
#
#   tests/clean_install/run.sh            # needs git, uv, Python 3.12+, Node with Playwright
#
# Run it on a machine (or VM) with nothing else on ports 8099 and 8100. Everything lands in a
# temporary home. A stand-in replaces the agent CLI, so it needs no account and spends no quota.
# See docs/clean-install-test.md.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(git -C "$here" rev-parse --show-toplevel)

if [ -z "${CLEAN_INSTALL_HOME:-}" ]; then
  # Start over with an empty environment: none of this machine's settings may help.
  home=$(mktemp -d)
  exec env -i CLEAN_INSTALL_HOME="$home" HOME="$home" PATH="$home/bin:$PATH" LANG=C.UTF-8 \
    NODE_PATH="${NODE_PATH:-}" SHOTS="${SHOTS:-$home/shots}" \
    PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}" \
    bash "${BASH_SOURCE[0]}"
fi

for port in 8099 8100; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    echo "port $port is in use: run this on a machine without a relay" >&2
    exit 2
  fi
done

mkdir -p "$HOME/bin" "$SHOTS"
install -m 755 "$here/fake_claude.py" "$HOME/bin/claude"
pid=""
step() { printf '\n== %s\n' "$*"; }

stop() {
  [ -n "$pid" ] || return 0
  local began=$SECONDS
  kill -TERM -- "-$pid" 2>/dev/null || true
  while kill -0 -- "-$pid" 2>/dev/null; do
    if [ $((SECONDS - began)) -gt 20 ]; then
      kill -KILL -- "-$pid" || true
      pid=""
      echo "the relay did not stop within 20 seconds" >&2
      return 1
    fi
    sleep 0.2
  done
  pid=""
}
trap stop EXIT

# start <directory> <log>
start() {
  log=$2
  (cd "$1" && exec setsid uv run ccdb start) >"$log" 2>&1 </dev/null &
  pid=$!
  for _ in $(seq 150); do
    curl -fs -o /dev/null http://localhost:8100/ && return 0
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.2
  done
  echo "the Console did not start:" >&2
  cat "$log" >&2
  return 1
}

setup_code() { grep -o 'setup code: [A-Z0-9-]*' "$log" | tail -1 | cut -d' ' -f3; }
browser() {
  node "$here/browser.cjs" "$@" && return 0
  echo "the service log of that step ($log):" >&2
  tail -n 60 "$log" >&2
  return 1
}

# Only the version under test must be quiet; an old release cannot be fixed any more.
quiet() {
  if grep -nE '\[(ERROR|CRITICAL)\]|^Traceback' "$1"; then
    echo "errors in the service log above ($1)" >&2
    return 1
  fi
}

step "Serve this checkout in place of the public repository"
git init -q --bare -b main "$HOME/origin.git"
git -C "$HOME/origin.git" fetch -q "$root" '+HEAD:refs/heads/main' '+refs/tags/*:refs/tags/*'
git config --global url."$HOME/origin.git".insteadOf \
  https://github.com/ebibibi/ebi-agent-chat-relay.git
git config --global advice.detachedHead false

step "Install with the README's own commands"
python3 "$here/quickstart.py" "$root/README.md" | tee "$HOME/quickstart.sh"
mkdir "$HOME/new"
(cd "$HOME/new" && bash -e "$HOME/quickstart.sh")
new="$HOME/new/ebi-agent-chat-relay"

step "First use"
start "$new" "$HOME/new-1.log"
browser first "$HOME/new.json" "$(setup_code)"
stop
quiet "$HOME/new-1.log"

step "After a restart"
start "$new" "$HOME/new-2.log"
browser again "$HOME/new.json" 3
stop
quiet "$HOME/new-2.log"

previous=$(git -C "$HOME/origin.git" tag -l | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | tail -1)
[ -n "$previous" ] || { echo "no release tag: fetch the tags first" >&2; exit 2; }
old="$HOME/old"
use() { git -C "$old" checkout -q "$1" && (cd "$old" && uv sync -q --extra console); }

step "Start with $previous"
git clone -q https://github.com/ebibibi/ebi-agent-chat-relay.git "$old"
cp "$new/.env" "$old/.env"
use "$previous"
start "$old" "$HOME/old-1.log"
browser basic "$HOME/old.json" "$(setup_code)"
stop

turn=3
for version in main "$previous" main; do
  step "Switch from the running data to $version"
  use "$version"
  start "$old" "$HOME/old-$turn.log"
  browser continue "$HOME/old.json" "$turn"
  stop
  [ "$version" != main ] || quiet "$HOME/old-$turn.log"
  turn=$((turn + 1))
done

step "Clean install, restart, upgrade and rollback passed"
