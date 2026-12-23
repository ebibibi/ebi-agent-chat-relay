---
type: adr
id: ADR-0042
title: Build the goal tree from the Workspace folder tree, change a parent with one frontmatter key, and ship it behind a preview switch
decision: The Workspace folder tree (contexts, sub-contexts and projects, any depth) is the goal tree by default. Every node has exactly one parent; without anything written it is the folder parent. One frontmatter key on the folder's own file (AGENTS.md for a context, status.md for a project) changes it - goal top, goal <pillar id>, goal none (with everything that follows it). Pillars are the headings of the goals note, nested by heading depth, and carry an explicit "ID" line. The notes' projects lines are still read; frontmatter wins. The Console writes only that one line, revision-checked, with undo. The whole view sits behind CCDB_CONSOLE_GOAL_TREE or a person's choice in the Console's development preview panel, off by default; with it off nothing changes.
status: accepted
date: 2026-12-10
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0029
---

# ADR-0042: Build the goal tree from the Workspace folder tree, change a parent with one frontmatter key, and ship it behind a preview switch

## Context

Goals started as `###` headings of one note (ADR-0029). Projects became goals of their own
(ADR-0033), a goal could hold a context (ADR-0034) and the projects inside it (ADR-0035). In every
step the note pointed *into* the Workspace: its projects line named folders by path. Measured on
the owner's data (2026-12-10, 67 projects, 93 contexts, 1,653 threads in 30 days):

- a folder that moved left its link behind: 73 threads pointed at paths that no longer exist;
- linking a whole context pulled in everything under it, including tools that serve no goal;
- which goal a thread landed under was decided by five ordered rules (choice, project link,
  parent, deepest context, context project) that nobody could predict from the screen;
- only one level was visible; what a pillar held showed up only after a tap.

The Ebi Workspace itself has no level above projects. A context says *as whom* you work
(tenants, confidentiality), a project says *what* is done when. The folder tree is therefore
already a goal tree; it only needs a way to say "this folder serves that pillar" where the
two disagree.

## Decision

- **The folder tree is the goal tree.** Every Workspace entry (a folder with `AGENTS.md` or
  `status.md`, any depth, `_` and `.` folders excluded as the Workspace does) is a node. A
  project's node carries its done-when (`overview.md`, the ADR-0033 aliases), its milestones and
  its first open next action.
- **Pillars are optional nodes on top.** The headings in the goals note's goals section are
  pillars; `###` is the first level and every deeper heading (`####` …) sits under the heading
  above it. A pillar's id is its `- **ID**: <letters, digits, - or _>` line; without one it
  keeps the title hash of ADR-0029, so existing `goal:` tags on threads keep working. A
  thread tag naming the hash of a pillar that now has an ID still finds it.
- **One rule: every node has one parent.** Without anything written, the parent is the folder
  parent. One frontmatter key on the folder's own file changes it:

  | written | parent |
  |---|---|
  | nothing | the folder parent |
  | `goal: top` | the top of the tree |
  | `goal: <pillar id>` | that pillar |
  | `goal: none` | none: the node leaves the tree with every folder that follows it |

  Contexts write it in `AGENTS.md`, projects in `status.md` — the file that makes the folder an
  entry. An unknown id is shown as such and the node waits in "not placed".
- **The old projects line is still read.** A folder a pillar links on its projects line (ADR-0034
  wikilinks and paths) has that pillar as parent unless its own frontmatter says otherwise. A
  link that agrees with the folders is ignored: when the nearest ancestor that has a place of
  its own (a key or a link) is already under the same pillar, the folder stays under its folder
  parent, so a note listing both a context and a project inside it still draws them nested.
  Nothing is migrated automatically; a person may write the keys (the owner's data was
  migrated by hand, with the note's lines kept for the old view).
- **What is at the top.** Pillars without a parent heading, and folders with `goal: top`. A
  top-level folder without a setting has no folder parent: while nothing at all is at the top
  (no pillar, no `goal: top`) such folders are the top, so a Workspace with no goals note shows
  its folder tree as is; once something is at the top, they are listed under **not placed**,
  one tap from a parent.
- **Threads hang where they are bound.** A thread's place is its Workspace binding (the
  nearest entry at or above the bound path); a person's `goal:<id>` tag on the thread still
  puts it under that pillar, `goal:none` keeps it out, a thread with neither follows its parent
  thread. Every node reports running and waiting-on-you counts for its whole subtree. A thread
  bound to a path that no longer exists is counted as such (the rebinding tool is separate).
- **Two levels are always visible.** The screen draws every top node and the level right under
  it, whatever that level is (a sub-pillar, a context or a project); deeper levels open on tap.
- **The GUI writes the same key.** Place under a parent (the top, a pillar, or back to the
  folder parent), move, remove (showing how many folders go with it) and sort the not-placed
  list are one request each: the file's revision and the wanted value. Only the `goal:` line is
  added, changed or removed (a frontmatter block is created when the file has none, and an
  empty block the Console created is removed again); every other property and the body are
  untouched. The write goes through the vault's revision-checked atomic save, so a file edited
  in Obsidian meanwhile answers 409. Every change answers with the previous value, which the
  screen offers as "undo".
- **Released in 6.0 ([ADR-0049](0049-goals-and-scheduled-work-in-console-6.md)).** The tree is the
  default layout and is no longer listed in the development preview panel. The two points below
  record how it was offered before that.
- **Preview first.** `CCDB_CONSOLE_GOAL_TREE=1` turns the new view and its endpoints on for one
  deployment. Off (the default) the Goals view, its API and its responses are byte-for-byte what
  they were. It is an environment variable and not a Console switch (ADR-0038) because it
  selects code paths of the relay itself, not a choice a script owns, and because a Console
  switch would show a half-built feature in every deployment's switch panel. The README and the
  release notes describe it when it is released.
- **A person may opt in (added with #1895).** The Console's "🧪 Development preview" panel turns
  the preview on or off for the deployment, at once and without a restart. The choice is one key
  in the settings table (`console.preview.goal_tree`); missing, unreadable or anything but `on`
  reads as off, and `CCDB_CONSOLE_GOAL_TREE=1` still forces it on (the panel then says so and
  cannot turn it off). It is a Console setting of its own, like the decision defaults of #1759,
  and not an ADR-0038 switch, for three reasons: an ADR-0038 group is data a script owns and the
  relay must not know what it means, while this switch selects the relay's own code paths; an
  ADR-0038 switch can be flipped by anything that reaches the REST API, while this one changes
  what the signed-in Console may write; and the panel has to mark the feature as unfinished (a
  badge, a coloured frame, "meant for people interested in development"), which the plain-text
  switch list deliberately cannot. The panel also says that the tree's actions write a `goal:`
  line into the folder's note, and that turning the preview off leaves those lines in place
  (nothing else reads them).

## Relation to earlier ADRs

With the switch on, this ADR replaces for the Goals view:

- ADR-0029's "goal → Workspace project → thread" hierarchy and its title-hash-only ids (the
  note's role as the home of pillars, the revision-checked line edits and pins stay);
- ADR-0033's split into upper goals and project goals and its "projects outside your focus"
  list (a project is a node like any folder; its done-when stays);
- ADR-0034's context links and ADR-0035's "projects follow the deepest linked context" — a
  folder's children follow it because they are its children, not because of a rule;
- ADR-0039 is not replaced: the dashboard keeps its metrics and person-time counts until the
  tree view takes them over at release.

ADR-0034's background placement pass (which Workspace entry a thread belongs to) is unchanged.

## Considered and rejected

- **Two ways to make a goal (v2: `goal: true` on a folder, or a pillar in the note).** Two
  mechanisms for one idea; the owner asked for one rule.
- **A fixed number of levels (pillar → content → project).** Contexts nest to any depth; a fixed
  level count forces people to rebuild folders to fit the screen.
- **Keep the links in the goals note and only check them.** Moving a folder would still break
  them; the folder carrying its own key moves with it.
- **A Console switch for the preview.** See above: a deployment's code path, not a script's
  choice.

## Consequences

- Moving or renaming a folder in Obsidian keeps its place in the tree; a pillar renamed keeps its
  id only once it has an `ID` line.
- A folder linked from the note and also carrying a key follows the key; removing the key falls
  back to the link, not to the folder parent, until the link is removed from the note.
- Workspace-side help (asking for a parent when a project is created, repairing, weekly review,
  suggestions) belongs to the Ebi Workspace plugin and is not part of the relay.

## Addendum (2026-12-14): project states

Not every project is worked on alike: some move now, some wait on someone else, some are
finished and only answer requests. A project says which in one frontmatter key of its
status.md, `status:`, with one of six values (`console/project_status.py`, the Workspace's
vocabulary): `planning` 📝, `active` 🔥, `waiting` ⏳, `maintenance` 🛠️, `paused` ⏸️,
`completed` ✅. `someday` reads as `paused`, done / archived / closed … as `completed`; no value
or an unknown one reads as `active` and the check reports it (`status_unknown`, ADR-0043).
Contexts have no state.

Each project node carries `status` (plus `status_raw` and `status_note`); every node carries
`statuses`, the projects below it by state. The screen shows a badge per project, the tally per
goal, and a filter on top: by default the moving states (planning, active, waiting) are shown;
the others fold into one "+ show" line per level and, once opened, read like any other project.
Under the filter a line names the states it hides, with a button that shows all of them (#1977:
opened projects used to be dimmed, which read as a status of its own). A project with a running
thread or one waiting on the person stays in sight whatever its state. The filter is remembered
per browser (`localStorage`).
