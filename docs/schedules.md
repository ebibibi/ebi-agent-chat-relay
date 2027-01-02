# Schedules

Work that starts by itself: a news summary every morning, a review of open issues on Mondays, a
follow-up tomorrow at nine. Each run is a normal conversation, so you can read what happened and
carry on from there.

## Ask for one

Say it in a conversation:

> Every weekday at 9, sum up the new issues in this repository.

The agent registers the schedule and tells you when it runs next. It knows how because the relay
tells it so in every conversation while the scheduler is on.

## Three kinds, one list

| Kind | What runs | Who changes it |
| --- | --- | --- |
| **AI task** | A prompt, in a conversation | You or an agent |
| **[Built-in routine](routines.md)** | A function the administrator installed; no AI | Run once, on or off |
| **External job** | A job of your own scheduler | Read only here |

The relay's own clock and time zone decide when a task runs. "9:00" stays 9:00 when daylight saving
time starts or ends.

**One-time work runs once.** It is used up when it starts, so a run that fails, cannot open its
conversation or is cut off by a restart is not repeated by accident. Run it by hand, or give it a
new date.

## Results

The relay records every run of an AI task: when it started and ended, its conversation, the start
of the answer and, if it failed, why. It keeps the latest 50 runs of each task and about 2,000 in
all. Results stay when a task is renamed or deleted.

| Status | Meaning |
| --- | --- |
| `running` | Still working |
| `success` | The run finished. Whether the answer is any good is for you to judge |
| `waiting` | The agent stopped to ask you something |
| `failed` | It ended with an error, or never said how it ended |
| `cancelled` | Someone stopped it |
| `interrupted` | A restart or crash cut it off |
| `timeout`, `pending` | Only routines and external jobs: too slow; needs a look |
| `unknown` | An external job that did not report a result |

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
- Times are ISO 8601. Without an offset they are read in the relay's time zone. Send `thread_id`
  as text: it is too long for a JSON number in a browser.
- A job that starts its conversation through `POST /api/spawn` with its `job_id` needs no
  `thread_id`: the relay links the conversation itself.

The list is read at most once a minute. If it cannot be read, the screen says so and shows the rest.
