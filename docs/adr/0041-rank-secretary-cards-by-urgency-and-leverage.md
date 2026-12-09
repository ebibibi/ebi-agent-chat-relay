---
type: adr
id: ADR-0041
title: Rank the secretary's cards by urgency and leverage, sign-in waits first
decision: A decision request may carry two optional, machine-readable fields — due_at (when the matter is due) and unblocks ({kind auth|other, ai_minutes}) — and the secretary home ranks its cards in four tiers - sign-in waits, then overdue or due within 24 hours, then answers that unblock at least an hour of agent work, then Focus's order as before. Each card carries the reasons for its place, and the morning brief shows them. The home stays a pure function; requests without the fields rank as they did.
status: accepted
date: 2026-12-09
decided_by: human+ai
deciders: [owner, Claude]
scope: repository
extends: ADR-0024
---

# ADR-0041: Rank the secretary's cards by urgency and leverage, sign-in waits first

## Context

The secretary home (ADR-0024) and the morning brief that reuses it ranked decision cards in
Focus's order: the person's own threads before delegated ones, the triage model's focus, the
work item's deadline, the oldest wait. The owner asked for the top of the list to be what is
**urgent** (closest to its deadline) or has **leverage** (once the person acts, agents can work
for a long time afterwards), and above all for sign-in waits — sign-in, MFA, a device code,
OAuth consent, a token renewal — to come first: they take the person seconds, and the agent
that asked resumes at once.

Neither axis was readable. A card's `deadline` is one free-text line for the person ("Friday,
otherwise the release slips"); the work item's `due_at` is rarely set; and nothing said whether
a card was a sign-in or how much work an answer would release. Only the asking agent knows
these, and it already writes the card.

## Options considered

1. **Ask a model to read each card and score it.** Rejected: the home is a pure function so
   every poll costs nothing and gives the same answer twice (ADR-0024); a score that moves
   between polls reorders the list under the person's thumb.
2. **Parse the free-text `deadline` and look for sign-in words in the title.** Rejected:
   deadlines are written in any language and any form ("by the time CI is green"), and a
   keyword list both misses and misfires ("decide whether to drop the sign-in step").
3. **Let the asking agent state both, as optional structured fields.** Chosen. The agent knows
   whether it is blocked on a sign-in and roughly how long it will run afterwards; the relay
   validates the fields like the rest of the request and ranks deterministically.

## Decision

- A request may add `"due_at"` (ISO 8601 with an offset) and `"unblocks"`
  (`{"kind": "auth" | "other", "ai_minutes": 0..10080}`). Both are optional; a malformed value
  is refused with the reason, like any other part of a request. `deadline` stays the line the
  person reads.
- The home sorts standing requests into tiers:
  1. `unblocks.kind == "auth"` — within it, the nearer deadline, then more agent time;
  2. overdue or due within 24 hours (the request's `due_at`, else the work item's) — nearer first;
  3. `ai_minutes` ≥ 60 — more agent time first;
  4. everything else, in Focus's order exactly as before.
  A sign-in wait in a delegated thread still goes first: what it costs the person does not
  depend on where it was asked.
- Each card carries `reasons` (codes: `auth`, `overdue`, `due_soon`, `due`, `leverage`, then the
  status reason Focus gave) and `rank` (`due_at`, `ai_minutes`), which the Console words as
  "🔑 sign-in wait", "due 12/10", "unblocks ~2h of agent work". The morning brief prints the
  same reasons after each decision.
- The agent guide asks agents to mark sign-in waits, add `ai_minutes` when an answer lets them
  work on for long, add `due_at` when there is a real deadline, and leave the fields out rather
  than guess.

## Consequences

- Requests written before this change, and agents that ignore the fields, rank exactly as they
  did, except that a work item's own overdue or near deadline now lifts its card above
  undated ones (it already sorted earlier among equal focus).
- The estimate is the agent's, not a measurement. A thread that marks everything high leverage
  only competes in tier 3 with other such cards; it cannot pass a sign-in wait or a deadline.
- Requests without a request (the "unexplained" list) keep Focus's order: there is nothing to
  rank them by.
