---
type: adr
id: ADR-0047
title: Bring a goal tree scope up to date from its records - one agent per scope rewrites the notes the tree reads
decision: Every pillar, context and folder row of the goal tree, and its heading (the whole tree), gets a 🔄 button. It starts a normal board thread whose agent reads the notes of that scope (status.md, overview.md, log.md, the goals note), the threads bound to it, the repositories the notes name (read only) and recent daily notes, and rewrites the sources the tree reads - the milestone table, the next actions, the last-update line, the current position - from evidence only, logging what it corrected. Notes only; judgement calls go into one decision request. At most one open refresh per scope, kept in the check's goal_checks table under a refresh: scope; while it runs the button opens it. Behind the goal tree preview switch.
status: accepted
date: 2026-12-13
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0043
---

# ADR-0047: Bring a goal tree scope up to date from its records

## Context

The goal tree (ADR-0042) shows what the Workspace notes say. A pillar's "next milestone" is the
earliest dated row without ✅ in the `## マイルストーン` tables of its projects; a project's next
action is the first open task of its `status.md`. When nobody keeps those notes current, the tree
keeps showing a milestone that was reached months ago, although the project's log, the threads
that did the work and the repository's pull requests already record what happened.

The consistency check (ADR-0043) starts from what a rule can find: a task whose thread is done, a
record older than its threads. A stale milestone row is not such a mismatch - no rule can tell
that "plan drafted (March)" has long been overtaken. Someone has to read the records and rewrite
the note, and the owner asked for that to be one tap at any level: a pillar, a context or one
project, or everything.

## Decision

1. **One button per scope.** 🔄 sits beside 🔍 on every pillar, context and folder row, and
   "🔄 最新にする" in the heading covers the whole tree. A confirm, then
   `POST /console/api/goals/tree/refresh {"node", "title"}` starts a normal board thread:
   pinned to the folder for a folder scope (reason `goal-refresh`), tagged with the pillar for a
   pillar scope, and the thread opens.
2. **The brief names the sources the tree reads** (`console/goal_tree_refresh.py`, pure): the
   milestone table and its ✅ rule, the first open task, `updated:` / `最終更新:`, the goals
   note's pillar section. With it the agent gets the scope as JSON: every folder with its stated
   last update, next milestone, next action and bound threads (thread ids for
   `GET /api/threads/<id>/messages`), oldest record first.
3. **Evidence only, notes only.** The agent reads status.md / overview.md / log.md, the bound
   threads, the repositories the notes name (read-only history, pull request and issue lists)
   and recent daily notes; it marks reached milestones ✅ with date and evidence, sets the next
   one, checks off done tasks and adds the next step, updates `最終更新:` and writes one log.md
   entry per changed folder. No commits, pull requests, issues, posts or messages; other threads
   are not finished. A dropped milestone, a goal or done-when change, an archive: one decision
   request.
4. **One open refresh per scope.** The scope is stored in the check's `goal_checks` table as
   `refresh:<node>` (`refresh:` alone for the whole tree), so a refresh and a check of the same
   branch are independent. `GET /goals/tree` answers `refreshes` beside `checks`; while one is
   open the button opens it. Refresh threads are left out of the check's findings and of each
   other's thread lists.
5. Zero configuration: behind the same preview switch as the tree, nothing else to set.

## Consequences

- One tap fixes the source of a stale "next milestone" instead of a person editing tables by hand.
- A broad scope (a pillar, the whole tree) is one long agent run; the folder list is cut to fit
  the command line (freshest records dropped first) and the agent continues by the same rule.
- The quality depends on the records: a project whose work left no log, thread or repository
  trace is left as is and named in the report.
