---
type: adr
id: ADR-0059
title: Settle every turn with a next step
decision: At the end of each turn, check that the conversation needs the person, is finished or resumes by itself; otherwise ask the agent once, then send the person a card.
status: accepted
date: 2026-12-30
decided_by: human
scope: repository
extends: [ADR-0002, ADR-0024, ADR-0049]
---

# ADR-0059: Settle every turn with a next step

## Context

A conversation without a marker was shown as *idle*: the agent stopped without saying whose move it
is. Dozens piled up, and a person had to open each one to find out. Several causes led there: agents
that ended without a marker, markers cleared by turns no person started, scheduled tasks and
children the board did not count, and turns whose process went away silently.

## Decision

- **Three states, checked at the end of the turn.** The person's move (card or error), finished
  (done or proposed), or resuming by itself (wait, enabled task, reserved restart, reporting child).
- **Mechanical first.** The follow-up costs a model turn, so it runs only when no marker, wait,
  schedule, child or queued message decides.
- **Ask once, then a card.** The agent knows best whether it is finished. A second silence goes to
  the person. The relay never completes on its own judgment (ADR-0002).
- **One follow-up in total.** The older question follow-up offers the same choices, so a turn is
  never followed up twice.
- **Only a person's reply answers a marker.** Automatic turns keep it, except an error they retry.
- **No sweep.** Nothing looks for old conversations. Upgrading must not send a wave of turns or
  cards about work that stopped long ago.

## Alternatives

- *A periodic job that reviews idle conversations.* It finds them late, needs a scheduler and acts
  on conversations a person left alone on purpose.
- *Always a card, no follow-up.* Cheaper, but it hands the person questions the agent can answer.
- *Guess the state from the last message.* A wrong guess of "finished" hides open work.

## Consequences

Some turns cost one more. In one busy deployment about 9% of turns would have been followed up.
Stopping a turn now leaves a card. Conversations that never have a turn, such as one opened only to
hold a notice, are not covered.
