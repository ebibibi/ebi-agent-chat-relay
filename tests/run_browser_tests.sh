#!/usr/bin/env bash
# Run Console browser tests, one share of the files at a time: tests/run_browser_tests.sh [share/shares]
#
# Many of these tests watch timing, and a busy machine can upset one. A file that fails is run once
# more, alone, after the others: failing twice fails the run, failing once is reported as a warning.
# A real defect fails both times. A warning that keeps coming back is a test to repair.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

share="${1:-1/1}"
if [[ ! "$share" =~ ^([1-9][0-9]*)/([1-9][0-9]*)$ ]] || (( BASH_REMATCH[1] > BASH_REMATCH[2] )); then
  echo "usage: $0 [share/shares], for example 2/3" >&2
  exit 2
fi
index="${BASH_REMATCH[1]}" shares="${BASH_REMATCH[2]}"
pattern="${BROWSER_TESTS:-tests/*.browser.cjs}"
mapfile -t files < <(compgen -G "$pattern" | sort | awk -v i="$index" -v n="$shares" 'NR % n == i % n')
if (( ${#files[@]} == 0 )); then
  echo "no browser tests match $pattern" >&2
  exit 1
fi

logs="$(mktemp -d)"
trap 'rm -rf "$logs"' EXIT
export logs
run_one() {
  local log="$logs/${1//\//_}"
  if node --test --test-reporter=spec "$1" > "$log" 2>&1; then echo "ok    $1"; else echo "FAIL  $1"; touch "$log.failed"; fi
}
export -f run_one
printf '%s\0' "${files[@]}" | xargs -0 -n 1 -P "${BROWSER_JOBS:-2}" bash -c 'run_one "$1"' _

broken=0
for file in "${files[@]}"; do
  log="$logs/${file//\//_}"
  [[ -e "$log.failed" ]] || continue
  echo; echo "=== first failure: $file"; cat "$log"
  echo "=== again, alone: $file"
  if node --test --test-reporter=spec "$file"; then
    echo "::warning file=$file::Failed once, then passed alone. Repair its timing."
  else
    echo "::error file=$file::Failed twice."
    broken=$((broken + 1))
  fi
done
echo; echo "${#files[@]} files, $broken failed twice"
(( broken == 0 ))
