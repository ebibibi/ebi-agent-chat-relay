# Private jobs: run your own commands on time

Put an ordinary command in a file on your machine, and the relay runs it when you say, records how
it ended and keeps its output. No AI turn, cron or second scheduler is needed. The decision behind
it is [ADR-0061](adr/0061-run-every-local-job-on-one-engine.md).

## Your first job

1. Make the folder `jobs.d` beside the relay's database (`data/jobs.d` by default), or name another
   one in `CCDB_JOBS_DIR`. Only your account may write to it: `chmod 700 data/jobs.d`. The folders
   above it count too ([Trust](#trust)).
2. Add a file whose name ends in `.toml`:

   ```toml
   [jobs.nightly_report]
   name = "Nightly report"
   command = ["python3", "report.py"]
   working_dir = "/srv/example"

   [[jobs.nightly_report.schedules]]
   time = "21:30"
   ```

3. Run `ccdb jobs check`. It validates the files and prints the next runs, without running anything.

A running Console picks the file up within seconds and lists the job under
[**🗓 Schedules**](schedules.md#private-jobs-on-the-screen).

## Settings of a job

| Setting | Meaning | Default |
| --- | --- | --- |
| `command` | Required. A list: the program and its arguments. There is no shell; for one, write `["bash", "-c", "..."]` | |
| `name`, `group` | Shown in the list | The ID, none |
| `working_dir` | Absolute path, or `~/...` | Your home folder |
| `timeout_seconds` | 1 second to 7 days. Then the command and everything it started are ended | 3600 |
| `retries` | 0–5, after 10, 20, 40, 80 and 160 seconds | 0 |
| `notify_on` | `"failure"`: once on failure with no retry pending, until the job succeeds again. `"all"`: after successes and failures with no retry pending. See [When a job fails](#when-a-job-fails); push notifications only | `"failure"` |
| `concurrency_group` | Jobs with the same text run one at a time; the others wait. The time limit starts with the command, not with the wait | None |
| `enabled` | `false`: the job begins paused. Only its **first** state; afterwards pausing and resuming in the Console decide, whatever the file says | `true` |
| `uses_ai` | `true`: the command starts AI work, and the Console offers [which AI](#jobs-that-use-an-ai) | `false` |
| `pass_env` | Names of variables the job may see although the relay keeps them back: `["CCDB_API_URL"]`. See [Environment](#environment) | None |

The ID (`nightly_report`) has up to 64 characters of `a-z`, `0-9`, `-` and `_`, starting with a
letter. State and results belong to it, so do not give an old ID to a different job.

## Jobs that use an AI

A command can start work for an agent. Say so in its file, and the Console lets you choose the AI
under **🗓 Schedules → ⚙️ AI of your jobs, and check details**:

```toml
[jobs.issue_review]
name = "Issue review"
command = ["bash", "-c", '''
curl -sf -X POST "$CCDB_API_URL/api/spawn" -H "Content-Type: application/json" \
  -d '{"prompt": "Review the open issues.", "job_id": "issue_review"}'
''']
uses_ai = true
pass_env = ["CCDB_API_URL"]
```

- **`job_id` applies the choice**: give `POST /api/spawn` the ID of the job and no `ai`. The choice
  counts from the next run, and the Console shows which AI the last run had.
- A command that runs an AI itself can ask for its choice:
  `GET $CCDB_API_URL/api/automation/ai-policy/jobs/issue_review`. It answers `404` until somebody has
  saved a choice in the Console.
- `uses_ai` only lists the job there. It starts no AI and changes nothing about the run. A version
  before this setting existed refuses a file that has it, so update the relay and restart
  `ccdb jobs serve` first.

For a prompt without a command of your own, make an [AI schedule](schedules.md) instead.

## When it runs

A job can have several `[[jobs.<id>.schedules]]`. One without any runs only by hand.

| Setting | Meaning |
| --- | --- |
| `id` | Optional name of the schedule |
| `time` | `"HH:MM"` in the machine's time zone, in quotes |
| `every_minutes` | 1–1440 instead of `time`, counted from midnight: `10` means :00, :10, :20 and so on |
| `days` | Any of `"mon"` … `"sun"`, `"1st"` … `"31st"` and `"last"` (of the month). Left out: every day |
| `every_days` | Only when this many calendar days have passed since the job last succeeded |
| `from`, `until` | First and last day, both included: `2030-01-31` |
| `jitter_minutes` | Start up to this many minutes later, at random |
| `max_delay_minutes` | 1–10080. A start later than this is recorded as `skipped` instead, and so is a retry. Left out: a late run still happens, once |
| `on_startup` | `true`: also run whenever the engine starts, on a day that `days`, `every_days`, `from` and `until` allow |

- `days = ["mon", "1st"]` means Mondays **and** the first of the month. `"31st"` skips shorter
  months; use `"last"` for the end of every month.
- **Daylight saving time**: 21:30 stays 21:30. A time the clock skips runs once, right after the
  jump. A time the clock shows twice runs the first time.
- **The engine was off**: however many times were missed, the job runs once when it is back. That
  suits a backup. For a reminder or an announcement set `max_delay_minutes`. After the `until` day a
  missed run is skipped in any case.
- **Still running at its next time**: that time is passed over, also when it belongs to another
  schedule of the same job. Two *different* jobs of one `concurrency_group` wait for each other.
- To run at every start whatever the day, give `on_startup = true` a schedule of its own without
  `days`.
- A new or changed schedule, and a job you resume, continue with the next time. Nothing catches up.

## Long jobs: run them outside the Console

By default the Console runs the jobs, and restarting it interrupts them. For jobs that take longer
than you want to wait with an update, use a process of its own:

1. Set `CCDB_JOBS_HOST=process` for the Console and restart it. It stops running the jobs.
2. Start `ccdb jobs serve` in the same working directory and with the same `.env` as the relay, as a
   service of your system. For systemd:

   ```ini
   [Service]
   WorkingDirectory=/srv/example/relay
   ExecStart=/srv/example/relay/.venv/bin/ccdb jobs serve --wait 3600
   KillMode=mixed
   TimeoutStopSec=3660
   Restart=on-failure

   [Install]
   WantedBy=default.target
   ```

The Console still shows and controls everything. Restarting it no longer touches a job. After an
update of the relay, `ccdb jobs serve` goes on with the old version until you restart it.

**Stopping it.** Asked to stop (SIGTERM or Ctrl+C), it starts nothing more and lets running jobs
finish for `--wait` seconds, 60 unless you say otherwise. What still runs then is interrupted. Asked
a second time, it does not wait. Two lines of the service matter for this:

- `KillMode=mixed`: without it, systemd sends the stop signal to the jobs as well, and they end at
  once.
- `TimeoutStopSec`: at least 30 seconds more than `--wait`. After it, systemd kills everything;
  its own default is 90 seconds.

**Before you restart the machine** or anything else a job needs, ask what is running:

```bash
ccdb jobs status --json
```

```json
{
  "engine": {"state": "running", "host": "process", "stopping": false},
  "running": [
    {"id": "nightly_report", "name": "Nightly report", "started_at": "2030-01-31T21:30:00+01:00"}
  ]
}
```

It only reads, and it answers whichever process runs the jobs. With the engine `stopped`, `running`
lists runs whose end nobody saw; they may still be going on. Built-in routines are not included.

Only one engine runs at a time. A second one exits and says who does. Once `ccdb jobs serve` has run
the jobs, the Console leaves them alone, also while that process is stopped. To go back, stop it, set
`CCDB_JOBS_HOST=console` and restart the Console. On Windows, where a folder cannot be locked, give
every relay a job folder of its own.

## Notice when it stops

An engine that has stopped cannot tell you. Let something else ask:

```bash
ccdb jobs health   # exit 0 only while an engine is at work
```

It fails when there was no sign of life for 90 seconds, or the engine was stopped. Call it from your
monitoring, or from a systemd timer on the same machine. The Console reports it too: in the list,
and with a push notification when it sees `ccdb jobs serve` go silent.

## Results

| Status | Meaning |
| --- | --- |
| `success` | Exit code 0 |
| `failed` | Another exit code, a signal, or it could not start |
| `timeout` | It reached `timeout_seconds` |
| `cancelled` | Someone stopped it |
| `skipped` | It did not start: too late for `max_delay_minutes`, or after its `until` day. Not a failure |
| `interrupted` | The engine stopped or crashed meanwhile. It is never repeated by itself: check what it did first |

The latest 500 results of each job are kept. The output of each run, both streams together, goes to
a file only your account can read, beside the database. A log keeps its last 10 MB, for 30 days, and
all logs together at most 1 GB.

When a command has ended but left something running in the background (`nohup ... &`), the run is
over and the background process is left alone; no time limit applies to it. As a systemd service, it
ends with the service. After a crash of the engine, Linux systems end what an interrupted
run left behind before anything starts again. Elsewhere, check for it yourself.

## When a job fails

The Console reports it, whichever process runs the jobs. What happened while it was off it reports
when it is back.

- **Push notification** to the devices that asked for them: the job's name and status. With
  `notify_on = "failure"` (the default), the first failure with no retry pending is reported, and
  later failures are silent until a success. With `notify_on = "all"`, each success and each
  failure with no retry pending is reported, even if the job was already failing. A cancelled run,
  an ordinary skipped run, or a failed attempt that will be retried sends nothing in either mode.
  A retry skipped because it is too late can report the earlier failure with status `skipped`.
  This follows the `"failure"` rule in either mode, as does an unfinished run discovered after an
  engine restart or a run interrupted on shutdown before its task starts. News older than a day
  is left out.
- **The core event `job.failed`**, for a deployment that handles it, for example to have an agent
  [investigate](core-events.md#alerts-and-failed-jobs). It needs no push notifications and does not
  depend on `notify_on`: it comes once when a job begins to fail, after its retries, and again only
  after a success in between. `failed`, `timeout` and `interrupted` count; `success`, `cancelled` and
  `skipped` do not. After a break there is one event per job, for its latest trouble. Without a
  handler nothing happens.

The event has `job_id`, `job_name`, `status`, `error` (the relay's own words, such as
`Exit code 3.`), `exit_code` if there is one, `schedule`, `trigger` and `run`, the number of the run.
Neither it nor the notification ever has the command, its environment or its output. The log of run
42 is `42.log` in the folder `<relay database>.job-logs`, or
`GET /console/api/schedules/commands/runs/42/log`.

## When a file is wrong

`ccdb jobs check` and the Console name the file and the mistake. A file counts as a whole: with a
mistake in it, its last valid version stays in force, also across restarts, and other files are
unaffected. Two files cannot define the same ID; the one that had it keeps it. Removing a file, or a
job from it, removes the job. Its results stay.

## Trust

- **Files only.** The Console and its API list, pause, resume, run, stop and read a job by ID. They
  never accept a command, path, environment value or schedule.
- A file or folder that another user can write to is refused, including the folders above it. The
  group many Linux systems give each user is fine as long as nobody else is in it. Windows keeps
  such permissions elsewhere and is not checked. Protect the scripts you call yourself.
- Commands run as the engine's user, **without a sandbox**. Keep secrets out of `command`: other
  users of the machine may see the arguments of a running process.

## Environment

A job gets the environment of the process that runs the engine, so moving from the Console to
`ccdb jobs serve` can change what it sees. Set what your jobs need in the service definition, not in
the job file, which has names only.

These settings of the relay are kept from every job that does not name them in `pass_env`, even when
you set them for the engine on purpose:

`API_SECRET_KEY`, `CCDB_AGUI_TOKEN`, `CCDB_AGUI_URL`, `CCDB_ANONYMIZE_REVIEWER_KEY`, `CCDB_API_SECRET`,
`CCDB_API_URL`, `CCDB_BOARD_KEY`, `CCDB_CONSOLE_OIDC_CLIENT_SECRET`, `CCDB_CONSOLE_TOKEN`,
`CCDB_INGEST_TOKEN`, `CCDB_TEAMS_APP_PASSWORD`, `CCDB_TEAMS_QUEUE_URL`, `CCDB_TEAMS_QUEUE_URL_ADD`,
`CLAUDECODE`, `DISCORD_BOT_TOKEN`, `DISCORD_TOKEN`, `DISCORD_WEBHOOK_URL`

A job that reports through a webhook or the relay's API usually needs `DISCORD_WEBHOOK_URL` or
`CCDB_API_URL`. `pass_env` passes on what the engine has; it does not set anything. A name that is
not set is noted in the engine's log.

## Console HTTP contract

Behind the Console's sign-in; writes also need `X-Console-Request: 1`. Private jobs are the rows with
`"source": "command"` in `GET /console/api/schedules`, and `command_engine` there says whether
anything runs them. `skipped_at` is when a job was last skipped; `last_run` is the last real run.
Their results are in `/console/api/schedules/runs`.

| Request under `/console/api/schedules/commands` | Effect |
| --- | --- |
| `PATCH /{id}` with `{"enabled": false}` or `true` | Pause or resume. A run in progress goes on |
| `POST /{id}/run` with `{}` | Run once, also while paused |
| `POST /{id}/stop` with `{}` | End the run and everything it started |
| `GET /runs/{ref}/log` | The last 64 KB of the run's output: `text`, `truncated` |

An unknown ID answers 404, a run that is already there or not there 409, and 503 means that no
engine is running, or that it is stopping.
