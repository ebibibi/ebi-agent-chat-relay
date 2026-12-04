---
type: adr
id: ADR-0034
title: Backfill the placement of older threads, and let an upper goal hold a context
decision: A slow background pass asks the triage model, once per thread state, which Workspace entry an older thread nobody placed belongs to, and stores a sure answer as an inferred binding. An upper goal in the focus note may list contexts on its projects line; threads bound to such a context and to none of its projects go under that goal. A context still never becomes a project goal.
status: accepted
date: 2026-12-03
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0033
---

# ADR-0034: Backfill the placement of older threads, and let an upper goal hold a context

## Context

ADR-0033 made every Workspace project a goal and counts the threads no goal holds. Measured on the
owner's board (30 days, 966 work items): 359 were under a project, 405 were bound only to a
context, and 202 were bound to nothing. The owner asked whether existing threads could be placed
automatically, as far as possible.

Two causes:

- Triage guesses a thread's Workspace entry only when the thread has new activity (its basis is the
  last activity). Threads that finished before the guess existed, or that went quiet, are never
  asked again.
- Most context-only threads were bound by the session itself (`recorded`: it wrote the context's
  `log.md` or `single-actions.md`). That binding is right — the work really was context work — and
  must not be overwritten by a guess. They are unplaced only because a context has no definition
  of done (ADR-0033).

## Decision

- **Backfill, once per thread state.** A background pass (3 threads every 2 minutes, one call at a
  time, the triage model and its 0.7 threshold) asks about threads that no person decided
  (`pinned`, "No Workspace", a `goal:` tag) and no session recorded: open threads and threads
  finished in the last 14 days (the window the Goals view looks at), bound to nothing or only to a
  context that has projects inside it. The question is placement only, not a full triage, so a
  finished thread gets no priority or next step. A context-bound thread is asked with that
  context's projects first and moves only to a project. The answer is written through the same
  rank-checked binding as triage's (`inferred`), and the thread is marked in `workspace_backfill`
  with its basis (last activity and current binding); it is asked again only when that changes.
  `CCDB_CONSOLE_PLACEMENT_BACKFILL=0` turns it off.
- **An upper goal may hold a context.** On a goal's projects line, a wikilink to any note of a
  context, or the context's path written as text, links that context; so does a link anywhere in
  the goal's section to the context's `single-actions.md` or `AGENTS.md`. A thread bound to that
  context (or a sub-context) and to no project goes under the goal, after a person's choice, the
  project's goal and the parent's goal; the deepest linked context wins. The context is drawn on
  the goal card. It is still not a project goal: it has no definition of done, and threads bound to
  a project inside it follow that project.

## Considered and rejected

- **Let the model choose the goal.** Rejected in ADR-0029 and still rejected: the person decides
  what a goal holds. The model only says which Workspace entry a conversation is about, the same
  question triage already asks.
- **Re-guess `recorded` context threads.** The session's own write is stronger evidence than a
  guess, and the binding rank (`pinned` > `recorded` > `inferred` > `heuristic`) exists to keep it.
  Linking the context from a goal places those threads without touching their binding.
- **Make a context a goal of its own.** A context has no done-when; ADR-0033's judgement stands.
- **Run the backfill inside triage.** Triage builds a full answer (priority, readiness, effort) for
  open work; a finished thread needs none of that, and a separate slow pass keeps the backlog from
  delaying triage of live threads.

## Consequences

- After deployment the backlog drains over a few hours (about 90 threads an hour at most); the cost
  is one small model call per thread, once.
- Which context belongs under which goal is the person's choice, written in the focus note; the
  Console proposes nothing by itself.
- A thread re-asked after new activity is also re-guessed by triage when it is open; both write the
  same `inferred` binding, so the later answer wins.

> Extended by [ADR-0035](0035-let-projects-in-a-goal-linked-context-follow-it.md): a project inside a linked context that no goal links now follows the context.
