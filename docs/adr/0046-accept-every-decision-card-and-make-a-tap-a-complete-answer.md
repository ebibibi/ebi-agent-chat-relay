---
type: adr
id: ADR-0046
title: Accept every decision card, and make a tap a complete answer
decision: The relay never refuses a decision request for its content. It normalizes, repairs, fills and cuts what it must, builds a free-answer card when nothing is usable, and reports every change in warnings. Cards gain types (choice with value-asking options, multi, input) and a note field. A tap sends what was chosen; the relay writes the answer from the stored card and tells the agent it is the complete instruction. Agents send cards with ccdb-ask instead of hand-written JSON.
status: accepted
date: 2026-12-13
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0024
---

# ADR-0046: Accept every decision card, and make a tap a complete answer

## Context

ADR-0024 made agents write their own decision requests and enforced the format with
deterministic checks that refused a bad request (400) for the agent to rewrite. #1909 added
repairs and cut refusals from 23% to about 7%. Three problems remained (measurements in
[docs/decision-cards.md](../decision-cards.md)):

- A refusal does not make agents rewrite; it makes them stop sending cards and write the
  question in prose, where the person never sees it.
- About 30% of answers were typed rather than tapped: a choice plus a condition, a value, or
  "done differently". The buttons could not carry any of them.
- After about one tap in ten the agent asked again, because the choice needed a value or the
  label ("OK") did not say what to do.

The owner's position: a refusal is the wrong tool, the failure rate can be zero, and a card that
is slower than typing has failed.

## Decision

1. **Accept every request.** A strict check still runs, but its failures are coerced, not
   refused: fill from what is there, cut to the budget, drop invalid optional fields, and as a
   last resort build a free-answer card from the thread. Broken JSON is salvaged; a bare
   question marker on a thread without an open card gets a built card. Every change is returned
   in `warnings` and logged as reason codes. A fuzz test guards "any input becomes a valid card".
2. **Card types.** `choice` (an option may ask for a value), `multi` and `input`, plus a note
   field on every card.
3. **A tap is a complete answer.** The Console sends the choice, not text. The relay composes
   the answer from the stored card (label, the agent's own effect line, value, note) and tells
   the agent to proceed without asking again. Vague labels are completed with their effect when
   the card is stored.
4. **An entry point instead of JSON.** `ccdb-ask` (stdlib Python) builds and sends the card; the
   agent guide describes the CLI and the types instead of the JSON grammar.

## Consequences

- Formatting mistakes no longer cost a card. They cost a warning, which the agent reads; the
  log still counts them by reason code, so the format's weak spots stay visible.
- A coerced card may be worse than a rewritten one would have been (a cut line, a filled title).
  We accept that: a slightly worse card the person sees beats a good one never sent.
- What reaches the agent on a tap is written by the relay, so its wording is consistent and
  testable; a client that does not send `choice` still works (its text is delivered as before).
- The `refusal()` body and `FORMAT` string are no longer returned by the marker endpoints; they
  remain for callers that validate on their own.

## Alternatives considered

- **Keep refusing, improve the messages.** Already tried in #1909; the remaining refusals were
  shapes the agent did not see as wrong (an array for `choices`). Each round trip still loses
  cards.
- **A model rewrites bad requests.** Non-deterministic, slower, and the card's text would no
  longer be the asking agent's own (ADR-0024's core point).
- **Free text only, no buttons.** Taps are 70% of answers and the fastest path; the fix is to let
  buttons carry a value and a note, not to remove them.
