---
type: adr
id: ADR-0050
title: Offer Kanban as a layout of the current work list
decision: Group the same items the status chips count, behind an opt-in preview.
status: proposed
date: 2026-12-23
scope: repository
extends: ADR-0048
---

# ADR-0050: Offer Kanban as a layout of the current work list

## Context

A person looking at a tag or saved view wants to compare what needs a reply
with what is running. A separate page would have to reproduce the view's query,
workspace scope and handling of pins.

## Decision

Use the existing development preview settings store, off by default. Keep the
layout choice in the browser. Secretary, Goals and provider boards retain their
own layouts. No new route for navigation or server-side view is needed.

Use each item ID once, before family folding and mobile pagination. Apply the
status chips before grouping. Status is the default and follows chip order. Render ordinary rows in column order so
keyboard navigation, range selection and conversation details share one order.
Keep global pin reordering in List, where adjacent pins are visible together.

Standing conversations (the AI Lounge, Notifications) are feeds, not work. They
stay in their strip above the columns, as in List, and no column counts them.

### Group by project or goal

Remember the grouping in the browser. Sort project and goal columns by name
so changing a status filter cannot reorder the remaining columns by count.
Keep work without a project or goal in a final column. Use the project field,
then the Workspace binding. Use explicit `goal:<id>` tags, then the goal the
Goals page places the card under; `goal:none` keeps it out of every goal.
Resolve titles and placement through the existing Goals API when grouping by
goal. Cache both in memory for one minute.
If a name is unavailable, label the column “Unknown goal” and keep its cards.

Count a card once per distinct goal. Column totals can therefore exceed the
number of distinct items the chips count. Keyboard navigation visits a shared
item at its first occurrence and bulk selection stays keyed by ID. Grouping
never changes assignments.

### Sections and actions on a card

Section columns follow the sidebar's work lists. Opening any one of those lists
shows them all, because comparing them is the point; every other view keeps its
own cards. A card offers Done and Snooze through the same code as the detail
header and the `s` key, so the handoff review and Undo stay the same. Done names
the number of threads it finishes. It is not offered while the thread or a child
is running, and standing conversations offer neither.

## Consequences

A long Recent view renders every matching card on a phone. Fixed-width columns
scroll horizontally and snap on small screens. Switching the preview off restores
the list without changing any work item.

The relay derives status. A future drag operation would need an explicit action
and confirmation for transitions such as starting a paid agent turn. This
preview has no drop targets, and dragging writes no status.
