---
type: adr
id: ADR-0038
title: Let scripts register on/off switches that a person flips in the Console
decision: A switch group is data a script registers over PUT /api/switches/{slug}. The Console lists every group under one "⚙️ Switches" menu entry, draws labels and descriptions as text, and lets a person flip each boolean with one tap. The script reads the effective value (the person's choice, else the default) when it runs. Re-registering keeps every value a person set; a switch removed from the definition is dropped with its value.
status: accepted
date: 2026-12-05
decided_by: ai
deciders: [Claude]
scope: repository
extends: ADR-0018
---

# ADR-0038: Let scripts register on/off switches that a person flips in the Console

## Context

Automation regularly reaches a fork only a person should choose: deliver through the usual route or
through another one, run a step or skip it for now. Each such choice ended up in a config file, an
environment variable or a constant in the script. Changing it meant opening a terminal, and the
person could not see at a glance what was on.

The choice differs per deployment and per script, so a built-in settings screen for any one of them
would not do. ADR-0018 already answered the same question for lists of manual steps: the Console
draws data that automation registers, and loads no code.

## Decision

A switch group is data, by the same reasoning as ADR-0018.

- **Registered data, not loaded code.** `PUT /api/switches/{slug}` defines a group: a title, an
  optional description, and up to 50 switches, each with an id, a label, an optional description and
  a boolean default. The Console renders every field through `textContent`.
- **Owners re-register; people are not undone.** A script registers its group on every run, so
  re-registering keeps each value a person set. A switch the new definition leaves out is dropped
  together with its value: it no longer means anything, and an id reused later must not inherit an
  old choice.
- **The value an owner reads is always defined.** `value` is the person's choice, else the default,
  so the owner never branches on "unset". `set` says whether anyone has chosen.
- **Who changed it is recorded.** A Console change records the sign-in, never a name the browser
  sends. Automation may change a value too (`PATCH`), naming itself in `changed_by`.
- **The relay knows nothing about what a switch means.** There are no switch types beyond boolean
  and no names of services or routes in the relay; the owner decides what `true` does.

## Consequences

- Booleans only. A choice between more than two routes is several switches, or a future `kind` on
  the switch; that is deliberately not built before a real case exists.
- Groups are defined with the same trust as the rest of `/api/*`: whoever can reach the REST API can
  add one or flip a value. A switch must therefore never gate something that needs stronger
  authorisation than that API (it is a preference, not an access control).
- The groups are not sent with every board. The Console fetches them at most once a minute and when
  the panel opens, so a new group appears in the menu within a minute.
