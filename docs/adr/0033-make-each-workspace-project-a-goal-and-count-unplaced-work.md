---
type: adr
id: ADR-0033
title: Make each Workspace project a goal, show goals as a tree, and count the work no goal holds
decision: A Workspace project is a goal by itself; its definition of done is the "goal / done when" section of its overview.md. The focus note of ADR-0029 stays as the optional upper level that bundles projects. The Goals view draws upper goal → project → thread → child thread, marks projects with no written definition of done, and counts the threads started recently that no goal holds, warning when their share grows.
status: accepted
date: 2026-12-03
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0029
---

# ADR-0033: Make each Workspace project a goal, show goals as a tree, and count the work no goal holds

## Context

ADR-0029 made the goals one Markdown note (a "current focus" note) and placed threads under its
`###` headings. In use, the owner found the view far from what they expected:

- the goal cards sat at the top and the threads below them, so it did not read as "under this goal,
  this is what moves now";
- the goals lived only in the focus note, while the Workspace already says for every project what
  "done" means (`overview.md`, `## ゴール・完了条件` in the project template). The owner's words:
  a project has its own criterion for being finished, so projects and goals should be close to one
  to one, with goals above projects allowed;
- nothing showed how much work runs outside every goal. When that grows, the owner wants to notice.

## Decision

- **A project is a goal.** Every Workspace project (a folder with `status.md`) counts as a goal at
  the project level. Its definition of done is read from its `overview.md`: the first `##` section
  whose heading matches an alias (`ゴール・完了条件`, `完了条件`, `ゴール`, `目的・ゴール`, `達成条件`,
  `Goal`, `Goals`, `Done when`, `Definition of done`), first lines only. Nothing is written to the
  project; the Console keeps no copy.
- **The focus note is the upper level, unchanged.** Its `###` headings (ADR-0029) bundle projects
  ("upper goals"). A project linked from one is drawn under it; a project with recent threads that
  no upper goal links is drawn as a goal of its own at the top level ("project goals outside your
  focus"). No data moves, so there is nothing to migrate.
- **One tree.** upper goal → project → thread → child thread. Threads a person placed directly on an
  upper goal (the `goal:<id>` tag), or whose project the goal does not list, hang directly under the
  upper goal. A thread's place is decided as in ADR-0029; the project level is the thread's
  Workspace binding. What moves now (running, waiting on the person) is said on every goal and
  project line, folded or not; finished threads wait behind a per-branch toggle.
- **A project without a definition of done is visible.** Its line carries "🎯 done-when not written"
  and links to its `overview.md`. That is the prompt to write it, in Obsidian, by the person.
- **Count what no goal holds.** Over the last 7 days (by when a thread started), the view shows
  how many threads were started, how many of them no goal and no project holds, and the same count
  for the 7 days before. The line turns to a warning when the share reaches 30%
  (`CCDB_CONSOLE_GOALS_UNPLACED_WARN`, percent) or the count grew to 3 or more against the week
  before. Threads
  bound only to a context (no project) count as unplaced: a context has no definition of done.

## Considered and rejected

- **Moving goals into the project files and dropping the focus note.** The focus note carries the
  person's own limit (at most five) and the reasons for each choice; it is read weekly. Keeping it as
  the upper level costs nothing and keeps that.
- **A goals table in the Console.** Still a second copy (ADR-0029).
- **Changing the Workspace's file format** (a fixed field in `status.md`). The project template
  already has the section; aliases cover the variants written so far. A format change belongs to the
  Workspace plugin and is proposed there, not made from here.
- **Counting unplaced work by last activity.** Last activity moves with every message, so the week
  before cannot be compared; the start of a thread does not move.

## Consequences

- An overview whose goal section uses a heading outside the alias list shows "not written" until the
  alias is added or the heading is renamed.
- The view reads one more small file per project on screen (`overview.md`), like `status.md` today.
- Projects with no recent threads do not appear at the top level; the focus note and the Workspace
  sidebar still list them.
