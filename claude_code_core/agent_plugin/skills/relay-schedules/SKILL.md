---
name: relay-schedules
description: Schedule work in Ebi AI Console (Ebi Agent Chat Relay). Create, list, change, pause or delete work that starts by itself, and find out why a run failed. Use when the user wants something every day, on certain days, every few hours or once later, asks what is scheduled, or asks what the Console can automate. Prefer this over cron or cloud schedules inside the relay.
---

# Schedules in Ebi AI Console

The relay you run in can start work by itself. You register it over HTTP; the user sees it under
**[🗓 Schedules](/#schedules)** in the Console, with every result.

`CCDB_API_URL` is the relay's address. If it is missing, you are not running in the relay: say so and
stop. If a call answers `503`, scheduling is off in this installation: say so. Do not fall back to cron.

## When to offer it

- The user asks for something regular or later: register it.
- The user keeps asking for the same thing, or a result will be out of date soon: say in one line that
  it can run by itself, and wait for a yes. Do not register work nobody asked for.
- You wait for a build or another job to end: that is a wait (`POST /api/waits`), not a schedule.

## 1. Settle what is missing

You need what to do, when, and what to report. Take a sensible time and say which one you took,
instead of asking, unless a wrong guess would cost something. Ask first when a run would send, publish,
pay or delete: nobody is watching when it runs.

## 2. Write a prompt that stands alone

Each run opens a new conversation that knows nothing of this one. The prompt must hold:

- the task, with full paths, addresses and names. Not "the repository we talked about"
- where the last run stopped, if that matters: "since yesterday", or a file it reads and updates
- what to report, how long, and what to say when there is nothing new
- what it must not do

No passwords or tokens in it: everyone who can open the Console can read it.

## 3. Register it

```bash
curl -s -X POST "$CCDB_API_URL/api/tasks" -H "Content-Type: application/json" -d '{
  "name": "Weekday issue summary",
  "prompt": "<the whole instruction>",
  "weekdays": ["mon", "tue", "wed", "thu", "fri"],
  "anchor_time": "09:00",
  "run_immediately": false,
  "from_thread": '"$DISCORD_THREAD_ID"'
}'
```

| When | Fields |
| --- | --- |
| Every day | `"anchor_time": "09:00", "interval_seconds": 86400` |
| Certain days | `"weekdays": ["mon", "thu"], "anchor_time": "09:00"` |
| Every N hours | `"interval_seconds": 21600`, no `anchor_time` |
| Once | `"run_at": "2030-05-04T09:00:00+09:00"`, nothing else about time |

- Times are in the relay's time zone. Give `run_at` with an offset.
- `name` is the title the user sees, in their language. It must be unique: `409` means it is taken.
- Always send `from_thread`. Work asked for in an anonymized conversation is then anonymized too.
- `"channel_id": "console"` opens the conversations in the Console. Send it when this conversation is
  in the Console. Without it, a Discord installation uses its main channel.
- `"thread_id": <id>` continues that conversation each time instead of opening a new one.
- `run_immediately` is `true` unless you say otherwise. Send `true` only when the user wants a try now.
- `working_dir`, and `backend` with `model`, are optional. Without them it runs like a new conversation.

Quotes in a long prompt break the shell. Write the JSON to a file and use `--data-binary @file`.

## 4. Tell the user

The answer holds `id` and `next_run`. Say the title and when it runs next, and that they can change,
pause, try or check it under [🗓 Schedules](/#schedules). If the call failed, say so. Never say it is
scheduled without an `id`.

## Change, pause, delete

```bash
curl -s "$CCDB_API_URL/api/tasks"                       # all of them, with their id
curl -s -X PATCH "$CCDB_API_URL/api/tasks/<id>" -H "Content-Type: application/json" \
  -d '{"enabled": false, "from_thread": '"$DISCORD_THREAD_ID"'}'   # pause; true resumes
curl -s -X DELETE "$CCDB_API_URL/api/tasks/<id>"
```

`PATCH` takes `prompt`, `anchor_time`, `weekdays` (`null` means every day), `interval_seconds`,
`working_dir`, `backend`, `model` and `enabled`. A new title, or a new date for one-time work, is set on
the screen. Change or delete only what the user means: list first, and name the one you will touch.
Many entries can be follow-ups other conversations booked for themselves.

## When a run failed

```bash
curl -s "$CCDB_API_URL/api/tasks/<id>/runs"             # the latest 20, newest first
curl -s "$CCDB_API_URL/api/threads/<thread_id>/messages?limit=30"
```

Each run has `status`, `error`, the start of the answer and the `thread_id` of its conversation. Read
that conversation before you guess.

| Status | What to do |
| --- | --- |
| `failed` | Read the error. Often a path, a sign-in, or a prompt that relied on an earlier conversation |
| `interrupted` | The relay restarted. It is not repeated by itself: offer **Run once now** on the screen, whose labels follow its language |
| `waiting` | The run asked the user something. Point to its conversation |
| `cancelled` | Someone stopped it. Nothing to repair |

`success` means the run ended, not that its answer is right.

## Not here

The screen also lists built-in checks and, where the operator connected one, jobs of another
scheduler. `/api/tasks` does not hold those. Jobs of another scheduler are changed there, not here.
