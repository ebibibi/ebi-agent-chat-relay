---
type: adr
id: ADR-0043
title: Check the goal tree for notes and threads that disagree - rules find, an agent fixes, one check per scope
decision: The relay finds, without a model, the mismatches between the Workspace notes and the threads that a rule can decide (a done thread with its task unchecked, a checked task with its thread open, a closed project or pillar with work still open, a record older than the threads bound to it, bindings to folders that are gone, folders placed nowhere, goal keys naming no pillar). GET /goals/tree/check lists them for the whole tree or one subtree. POST starts a normal board thread whose agent gets the findings as a brief, fixes what is obvious and gathers the rest into one decision request. At most one open check per scope; while it runs the button opens it. Behind the goal tree preview switch.
status: accepted
date: 2026-12-10
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0042
---

# ADR-0043: Check the goal tree for notes and threads that disagree

## Context

With the goal tree (ADR-0042) a person sees the notes and the threads side by side, and the owner
found that they often disagree: a thread finished but its task in `status.md` is still open, a
project is marked done while a thread is still running in it, a status.md last updated weeks
before the threads that moved it. Finding these by hand means opening every folder.

Some of these can be decided by a rule from the files and the board; others need someone to read
what a thread actually did. Asking a model to find everything from scratch is slow, costly and
gives a different list every run.

## Decision

1. **Rules find, deterministically** (`console/goal_tree_check.py`, pure). The kinds:
   `task_open_thread_done`, `task_done_thread_open` (a thread belongs to a task when its title or
   note equals the task text, which is how the board starts one from a task — the same match the
   Focus guide's drift and the finish write-back use), `status_closed_threads_open` (`status:`
   reads as `completed`: completed, or an older done / archived / closed / stopped …),
   `status_unknown` (no `status:`, or a value outside the vocabulary of ADR-0042's addendum;
   read as `active` meanwhile), `pillar_closed_threads_open` (pillar marked
   done or paused, threads under it running or waiting on the person), `record_stale` (a thread
   bound by a person or a recorded binding moved two days or more after the later of `updated:`
   and `最終更新:`; guessed bindings do not accuse a record), `stale_binding`, `loose_node`,
   `unknown_goal`. A scope is the whole tree or one node and everything under it.
2. **The list is free to look at**: `GET /console/api/goals/tree/check[?node=]`, the 📋 button.
3. **An agent fixes from there**: `POST /console/api/goals/tree/check {node, title}` creates a
   normal board item and starts it. The findings (JSON, cut to 30 KB) and the instructions travel
   as a brief beside the title, never as the person's words (`_start_guarded(note=…)`, shared
   with the note viewer's "ask the AI"). The agent may fix records (check off a task, bring
   現在地 / 最終更新 / log.md up to date); it must not finish or message other threads or change a
   status, a pillar or a goal key by itself; what needs the person goes into one decision request.
   It writes only the notes: no commits, pushes, pull requests or posts — the vault is saved by
   its own sync, as for the completion follow-up and every other agent that edits it.
4. **Where the check thread lives**: a folder check is pinned to that folder (reason
   `goal-check`), a pillar check is tagged with that goal, a whole-tree check is unbound. It is an
   ordinary board thread.
5. **One check per scope**: the table `goal_checks (scope, item_id)` remembers which thread checks
   which scope. While one is not done, POST answers it (`existing: true`) and the tree's
   `checks` map turns that scope's 🔍 into a link. Check threads are left out of the findings.
6. **Behind the preview switch**: 404 with the goal tree off.

## Considered and rejected

- **Let the agent find everything**: no stable list, costs a model run just to look, and the
  rule-decidable cases are the majority.
- **Fix the rule findings automatically**: checking off a task because a thread with the same
  title finished is usually right but not always (the thread may have stopped halfway and been
  closed by hand). The agent reads the thread first.
- **A scheduled job**: the owner asked for a button; a schedule can call the same POST later.

## Consequences

- One tap costs one agent run; a confirmation shows how many mismatches the rules found first.
- A check left waiting on the person blocks a new check of the same scope until it is done.
- The kinds are words the client translates; adding a kind is a rule, a test and two strings.
