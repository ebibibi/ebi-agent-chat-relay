# Run trusted routines in the Console

A routine calls an administrator-installed async Python function on a fixed interval.
The Console owns the timer. It needs no AI turn, Workspace installation, external
scheduler or Discord login. Existing scheduled messages and external AI policy jobs
keep their own schedules. Disable the corresponding external timer before migrating
a job. The engine cannot deduplicate work started elsewhere.

## Check a goal without starting AI

In **🗓 Schedules → Standard jobs**, choose **Goal consistency check → Run once now**.
The outcome appears under **Results**. **Needs a look** means a completed Console
goal still has open work, or a connected Workspace tree has discrepancies.
Inspect linked conversations in Goals and use the tree's discrepancy list if present.
The check reads existing records. It never starts an agent or changes a goal.
**Resume** repeats it every 24 hours. New installations leave it paused.

## Add a custom check

Install the [Console](console.md) extra and configure a standalone instance with
`CCDB_FRONTENDS=console`, `API_PORT=8099` and `CCDB_CONSOLE_PORT=8100` on free
loopback ports. Keep the instance, its Python imports, working directory and database
under administrator control, outside any vault or agent-writable directory.
Use this trusted launcher in place of `python -m claude_discord.main`:

```python
# launch.py
import asyncio
import shutil

from claude_discord.main import main
from claude_discord.routines import register_routine


async def check_space():
    usage = await asyncio.to_thread(shutil.disk_usage, ".")
    if usage.free < 1024**3:
        return "pending"  # review low disk space
    return "success"


if __name__ == "__main__":
    register_routine(
        "disk_space", check_space, name="Disk space", interval_seconds=3600,
        timeout_seconds=15, retries=1,
    )
    asyncio.run(main())
```

Run `python launch.py`, sign in, open Schedules and run Disk space once.
Check its result before enabling the hourly timer. Reserve the IDs
`goal-check`, `workspace-delivery` and `note-filing` for Console features.

## Trust and scheduling

- Register once before Console startup. Use a unique public ID matching
  `[a-z][a-z0-9_-]{0,63}` and a display name of 1–120 characters. All authenticated
  Console operators can trigger, enable and pause every registered job. Only register
  actions suitable for those operators. Removing the registration removes access
  on restart. Never recycle IDs, as their history and enabled state persist.
- Functions run with relay privileges. This is **not a sandbox**. Never execute vault
  content, import code from writable locations or interpret data as commands.
  Keep secrets out of IDs, display names and application logs. The engine stores
  status codes and timestamps, discarding exception text and arbitrary results.
- A zero-argument handler must yield to asyncio, propagate cancellation, clean up
  in `finally` and await all work. Use idempotent actions. A timeout requests
  cancellation and holds the slot through cleanup. Blocking code, detached work,
  threads and remote side effects cannot be forcibly stopped by asyncio.
- `enabled=False` seeds the first launch. An enabled job first runs after
  `interval_seconds` (10–31536000). Subsequent intervals start at completion.
  The timer starts after the Console binds its listener. If the port is busy,
  overdue work stays scheduled for the next successful start. Missed intervals
  coalesce into one run. Manual runs replace the current countdown.
  Disabling cancels active work and clears scheduled retries.
- `None` and `"success"` succeed. `"pending"` records a need for human review
  and resumes the normal interval without an alert or retry. Exceptions,
  `"failed"`, invalid returns and timeouts (default 60 seconds, range 1–86400)
  count as failures. Enabled jobs retry up to `retries` times (0–5, default 0)
  after 10, 20, 40, 80 and 160 seconds. A disabled manual run gets one attempt.
  Terminal failures and interrupted runs emit a warning and attempt Console Web
  Push when configured, subject to quiet hours. Each routine alerts once until
  its next success, even across restarts. Pending review and cancellation do
  not clear the incident. All attempts remain visible within the history limit.
  Check history even if push is unavailable or suppressed during quiet hours.
- Use one Console per local database. SQLite exclusively locks the adjacent
  `.routines` file. A second Console still serves conversations and Goals,
  but its routines API returns 503. Stop the other owner and restart the
  second instance to take over. The last 20 attempts per ID
  survive restart. Clean shutdown requests cancellation. After a crash a running
  marker becomes interrupted and the next normal interval starts from recovery.
  Verify external effects before rerunning an interrupted action.

## Console HTTP contract

Use Console authentication and send `X-Console-Request: 1` with JSON writes.
Under `/console/api/automation/routines`:

| Request | Effect |
| --- | --- |
| GET | Returns `{"routines":[...]}` with ID, name, enabled, interval_seconds, timeout_seconds, retries, next_run_at, running and history |
| PUT /{id} with `{"enabled":false}` or `{"enabled":true}` | Pause or enable |
| POST /{id}/run with `{}` | Start immediately, even while paused |

Writes return `{"ok":true}` on acceptance. Refresh GET for results. Invalid payloads
return 400, unknown IDs 404 and overlapping starts 409. Starting or enabling a standard job
whose optional provider is not ready also returns 409, and GET leaves it out while it is off. Each history entry has
`attempt` (one-based), `started_at`, `finished_at` and `status` (running, success,
pending, failed, timeout, cancelled or interrupted), newest first. Times are UTC
ISO 8601 strings or null. The API accepts no function names, paths or arguments.
