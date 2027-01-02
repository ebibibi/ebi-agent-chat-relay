# Schedules

![The Schedules screen: a failure to check, what runs next, the schedules and their results](images/schedules/schedules.png)

Work that starts by itself: a news summary every morning, a review of open issues on Mondays, a
follow-up tomorrow at nine. Each run is a normal conversation, so you can read what happened and
carry on from there.

## Make your first one

1. Open **🗓 Schedules** in the menu.
2. Pick a template, such as **Morning news**, and change the text to what you want.
3. Press **Create and try it now**. The result appears under **Results** when the run ends; press
   **Open conversation** to read it and ask for more.

It then runs at its time while your computer is awake and the Console is running. A time that passed
meanwhile runs once, when they are back. You need no server to start;
[Keep schedules running](always-on.md) helps when work has to start on time.

**Nobody is there to answer a permission question.** See that the trial run reaches the end without asking
for one, or [settle the permissions first](#permissions-when-nobody-is-there).

From a conversation that went well, choose **▾ Details → 🗓 Make this a schedule**. Its title and your
first message are filled in. Each run can open a new conversation or continue that one.

## Ask for one

Say it in a conversation:

> Every weekday at 9, sum up the new issues in this repository.

The agent registers the schedule and tells you when it runs next. It can also change or pause one and
find out why a run failed. It knows how because the relay tells it so in every conversation while the
scheduler is on, and comes with a skill for the details. There is nothing to install.

You can start the skill yourself with `/relay-schedules`. Claude Code and pi load it at every start;
your own skill folders are not touched, and a skill of yours with the same name comes first in the
list. Codex and the others read the same text from the relay (`GET /api/skills/relay-schedules`).

## Four kinds, one list

| Kind | What runs | Who changes it |
| --- | --- | --- |
| **AI task** | A prompt, in a conversation | You or an agent |
| **[Built-in routine](routines.md)** | A [standard job](#standard-jobs), or a function the administrator installed; no AI | Run once, on or off |
| **[Private job](private-jobs.md)** | A command of yours, from a file on this machine | Run once, stop, on or off. What it does: only the file |
| **External job** | A job of your own scheduler | Read only here |

The relay's own clock and time zone decide when a task runs. "9:00" stays 9:00 when daylight saving
time starts or ends.

**One-time work runs once.** It is used up when it starts, so a run that fails, cannot open its
conversation or is cut off by a restart is not repeated by accident. Run it by hand, or give it a
new date.

### On the screen

- A number beside **🗓 Schedules** counts the schedules whose last run failed and nobody checked.
  They are at the top of the screen, with **Run again** and **Checked**.
- **Next** shows three. Work that repeats within two hours comes after everything else there, so a
  check every five minutes does not hide the morning report.
- **Run once now** also works while a schedule is paused, and does not move its regular time.
- **Resume** continues from the next regular time; it does not catch up.
- One-time work is listed apart from what repeats. Once over, it folds away; the latest 20 stay
  in the list, and their results under **Results**. **Choose a new date** makes one run again.
- Agents book their own follow-ups as one-time work. They are named after the conversation they
  continue.
- **AI for external jobs, and check details** at the bottom opens the
  [per-job AI choice](console.md#automation-ai) and the settings of the built-in checks.

### Private jobs on the screen

They appear as soon as there is a [job file](private-jobs.md). Without one, the screen does not mention
them.

- They are listed by their `group`. Each heading counts what failed last time, what is running and what
  is paused, so a folded group does not hide a failure. Inside, failed jobs come first.
- **Run once now**, **Pause** and **Resume** work as above. **Stop this run** ends the run and
  everything it started, after a question.
- **Show log** opens the end of the run's output, and follows it while the job runs.
- When more than five jobs need a look, the latest five are at the top, with the rest one press away.
- The screen says what runs the jobs: the Console, or `ccdb jobs serve`. If that has stopped, or a file
  has a mistake, it says so at the top, with the file's name.

Nothing here adds a job or changes what one does. That is only possible in the files. Mistakes in a file
are described in English, in the words of `ccdb jobs check`.

### Permissions when nobody is there

With the standard settings Claude Code asks before it runs most commands. The question waits two minutes.
Without an answer that step is refused, the agent goes on without it, and the run can still say that it
finished. Commands of your own and standard jobs never ask.

- **Claude Code**: put `CCDB_PERMISSION_MODE=auto` in the file `.env` in the Console's folder (create it if there
  is none) and restart the Console. Claude Code then allows what it judges safe and can still refuse the rest. This applies to every conversation, not
  only to schedules. To go back, remove the line and restart.
  [All permission modes](guide/getting-started.md#permission-modes--what-works-in--p-mode).
- **Codex** never asks. Its sandbox decides what it can write, so a step outside it fails.

Then press **Run once now** and read the conversation.

### Standard jobs

These come with the Console and use no AI. Everyone has the same list.

| Job | What it does | Needs |
| --- | --- | --- |
| **Goal consistency check** | Looks for work left on achieved goals and records that disagree | Nothing |
| **File notes** | Files the records the AI writes in each conversation into your notes, every minute | [Ebi Workspace](console.md#optional-ebi-workspace) 2.5 or later, on macOS or Linux |

The Console finds Ebi Workspace by itself where Claude Code or Codex installed it for you, and looks
again about once a minute. There is no path to enter.

| The screen says | Meaning |
| --- | --- |
| What it needs, and a link | Ebi Workspace is not installed. Nothing is wrong, and nothing is counted as a failure |
| Your version cannot be switched on from here | It is installed, but older than 2.5. Update the plugin |
| What is in the way | For example, the notes folder is not under Git |
| **Switch on** | Ready. The choice survives restarts; **Pause** switches it off |

**Also bring in new contexts without a review** is off. A new context holds `AGENTS.md`, which instructs
agents, so it waits for a person to check it. Switch this on only if you trust everyone who can write to
your notes. The choice appears when the installed version offers it.

**File notes** files only what a conversation finished writing. If the agent may not write to your notes, there
is nothing to file. For Claude Code, see [permissions](#permissions-when-nobody-is-there). Codex's standard
sandbox does not let it write to the Git data of your notes. Allow your notes folder and its `.git` in
`~/.codex/config.toml`, with your own paths; if an entry is already there, change it instead of adding a
second one:

```toml
sandbox_mode = "workspace-write"

[sandbox_workspace_write]
writable_roots = ["/home/you/notes", "/home/you/notes/.git"]
```

This was checked on Linux, not with Codex on macOS.

Ebi Workspace is a separate product; everything else on this screen works without it. If something else
already files your notes, stop that first. [How it works, and the setting for administrators](workspace-delivery.md).

### Rules

The Console's API and the [demo scenarios](demo.md) write a rule like this:

| Rule | Runs |
| --- | --- |
| `{"type": "daily", "time": "09:00"}` | Every day |
| `{"type": "weekdays", "time": "09:00"}` | Monday to Friday |
| `{"type": "weekly", "time": "09:00", "weekdays": ["mon", "thu"]}` | On those days |
| `{"type": "hours", "hours": 6}` | Every 6 hours, up to 168 |
| `{"type": "once", "at": "2030-05-04T09:00"}` | Once; without an offset, in the relay's time zone |

## Results

The relay records every run of an AI task: when it started and ended, its conversation, the start
of the answer and, if it failed, why. It keeps the latest 50 runs of each task and about 2,000 in
all. Results stay when a task is renamed or deleted.

Narrow the list with **AI schedules**, **External jobs** and **Failures only**; press one again, or
**All**, to widen it. The first two appear when an external scheduler's jobs are listed, whose frequent
runs would otherwise bury the AI's answers. For the same reason a built-in routine shows consecutive
runs with the same outcome once; **Results** on its own row shows them all.

| Status | Meaning |
| --- | --- |
| `running` | Still working |
| `success` | The run finished. Whether the answer is any good is for you to judge |
| `waiting` | The agent stopped to ask you something |
| `failed` | It ended with an error, or never said how it ended |
| `cancelled` | Someone stopped it |
| `interrupted` | A restart or crash cut it off |
| `skipped` | A private job that would have started later than it allows |
| `timeout`, `pending` | Not for AI tasks: too slow; needs a look |
| `unknown` | An external job that did not report a result, or a private job whose engine stopped |

`failed`, `interrupted` and `timeout` **need attention** until you check them or a later run of the
same schedule ends well. Runs from before this history existed have a time but no result.

### A task that keeps failing

When the last three runs of a recurring AI task all failed, the Console asks once whether to pause
it. The card says what the task does and why each run failed, and links to the runs.

- **Pause** turns the task off. Turn it on again in Schedules; its failures are then counted from
  zero.
- **Keep running** changes nothing, and you are not asked about that task for 14 days.

The relay carries out the tap itself, without starting an agent. A note you add to the tap goes to
the agent in that conversation. A typed answer instead of a tap also goes to the agent, and the
relay does not change the task.

The relay never pauses a task by itself. If you do not answer, the task keeps running and the relay
does not ask about it again for 14 days. A run that ends well, or stops to ask you something, takes
the card away. Runs that a restart cut off or someone
stopped do not count. Without a conversation to put the card in, the task only shows as needing
attention. Built-in routines and external jobs are not asked about.

## Register through the API

```bash
curl -X POST "$CCDB_API_URL/api/tasks" -H "Content-Type: application/json" -d '{
  "name": "Weekday news",
  "prompt": "Sum up the new issues in example/project since yesterday.",
  "weekdays": ["mon", "tue", "wed", "thu", "fri"],
  "anchor_time": "09:00",
  "run_immediately": false
}'
```

| Field | Meaning |
| --- | --- |
| `name`, `prompt` | Required. The name is unique |
| `interval_seconds` | Time between runs, up to ten years. Not needed with `weekdays` or `run_at` |
| `anchor_time` | `"HH:MM"` the runs keep to |
| `weekdays` | Some of `mon` … `sun`; needs `anchor_time` |
| `run_at` | Run once, at this ISO 8601 date and time |
| `run_immediately` | `true` unless you say otherwise: the first run is now |
| `channel_id` | Where conversations open: a channel, or `"console"`. Default: the main channel, without Discord the Console |
| `thread_id` | Continue this conversation instead of opening new ones |
| `from_thread` | The conversation this was asked for in. A task from an anonymized conversation is anonymized |
| `working_dir`, `backend`, `model`, `anonymize` | See the [automation guide](guide/automation.md#scheduled-tasks) |

`GET /api/tasks/{id}/runs` lists the task's latest 20 results. `PATCH` takes the same `weekdays`;
`null` means every day. With `from_thread`, a prompt written in an anonymized conversation makes the
task anonymized.

The Console's own routes are under `/console/api/schedules`, behind its sign-in; every change also
needs its request header. They hold prompts and times. They never accept a command to execute.

## Show the jobs of your own scheduler

Point `CCDB_AUTOMATION_JOBS_URL` at a JSON array, or `{"jobs": [...]}`. Only `id` (or `job_id`) is
required. What a job does not send is shown as unknown, never as a success.

```json
{
  "id": "nightly-report",
  "name": "Nightly report",
  "group": "Reports",
  "enabled": true,
  "schedules": ["0 2 * * *"],
  "next_run_at": "2026-05-05T02:00:00+00:00",
  "runs": [
    {
      "started_at": "2026-05-04T02:00:00+00:00",
      "finished_at": "2026-05-04T02:01:30+00:00",
      "status": "failed",
      "error": "The report server did not answer",
      "thread_id": "1234567890123456789"
    }
  ]
}
```

- `runs`: up to 20, newest first. `started_at` is required in each. `status` is `running`,
  `success`, `failed`, `timeout`, `cancelled` or `interrupted`; anything else becomes `unknown`.
- A scheduler that keeps only the last run can send `last_run_at` with any of `last_status`,
  `last_finished_at`, `last_error` and `last_thread_id` instead of `runs`.
- A job that runs every few minutes fills **Results** with successes. Send its latest run and
  its recent failures only. `error` is shown as it is: keep secrets and long logs out of it.
- Times are ISO 8601. Without an offset they are read in the relay's time zone. Send `thread_id`
  as text: it is too long for a JSON number in a browser.
- A job that starts its conversation through `POST /api/spawn` with its `job_id` needs no
  `thread_id`: the relay links the conversation itself.

The list is read at most once a minute. If it cannot be read, the screen says so and shows the rest.
