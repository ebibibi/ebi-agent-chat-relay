# How a turn ends: no conversation without a next step

When no turn is running, a conversation is in exactly one of three states:

| State | How it gets there | In the Console |
|---|---|---|
| **It needs you** | the agent sent a card (❓ 👀 📋), or the turn failed (⚠️) | **Inbox** |
| **It is finished** | you marked it done, or the agent proposed it (🏁) | **Done?** / **Done** |
| **It resumes by itself** | something below starts its next turn | **Running / waiting**, ⏳ with the reason |

"The agent stopped without saying whose move it is" is not a state a new turn can leave behind.
This works on Discord, Teams and the Console, needs no plugin or external scheduler, and is on by
default ([ADR-0059](adr/0059-settle-every-turn-with-a-next-step.md)).

## What resumes by itself

| Reason | Shown as |
|---|---|
| a registered [wait](waits.md) | after a job outside finishes |
| an enabled scheduled task bound to the conversation, a `ScheduleWakeup` included | its next run |
| a reserved restart it asked to continue after, or reports on (upgrade notices) | after the restart |
| an unfinished child thread that reports back to it | after a child thread reports |

A paused task does not count, and neither does a child that stopped, finished or was not asked to
report. On the board API, `awaiting_job` is true and `resume` is `{"by": "wait" | "schedule" |
"restart" | "child", "at": "<ISO 8601>" | null}`. A snooze goes before a schedule, a restart or a
child, so a snoozed thread stays under **Snoozed**.

## When a turn ends in none of them

1. **One follow-up.** The relay resumes the same session once and asks the agent to choose: propose
   completion, send a card, or register what wakes it. If the reply also ended with a question left
   in the text, both are asked in that one follow-up.
2. **A card.** If that did not settle it, the relay sends you a card: carry on, or mark it complete.

The relay never completes a conversation on its own judgment. The follow-up is skipped, and the card
sent right away, when somebody pressed Stop (asking would restart what you just stopped) or when
the agent cannot reach the relay.

Nothing extra runs when a marker, a wait, a schedule, a queued message or a child already decides
it. Conversations you snoozed, pinned or paused, standing ones (AI Lounge, Notifications) and goal
sessions are left alone.

The check runs at the end of a turn and nowhere else. Conversations that stopped before you
upgraded stay as they are until their next turn.

| Also covered | Result |
|---|---|
| The agent's process went away without a result | ⚠️, and a scheduled run is recorded as failed. Not when the relay itself is stopping: that turn resumes after the restart |
| `POST /api/spawn` or `/api/ingest` with `auto_start: false` | a card that asks whether to start |
| A reserved restart is cancelled or fails | a card for each conversation that wanted to continue after it |
| The relay crashed during a turn and the turn is not resumed | the notice, and ⚠️ |

## Turns nobody started

A wait's result, a message from another session, a restart and a scheduled prompt are not your
answer. The marker from before them stays, so a 🏁 or an open question is still there afterwards.
Your own reply clears it. An automatic turn replaces it when something changed: the agent sets
another marker, the turn fails, or it registers a new wait or wakeup (which takes 🏁 off). A
completion already scheduled from [evidence](auto-complete.md) is cancelled when more work arrives.

## Turning it off

`CCDB_SETTLE_TURNS=0` turns off the follow-up, the card and the clearing of markers by a new wait.
What the board shows does not change.
