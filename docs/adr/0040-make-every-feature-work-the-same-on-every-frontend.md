---
type: adr
id: ADR-0040
title: Make every feature work the same on every frontend
decision: A feature is written once in the core; a frontend only translates input and output. Parity means the same capabilities and the same results on Discord, the Ebi AI Console and Teams, while the way of operating may follow the frontend. Triggers become core events, commands come from one registry, conversations are reached only through the FrontendRouter, and notifications address a person. A feature × frontend parity matrix kept as data, checked by tests that run one scenario against every frontend, stops new gaps in CI. Work proceeds in stages, starting with the matrix and the tests.
status: accepted
date: 2026-12-09
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0006, ADR-0011, ADR-0020
---

# ADR-0040: Make every feature work the same on every frontend

## Context

The owner wants to run the relay without Discord (Console and Teams only) and expected that to
lose nothing: whichever frontend is chosen, the relay should do the same things. Preparing for
it (#1820, draft PR #1821) showed the opposite. Auto-upgrade, docs-sync, alert investigation,
job-failure triage and thread-deletion records all start from a message arriving in Discord, and
stop silently without it. #1821 added a Discord-free substitute for two of them; the owner
rejected substitutes one by one and asked for the architecture to be reviewed instead, because
every future feature depends on the answer.

Measured on main on 2026-12-09:

- The execution and rendering core is already frontend-neutral. `claude_code_core` (64 files)
  imports nothing from discord. `ConversationSurface` and `SessionFrontend` carry a
  conversation's text, status, prompts, interrupt and files; Discord and Teams implement them as
  siblings and pass the same conformance suites; the Console implements them too (ADR-0011).
  Platform differences are declared in `SurfaceCapabilities`. The scheduler already opens
  conversations through `frontend.create_surface`.
- The coupling is in `claude_discord`, where 44 of 224 files import discord, and has five shapes:
  1. **Host.** The process is a discord.py `Bot` and every feature is a `Cog` (ADR-0020 kept
     this deliberately; no Discord connection is needed).
  2. **Triggers.** Work starts from Discord messages: the post-merge webhook (auto-upgrade,
     docs-sync, docs-translate), channel watchers (alerts, job failures), thread creation and
     deletion.
  3. **Commands.** Each frontend has its own set: about 40 Discord slash commands, 4 Console
     control commands plus CLI passthrough, 4 Teams text commands. New commands tend to appear
     in Discord only.
  4. **Branches.** Feature code says "if this is a Console conversation do A, otherwise treat it
     as Discord" (the chat cog in four places, the wait watcher, the control plane in seven).
     A Teams conversation falls into the Discord branch.
  5. **Destinations.** `/api/notify`, scheduled notifications, the lounge mirror and the default
     channel are Discord channel ids.

The history explains the shape. v4 (ADR-0006) abstracted the output side to add Teams. The
Console was then made independent of Discord one path at a time (ADR-0010, 0011, 0020). Triggers,
commands and notifications were never part of the abstraction.

## Options considered

1. **Add a Discord-free substitute wherever something breaks** (the #1821 approach). Rejected:
   it fixes today's list and nothing else. Every new feature written against Discord reopens
   the gap, and Teams is not covered by substitutes written for the Console.
2. **Rewrite the relay around a new host first** (drop discord.py, then rebuild features).
   Rejected as the first step: the largest change with the least user-visible value, and it
   does not by itself make commands or notifications equal.
3. **Write each feature once in the core, make frontends translators, and enforce parity with
   tests** (chosen). Builds on the output abstraction that already works and can be done in
   stages, each useful on its own.

## Decision

**Definition of parity.** On every frontend a deployment enables, a person can do the same
things and gets the same results: start, reply, stop, switch backend/model/effort, approve,
wait and resume, schedule, be notified, receive upgrades, react to external events, complete
and archive. How it is operated may follow the frontend (a button, a reaction or a typed
`/command`; a pinned list or a board). A frontend may offer extras of its own presentation; it
may not be the only way to reach a capability. Where a frontend physically cannot do something,
`SurfaceCapabilities` says so and the capability is offered another way on that frontend.

**Target architecture.**

1. **Triggers are core events.** Merges, alerts, job failures, scheduled notifications and wait
   completions are received by the core (the control-plane API or the core's own checks) and
   handled there. A Discord webhook becomes one way to raise an event, not the only one.
2. **One command registry.** A command (name, arguments, who may run it, handler) is defined once
   in the core. Discord slash commands, Console `/` completion and Teams text commands are
   generated from the registry.
3. **Conversations are reached through the `FrontendRouter` only.** Feature code resolves a
   surface by thread key and acts on it. Branches on "Console or Discord" are removed; an
   operation the surface lacks (for example, injecting a turn from outside) is added to the
   `SessionFrontend` / `ConversationSurface` contract.
4. **Notifications address a person.** The core asks to notify the owner with a level; each
   enabled frontend delivers its own way (Web Push, a Discord mention, a Teams chat). Channel
   ids stay inside the Discord frontend's configuration.
5. **Parity is enforced.** A feature × frontend matrix is kept as data in the repository. A
   parity harness runs one scenario against each frontend's test double and checks the results
   match. The matrix starts by recording today's gaps; a new feature missing on a frontend, or a
   gap that is not recorded, fails CI. Closing a gap removes its row.

The process host (discord.py `Bot` and `Cog`) may stay. Replacing it is optional and last: once
1–5 hold, it no longer decides what any frontend can do.

**Stages** (tracked in #1838, each with its own issue and PR):

0. This ADR.
1. The parity matrix and the harness, recording current gaps.
2. Triggers as core events (auto-upgrade, docs-sync, alerts, job failures, scheduled
   notifications). Draft PR #1821 is held and its approach is redone in this shape.
3. The command registry, migrating the Discord commands.
4. Removing the branches and addressing notifications to a person.
5. Optional: a host without discord.py.

After stage 2 an operator can turn Discord off without losing automation. After stage 4 the
relay can be offered with any frontend as an equal choice.

## Consequences

- New features are written against the core and the router, never against discord.py types;
  reviews can point at this ADR.
- The parity matrix becomes the place to answer "does X work on Teams?", instead of reading code.
- Existing Discord deployments keep working at every stage: the Discord frontend keeps its
  slash commands and webhooks, generated from or feeding into the core.
- More work is front-loaded (the harness) before gaps close, and the matrix will show many gaps
  at first. That is intended: they exist today, unrecorded.
- ADR-0020's note that discord.py remains the lifecycle host stands until stage 5 is decided.

## Related

- #1838 (stages), #1820 and draft PR #1821 (held)
- [ADR-0006](0006-publish-the-multi-frontend-platform-as-v4.md),
  [ADR-0011](0011-let-the-console-own-its-conversations.md),
  [ADR-0020](0020-select-console-only-operation-explicitly.md)
- [Architecture: frontend contract](../ARCHITECTURE.md#frontend-contract)
