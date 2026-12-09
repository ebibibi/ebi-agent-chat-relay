---
type: kb
title: Antigravity quota cleanup masks a timeout with ProcessLookupError
symptom: Antigravity usage probe failed ends with ProcessLookupError from proc.kill()
status: solved
date: 2026-12-10
updated: 2026-12-10
component: [console, antigravity_quota]
tags: [subprocess, timeout, cancellation]
scope: context
context: ebi-agent-chat-relay
---

# Antigravity quota cleanup masks a timeout with ProcessLookupError

## Symptom and cause

The Console logs `Antigravity usage probe failed` with `ProcessLookupError`
while cleaning up a timed-out `agy usage --json` subprocess. The child has
already exited when `proc.kill()` runs. That secondary exception masks the
original timeout and skips `proc.wait()`. Cancellation uses the same cleanup
path and can lose its original exception too.

## Resolution

Suppress only `ProcessLookupError` around `proc.kill()`, then await `proc.wait()`
and re-raise the original timeout or cancellation. Other cleanup failures remain
visible. Checking `returncode` alone cannot prevent an exit between the check
and the signal.

Run regression coverage with:

```bash
uv run pytest tests/test_antigravity_quota.py tests/test_console_usage.py tests/test_antigravity_account_pool.py -q
```

This fixes cleanup, not the underlying CLI timeout. The Console still reports
usage as unavailable when the probe fails; the timeout remains observable.

Related: [Issue #1875](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1875).
