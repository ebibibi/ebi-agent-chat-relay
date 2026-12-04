---
type: adr
id: ADR-0035
title: Let projects inside a goal-linked context follow that goal
decision: A thread bound to a Workspace project that no goal links goes under the goal linking the deepest context the project sits in. A goal that links the project itself still wins, and a person's choice and the parent's goal keep their priority. The goal's tree shows such projects as nodes without the unlink button.
status: accepted
date: 2026-12-04
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0034
---

# ADR-0035: Let projects inside a goal-linked context follow that goal

## Context

ADR-0034 let an upper goal hold a context, but only for threads bound to the context and to none
of its projects; a project inside the context kept its own place, so a project no goal links stayed
under **Projects outside your focus**. The owner then rewrote the focus note so that every thread
and project falls under one of nine goals, linking whole contexts (a company, a client, personal
development, music) on the goals' projects lines. Under ADR-0034 the 37 projects inside those
contexts that no goal links individually were still listed outside the focus — the opposite of
what linking the context said.

## Decision

- **A project follows the context that holds it.** A thread bound to a project no goal links goes
  under the goal linking the deepest context the project sits in, shown as placed "from the
  context". Linking a context means "everything in here serves this goal".
- **Explicit beats implicit.** A goal that links the project always wins over a context link,
  however deep the context. The rest of the order is unchanged: a person's choice, then the
  project's goal, then the parent's goal, then the context.
- **The tree shows the project.** In the goal's tree, a project reached through a context is a node
  like a linked project (done-when, milestones, running and waiting counts, its threads under it),
  listed after the linked ones and marked 🗃️ instead of ✕: it is not on the goal's projects line, so
  there is nothing to unlink; moving it means linking it to another goal or editing the context
  link in the note.

## Considered and rejected

- **Write every project into the note.** It duplicates the context link, and a new project in the
  context would fall outside again until someone remembers to add it.
- **Keep projects outside and only count them as placed.** The owner looks at the goal to see what
  is moving under it; a placed project that does not appear under its goal is invisible work.

## Consequences

- **Projects outside your focus** now lists only projects in no linked context.
- A project linked by one goal and sitting in a context linked by another stays with the first.
