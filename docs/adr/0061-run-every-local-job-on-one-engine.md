---
type: adr
id: ADR-0061
title: Run every local job on one engine
decision: Let the relay's own engine run built-in jobs and an operator's private command jobs alike, in the Console or in a process of its own, and show standard jobs that need an optional provider before it is installed.
status: accepted
date: 2027-01-01
decided_by: human
scope: repository
amended_by: [ADR-0062]
extends: [ADR-0014, ADR-0057]
amends: [ADR-0027, ADR-0049]
---

# ADR-0061: Run every local job on one engine

## Context

Two things were treated as one: the *engine* that decides when something runs, and the *jobs* it
runs. ADR-0049 gave the Console an engine for built-in routines, but only with a fixed interval and
only for Python functions registered at startup. Anyone with ordinary commands to run at 7:00 on
weekdays still needs a second scheduler. The maintainer's own installation has one, so it does not
exercise what everyone else receives.

The jobs differ between people. The engine need not.

## Decision

**One engine, two kinds of local job.**

| Kind | Defined by | Same for everyone |
| --- | --- | --- |
| Standard job | This package, or an optional provider's documented interface | Yes |
| Private job | The operator, in a file on their own machine | No. Never in this repository |

AI tasks (`scheduled_tasks`) keep their table and `/api/tasks`. The maintainer's installation will
use this engine for all its jobs. The external scheduler integration (ADR-0027) stays available to
others and is no longer how this project expects to be run.

### Private jobs are files, never requests

- Definitions are `*.toml` files in one directory: `CCDB_JOBS_DIR`, by default `jobs.d` beside the
  relay's database. A missing or empty directory means no private jobs.
- A command is an argument list started without a shell. Someone who wants a shell writes
  `["bash", "-c", "..."]`.
- The Console and the HTTP API may list, pause, resume, run, stop and read a job by its ID. They never
  accept a command, path, environment value or schedule for one.
- A file or directory that another user can write to is refused.
- An invalid file is reported in the Console and leaves the last valid version of its jobs in
  force. It never removes them silently. Other files are unaffected.

```toml
[jobs.nightly_report]
name = "Nightly report"
command = ["bash", "-c", "./report.sh"]
working_dir = "/srv/example"
timeout_seconds = 600
retries = 1
notify_on = "failure"            # or "all"
concurrency_group = "reports"    # one at a time within a group
group = "Reports"                # heading in the list
enabled = true                   # only the first state; afterwards pause and resume decide
pass_env = ["REPORT_WEBHOOK"]    # names only: relay settings this job may see

[[jobs.nightly_report.schedules]]
id = "nightly"
time = "21:30"                   # or every_minutes = 10
days = ["mon", "wed", "1st"]     # weekdays, or days of the month; omitted = every day
every_days = 3                   # optional: at least this many days since the last success
from = 2027-01-01                # optional, inclusive
until = 2027-12-31               # optional, inclusive
jitter_minutes = 10              # optional, random delay
max_delay_minutes = 60           # optional: later than this, record it as skipped
on_startup = false
```

Relay credentials are not passed to a job unless its file names them. A job may have several
schedules. Clock times use the machine's time zone, as in `schedule_rules`.

### Long jobs must survive a Console update

The Console restarts whenever it is updated, and a job may run for hours. So the engine can be
hosted in two ways, with the same code, files, database and Console screen:

- **In the Console** (default): nothing to install. A restart interrupts running jobs, which is
  recorded and reported.
- **In a process of its own** (`ccdb jobs serve`): recommended for long jobs. Restarting the Console
  does not touch it. The Console reads and controls it.

Standard jobs are functions of the running Console and stay in it; the separate process owns the
private jobs. `CCDB_JOBS_HOST` says which host is meant to own them, because a lock alone cannot
tell an owner that is restarting from one that is gone. Asked to stop, the process starts nothing
new and lets running jobs finish, up to a limit.

An exclusive lock decides the owner. A second host does not run anything and says who does. There is
never a moment in which both dispatch.

### Results

- A run is recorded before it starts. Exit code 0 is success. A run whose end nobody saw is
  interrupted, never successful, and is not repeated automatically.
- Output goes to a private log file per run, with a size and age limit. The Console shows its end
  to the signed-in owner. Notifications carry the job's name and status, never its output.
- A timeout or cancellation ends the whole process group.
- A time missed while the engine was off runs once, not once per missed time. That suits a backup
  and not a reminder, so a schedule can set `max_delay_minutes`.
- `ccdb jobs status --json` says what is running, for anything that must not interrupt it, such as
  a script that restarts the machine.
- The engine writes a heartbeat. `ccdb jobs health` exits non-zero when it is stale, so something
  *outside* the engine can notice that it stopped. The Console shows the same state.

### Standard jobs show what they need

The schedules screen lists every standard job, including one whose provider is absent. Such a job
says in one or two sentences what it does, that it needs the optional provider, and links to the
provider's page. It has no switch that cannot work, raises no alert, and does not count as a
failure. The Console remains complete without it.

When the provider is installed, the owner switches the job on in the same place, without editing
environment variables or restarting. The Console offers only installations it found and checked
itself. It never accepts a path from the browser.

## Moving from another scheduler

1. Convert definitions and compare the next run times of both engines without running anything.
2. Move a small group: switch it off in the old scheduler, confirm it is idle, then switch it on
   here. Never the other way round.
3. Watch real results before the next group. Going back is the same step in reverse.
4. Stop the old scheduler only when it owns nothing.

An update of this package never performs any of these steps.

## Alternatives

- *Extend the external integration and keep two engines.* Everyone but the maintainer would run the
  less tested one.
- *Create command jobs in the browser.* Convenient, but a stolen Console session would become
  arbitrary code that runs every night. Files keep that behind access to the machine.
- *Use cron or systemd timers.* Not on every platform, and history, retries and pausing would need a
  second system anyway.
- *Merge AI tasks into the same files.* Anyone may add a prompt from a conversation; that is their
  point. ADR-0057 explains the boundary.

## Consequences

The engine becomes more important: if it stops, everything stops. The separate process, the
heartbeat and an outside check answer that risk and are part of the first version. Existing
routines, their state and `register_routine` keep working.
