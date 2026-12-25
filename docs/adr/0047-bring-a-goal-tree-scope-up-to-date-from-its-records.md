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

## Amendment (2026-12-13): one project at a time, then a review against the goal

### Context

Used on a pillar with seventeen projects, the single agent read every folder at once and so read
each of them shallowly; run again shortly after, it ended with "checked, no change" because the
update lines were already today's. The owner expected something else: go to each project one by
one, read its notes, actually look at the repositories it is linked to (GitHub, Azure DevOps,
Forgejo) and bring it to the present; then judge whether each project's next action serves the
goal and whether the projects under a pillar are enough to reach its done-when. Done by hand, that
was one manager thread with a child thread per project.

### Decision

1. **A scope with more than one folder is managed** (`goal_tree_refresh.managed`). Its thread
   is switched to parent mode (#1489) *before its first turn*: the route passes a `prepare`
   callback through `_start_guarded` to `ConsoleSessionHost.start`, which runs it with the new
   thread key after the conversation is opened and before the first turn is submitted, so the
   system prompt already carries the parent-mode section (the prompt must stay byte-identical
   across turns), spawns default to `notify_parent`, and the relay's cap on unfinished children
   applies. A failing `prepare` is logged and the conversation starts anyway; without a settings
   store the brief alone tells the agent to delegate. No new mechanism: the existing per-thread
   parent-mode override.
2. **The managed brief** makes the thread the manager: plan work packages from the goals note
   (one project, or two or three closely related ones; at most `MAX_CHILDREN` = 8 children in
   total), spawn them a few at a time with `parent_thread_id` and `notify_parent`, each with a
   self-contained brief (the pillar's done-when and due date, its folders, the per-project check,
   the write rules, the fit assessment, no decision cards of its own); follow up on each report
   and send back a child that only skimmed; then review each pillar against its done-when
   (missing projects, projects no longer needed, a realistic due date) and put every judgement
   call into one decision card, covering any card a child sent anyway. The relay passes a
   child's report on cut to about 2000 characters, so each child also writes its complete report
   to `~/tmp/goal-refresh-<manager thread id>/report-<child thread id>.md` and the manager
   verifies from that file. When the person answers the card, the manager applies the choices
   (note-only changes itself, larger ones through a child) and reports the outcome once.
3. **The per-project check is the same for a child and for a one-folder refresh**: AGENTS.md,
   status.md, overview.md, log.md; every repository the notes name (commits, pull requests,
   issues or work items, pipeline runs), read only; bound threads and a conversation search; three
   weeks of daily notes. Both briefs say not to stop at the update date: a note updated today,
   even by an earlier refresh, is still compared with the repositories. Both end with a fit
   assessment per project (how it serves the pillar, the missing step, what can stop, archive
   candidates), in the report, not in the notes.

### Consequences

- A pillar refresh costs one session per work package instead of one session in total, and takes
  longer; in exchange each project is actually checked. The total is bounded by eight children
  and the relay's cap on unfinished children.
- The person gets one combined report and one card from the manager, not one per project.
- A review of the whole tree can find dozens of questions, and a card with all of them went
  unanswered. Both briefs and the consistency check now ask at most five in the card and write
  the rest as dated 🧑 tasks into the notes of their projects, at most two per day (#2457). The
  notes stay the only record of them; there is no separate queue of questions.
- A one-folder refresh stays one agent; only its brief became stricter.

## Amendment (2026-12-25): a broad refresh belongs to no folder, and names every folder

- **Binding.** A thread is filed under the project whose records it wrote last (`recorded`). A
  refresh of a pillar or the whole tree writes the records of many projects, so it was filed under
  whichever came last, its next turns were told to work for that project, and its children took the
  same place. Such checks and refreshes now start pinned to no folder. Ones filed wrongly before are
  released when the Console starts, with the children that copied the place. A folder a person chose
  stays. For any other thread, writes spread over five or more entries, none holding half of them,
  bind it to none.
- **Coverage.** The brief listed at most 80 folders. There is no fixed count any more: when the list
  is too long for the command line, thread titles go first, then threads, then everything but the
  path. If the paths do not fit either, the brief says how many are missing and how to find them.
