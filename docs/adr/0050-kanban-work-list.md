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
status chips and follow their order. Render ordinary rows in column order so
keyboard navigation, range selection and conversation details share one order.
Keep global pin reordering in List, where adjacent pins are visible together.

## Consequences

A long Recent view renders every matching card on a phone. Fixed-width columns
scroll horizontally and snap on small screens. Switching the preview off restores
the list without changing any work item.

The relay derives status. A future drag operation would need an explicit action
and confirmation for transitions such as starting a paid agent turn. This
preview has no drop targets or status writes.
