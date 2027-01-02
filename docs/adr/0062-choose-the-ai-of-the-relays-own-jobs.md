---
type: adr
id: ADR-0062
title: Choose the AI of the relay's own jobs, and drop the external scheduler's job list
decision: The per-job AI screen lists the relay's private jobs whose file says uses_ai = true. Reading another scheduler's job list over CCDB_AUTOMATION_JOBS_URL is removed.
status: accepted
date: 2027-01-02
decided_by: human
scope: repository
amends: [ADR-0027, ADR-0057, ADR-0061]
---

# ADR-0062: Choose the AI of the relay's own jobs, and drop the external scheduler's job list

## Context

ADR-0027 put the AI choice per job into the Console when the jobs themselves ran elsewhere. The list
of jobs came from another scheduler's HTTP API, in a shape that one installation had. ADR-0061 then
gave the relay an engine of its own, but the screen kept asking the other scheduler. Everybody
without one saw an empty screen, and the relay's own jobs never appeared there.

## Decision

1. **The screen lists private jobs.** A job takes part when its file says `uses_ai = true`.
2. **The mark is declared, not guessed.** A command is opaque to the relay. Searching it for the name
   of a CLI would be wrong in both directions, and listing every job would offer a choice that has no
   effect on most of them.
3. **The external list is removed**: `CCDB_AUTOMATION_JOBS_URL`, its rows in Schedules and their
   results. A setting that is still there is ignored.
4. **The policy and its API stay** as ADR-0027 describes them: `/api/automation/ai-policy` and
   `job_id` in `POST /api/spawn`. Stored choices keep working, and a job ID remains an opaque string.
5. **A stored choice is always shown**, also when its job has no mark or is gone. Saving replaces the
   whole policy, so an entry without a row would be lost without a word.

## Consequences

- An installation that showed another scheduler's jobs no longer sees them. It can move them to
  private job files. Its jobs can still start work with `job_id`, and choices already stored apply.
- A job file with `uses_ai` is refused as a whole by an engine that predates it. Update the relay and
  restart `ccdb jobs serve` before adding the mark.
