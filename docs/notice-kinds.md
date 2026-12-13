# Notice kinds: where a notice without a conversation goes

`POST /api/notify` with no reachable target (no `channel_id`, or an address that was never a
conversation) lands in the standing **🔔 Notifications** conversation on a deployment without
Discord (see #1868). When every scheduler job does that, things the person must do, failures an
agent should fix and plain news share one feed, and the urgent one is buried.

A sender can now say what a notice asks of whom with two optional fields:

| Field | Value | Meaning |
|-------|-------|---------|
| `kind` | `action` | The person must act themselves (an unanswered chat, a meeting in 20 minutes, a promise due tomorrow) |
| | `incident` | An agent should investigate and fix it (a job failing repeatedly, disk usage, a scheduler that stopped, a service outage) |
| | `fyi` | For information only (a video published, Dependabot updates merged, a vendor announcement) |
| `key` | string, ≤ 200 chars | A stable name for the matter, e.g. `teams-unreplied:<chat id>`, `job-failing:nightly_backup`. Used to merge repeats. When absent for `action`/`incident`, the title (or the message's first line) is used |

Everything else (`message`, `title`, `channel_id`, `thread_name`, …) is unchanged.

```bash
curl -X POST http://localhost:8080/api/notify -H "Content-Type: application/json" -d '{
  "message": "Job nightly_backup failed 3 times in a row. Last error: ...",
  "title": "nightly_backup is failing",
  "kind": "incident",
  "key": "job-failing:nightly_backup"
}'
```

## What each kind does

| kind | Delivery | Response |
|------|----------|----------|
| `action` | A 📋 decision request card in the Notifications conversation, so it appears on the Console's secretary home. A newer notice with the same `key` **replaces** the open card instead of adding one. Answering the card (its single "Done" button) closes it and does **not** start an agent turn in Notifications | `{"status": "carded", "request_id", "key", "thread_id"}` |
| `incident` | Opens an investigation thread (a child of the Notifications conversation, the same as `POST /api/spawn`, so the session slots apply) with an English prompt to find and fix the cause. While that thread is open, a repeat with the same `key` is **added to it** (as a queued relay message) at most once per cooldown; repeats inside the cooldown are counted and mentioned with the next one. A thread that finished less than a cooldown ago is not replaced either, so a failure that comes back at once cannot spawn a thread loop. The person only sees the result: the thread marks itself 🏁, or sends a card when only the person can fix it | `{"status": "spawned" \| "forwarded" \| "held" \| "merged", "thread_id"}` |
| `fyi` | Kept, and posted once a day as a single digest message in Notifications. A pending notice with the same `key` is replaced. A day with nothing kept posts nothing | `{"status": "queued"}` |

A notice **without `kind`** behaves exactly as before. An unknown `kind` or a malformed `key` is
refused with 400; an older ccdb ignores both fields, so senders can add them before upgrading.

Kinds only change notices that would land in Notifications. A notice addressed to a reachable
conversation, one with `thread_name` (which opens its own conversation), and every notice on a
deployment that delivers to a Discord channel are delivered as before.

When a kind cannot be honoured, the notice is posted to Notifications as text instead of being
dropped, and the response carries `"rerouted": true`: no decision store or notice store, more
open investigation threads than allowed (`"deferred": true`), or a spawn the relay refused.

## The same failure as an `alert` event

A sender may report one failure twice: as an `alert` core event (`POST /api/events`,
investigated by `EventInvestigationCog`, see [core events](core-events.md)) and as an `incident`
notice. They are matched by text (symbols, punctuation, spacing and case ignored; the first 200
characters compared), so only one thread investigates it:

- an `alert` raised over the API waits `CCDB_ALERT_NOTICE_GRACE_SECONDS` (default 15) and is not
  investigated when an `incident` notice with the same text arrived within 10 minutes — the notice
  path has the key, the cooldown and the open-thread cap;
- an `incident` notice whose text matches an alert already being investigated joins that thread
  (`"status": "merged"`) instead of opening another.

An alert raised from a Discord message is investigated under that message as before.

## Configuration

All optional; the defaults need no setup.

| Variable | Default | Meaning |
|----------|---------|---------|
| `CCDB_NOTIFY_DIGEST_TIME` | `08:00` | Local time (`HH:MM`, host time zone) after which the day's `fyi` digest is posted |
| `CCDB_NOTIFY_INCIDENT_COOLDOWN_SECONDS` | `3600` | Minimum time between two deliveries of the same incident `key` (a repeat to the open thread, or a new thread after one finished) |
| `CCDB_NOTIFY_INCIDENT_MAX_OPEN` | `3` | Investigation threads open at once; beyond it, a new incident is posted as text |
| `CCDB_ALERT_NOTICE_GRACE_SECONDS` | `15` | How long an API `alert` waits for an `incident` notice with the same text before it is investigated on its own (`0`: no wait) |
| `CCDB_NOTIFY_LANG` | `ja` | Language of the card's fixed text and the digest heading (`ja` or `en`) |

## Storage

`notice_fyi` (the digest queue), `notice_incidents` (key → investigation thread, last delivery,
held repeats) and `notice_state` (the day of the last digest) in the session database, created
on start (`claude_discord/database/notice_repo.py`). Action cards are ordinary rows of
`decision_requests` with `origin = "notify"`.
