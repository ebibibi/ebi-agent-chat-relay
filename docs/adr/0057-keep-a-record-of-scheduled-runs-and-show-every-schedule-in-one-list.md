---
type: adr
id: ADR-0057
title: Keep a record of scheduled runs and show every schedule in one list
decision: Record each run of an AI task beside the task, use up one-time work when it starts, and read AI tasks, routines and external jobs into one list without merging their engines.
status: accepted
date: 2026-12-30
decided_by: ai
scope: repository
amended_by: [ADR-0062]
extends: [ADR-0027, ADR-0049]
---

# ADR-0057: Keep a record of scheduled runs and show every schedule in one list

## Context

The relay has three timers: AI tasks (`scheduled_tasks`), built-in routines and an operator's
external scheduler. A person asks one question of all of them: what runs next, and did the last run
work? AI tasks, the kind most people need, kept only the time of their last run. A failure was a
line in the log. One-time work was switched off *after* its run, so an error left it on and it ran
again a day later.

## Decision

- **A row per run** in `scheduled_task_runs`, written at the start and completed at the end. A run
  the process did not survive is still on record, and the next start marks it interrupted. The task's
  name is copied, so results outlive the task. If the history cannot be written, the work still runs.
- **One-time work is used up before it runs.** At most once is right for "remind me" and "publish
  this": repeating a half-done action by surprise is worse than showing an interrupted run and
  letting a person run it again.
- **Never infer success.** A run whose agent did not say how it ended has failed. An external job
  that sends no result is unknown.
- **One list, three engines.** The Console reads the three into one shape and keeps each engine as it
  is. Tasks can be edited there, routines switched, external jobs only read: one writer per schedule
  (ADR-0049).
- **Attention belongs to the schedule.** Its latest run failed and nobody checked that run. A
  success clears it, a new failure raises it again.
- **Agents are told how to schedule** in a short section of every conversation's instructions. A
  request such as "every morning" otherwise ends in an explanation of cron.

## Alternatives

- *Turn AI tasks into routines.* Routines are functions an administrator installs. Tasks are data
  anyone may add; merging them would blur that boundary and break `/api/tasks`.
- *Read results from the conversations.* A conversation says what was said, not whether the run that
  filled it was started, cut off or never opened.
- *Retry failed tasks automatically.* A prompt can have acted before it failed. The person decides.

## Consequences

The database gains two tables and one nullable column; nothing existing changes. One-time work cut
off by a crash is no longer repeated. The instruction adds about 1,500 characters to each
conversation's system prompt, the same text on every turn, so it stays in the prompt cache.
