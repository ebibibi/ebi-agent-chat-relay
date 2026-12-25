---
type: adr
id: ADR-0051
title: Let Goals say by itself which goals need the person and what moves them on
decision: Lead Goals and the Secretary home with a few goals found by rules alone, each with its reason and one existing action. Keep AI behind a tap.
status: accepted
date: 2026-12-25
decided_by: ai
scope: repository
extends: [ADR-0039, ADR-0043, ADR-0044, ADR-0047, ADR-0049]
---

# ADR-0051: Let Goals say what needs the person

## Context

The Console should carry a loop: a goal, its projects, the next step, the conversation that did
it, the note, and back to where the goal stands. The parts existed, but the loop broke in places
nobody looked at:

- The rules that find finished work missing from the notes (ADR-0043) ran only when asked.
  Updating the note after a conversation (ADR-0044) is optional.
- A goal nobody worked on, a passed date, a metric without a value and a goal without a date
  stayed quiet. They surfaced in a large review that ended in one long list of questions.
- A goal kept by the Console alone listed its conversations, but finishing them changed nothing
  on the goal and offered no next step.

## Decision

**Rules decide what to show, always and without AI.** `goal_attention.py` reads what is already
on the board and in the notes, and gives each active goal its signals, most pressing first:
past a date (goal, milestone, task), finished work that is not recorded, a goal that stopped, a
goal without a next step, an outdated record, then what is missing from the goal itself.

**One goal, one reason, one action.** The action is always one the Goals board already has:
edit the goal, check a task off, open a conversation, or start one after a confirmation. The
Secretary home draws the same section and posts to the same action route.

**A few at a time.** Three goals are shown, the rest are folded. **Later** puts one off for
7 days (30 for what is only missing), stored with the facts it was said about, so a changed
date, task or conversation brings the goal back at once. Starting an action gives the goal
three days to move. This spreads questions over days instead of collecting them for a review.

**The same loop without notes.** A Console goal gets an optional due date and follows the
conversations started from it: nothing started, all finished, quiet for 14 days. The next
conversation receives the titles of the finished ones.

**The person decides.** Nothing here starts an agent, marks a goal achieved or changes its
criteria or date. Conversation counts are labelled as conversations, never as progress. A goal
counts as stopped only when neither the person nor a linked conversation moved it.

## Alternatives considered

- **Run the consistency check or refresh on a schedule with AI by default.** It would cost quota
  nobody agreed to, and most of what it finds first needs no model. It stays opt-in (ADR-0047).
- **Turn on note updates after completion for everyone.** Same reason. The signals now show what
  such an update would have caught, with one tap to fix it.
- **A separate review page.** Another place to remember to open. The person already reads Goals
  and Secretary every day.
- **A decision card per finding.** Decision cards are requests from an agent that waits. A rule
  waits for nothing, and dozens of cards would bury the ones that do.
- **Notify about stopped goals.** A goal that waited for weeks can wait until the next look.

## Consequences

- The board reads the mismatch rules on every load; the answer is kept for a minute and dropped
  when something is changed from the board.
- With the flat layout the rules that compare notes with conversations stay off, as ADR-0043
  needs the tree. The other signals work.
- A task finished outside the relay still has to be checked off by someone.
