# Private jobs: run your own commands on time

Put an ordinary command in a file on your machine, and the relay runs it when you say, records how
it ended and keeps its output. No AI turn, cron or second scheduler is needed. The decision behind
it is [ADR-0061](adr/0061-run-every-local-job-on-one-engine.md).

## Your first job

1. Make the folder `jobs.d` beside the relay's database (`data/jobs.d` by default), or name another
   one in `CCDB_JOBS_DIR`. Only your account may write to it: `chmod 700 data/jobs.d`.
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

A running Console picks the file up within seconds. `GET /console/api/schedules` lists the job with
your other [schedules](schedules.md).

## Settings of a job

| Setting | Meaning | Default |
| --- | --- | --- |
| `command` | Required. A list: the program and its arguments. There is no shell; for one, write `["bash", "-c", "..."]` | |
| `name`, `group` | Shown in the list | The ID, none |
| `working_dir` | Absolute path, or `~/...` | Your home folder |
| `timeout_seconds` | 1 second to 7 days. Then the command and everything it started are ended | 3600 |
| `retries` | 0–5, after 10, 20, 40, 80 and 160 seconds | 0 |
| `notify_on` | `"failure"`: once, until the job succeeds again. `"all"`: after every run | `"failure"` |
| `concurrency_group` | Jobs with the same text run one at a time; the others wait | None |

The ID (`nightly_report`) has up to 64 characters of `a-z`, `0-9`, `-` and `_`, starting with a
letter. State and results belong to it, so do not give an old ID to a different job.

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
| `on_startup` | `true`: also run whenever the engine starts |

- `days = ["mon", "1st"]` means Mondays **and** the first of the month. `"31st"` skips shorter
  months; use `"last"` for the end of every month.
- **Daylight saving time**: 21:30 stays 21:30. A time the clock skips runs once, right after the
  jump. A time the clock shows twice runs the first time.
- **The engine was off**: however many times were missed, the job runs once when it is back. After
  the `until` day it does not.
- **Still running at its next time**: that time is skipped.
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
   ExecStart=/srv/example/relay/.venv/bin/ccdb jobs serve
   Restart=on-failure

   [Install]
   WantedBy=default.target
   ```

The Console still shows and controls everything. Restarting it no longer touches a job. Restarting
`ccdb jobs serve` does interrupt jobs, so do that when none is running; after an update of the relay
it goes on with the old version until then.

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
| `interrupted` | The engine stopped or crashed meanwhile. It is never repeated by itself: check what it did first |

The latest 500 results of each job are kept. The output of each run, both streams together, goes to
a file only your account can read, beside the database. A log keeps its last 10 MB, for 30 days, and
all logs together at most 1 GB. Notifications carry the job's name and status, never its output.

When a command has ended but left something running in the background, the run is over and the
background process is left alone. After a crash of the engine, Linux systems end what an interrupted
run left behind before anything starts again. Elsewhere, check for it yourself.

## When a file is wrong

`ccdb jobs check` and the Console name the file and the mistake. A file counts as a whole: with a
mistake in it, its last valid version stays in force, also across restarts, and other files are
unaffected. Two files cannot define the same ID; the one that had it keeps it. Removing a file, or a
job from it, removes the job. Its results stay.

## Trust

- **Files only.** The Console and its API list, pause, resume, run, stop and read a job by ID. They
  never accept a command, path, environment value or schedule.
- A file or folder that another user can write to is refused, including the folders above it.
  Windows keeps such permissions elsewhere and is not checked. Protect the scripts you call yourself.
- Commands run as the engine's user, **without a sandbox**, with its environment except the relay's
  own credentials (`CCDB_API_URL` is removed with them). Keep secrets out of `command`: other users
  of the machine may see the arguments of a running process.

## Console HTTP contract

Behind the Console's sign-in; writes also need `X-Console-Request: 1`. Private jobs are the rows with
`"source": "command"` in `GET /console/api/schedules`, and `command_engine` there says whether
anything runs them. Their results are in `/console/api/schedules/runs`.

| Request under `/console/api/schedules/commands` | Effect |
| --- | --- |
| `PATCH /{id}` with `{"enabled": false}` or `true` | Pause or resume. A run in progress goes on |
| `POST /{id}/run` with `{}` | Run once, also while paused |
| `POST /{id}/stop` with `{}` | End the run and everything it started |
| `GET /runs/{ref}/log` | The last 64 KB of the run's output: `text`, `truncated` |

An unknown ID answers 404, a run that is already there or not there 409, and 503 means that no
engine is running.
