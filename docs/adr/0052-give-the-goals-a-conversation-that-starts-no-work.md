---
type: adr
id: ADR-0052
title: Give the goals a conversation of their own that starts no other work
decision: One button on Goals opens or resumes a goal session. The screen shows only that conversation, and the agent may change nothing but the goals note.
status: accepted
date: 2026-12-26
decided_by: human
scope: repository
extends: [ADR-0029, ADR-0049, ADR-0051]
---

# ADR-0052: Give the goals a conversation that starts no work

## Context

Goals shows where things stand and offers a next step for each goal. Everything on it leads to
work. A person who wants to ask whether a goal is still right has only ordinary conversations,
and those drift: the agent finds a stale note or an open task and acts on it, because its
instructions, parent mode and the decision-card guide all tell it to get work moving. The review
of the goals ends as a list of chores, and the goals stay as they were.

## Decision

**A goal session is a marked conversation.** The Goals button creates one item with the tag
`goal-session`, resumes it while it is open, and can start afresh. It belongs to no goal and no
project, and counts neither for nor against the share of work that serves a goal.

**The rule "start nothing else" is held in three places.** A fixed system prompt section takes
the place of parent mode and of the decision-card guide, and comes last. A short reminder travels
with every message instead of the Workspace and goal briefs. The automatic request to
turn a question into a decision card is off, since questions are the conversation here. `/api/spawn` refuses a child thread
whose parent is a goal session. The mark behind the first and the last is a settings row that
the tag editor in the Console does not reach.

**What comes up is set aside, not lost.** The agent keeps a list and shows it when it grows. At
the end it may write the list down as open tasks if the person says so. It starts none of them.

**Only agreed wording is written.** The agent shows a goal before and after, and edits the goals
note once the person agrees. Ending a session starts no note follow-up (ADR-0044): nothing may
change because the conversation ended. The AI check of stopped threads skips goal sessions: a
pause is not an end.

**The quiet screen follows from the tag.** It extends the existing focus mode (`zen.js`): no menu,
list, usage strip or thread controls, and other threads ring no chime in that window. A reload or
another device shows the same. The person can always go back to the full console.

## Alternatives considered

- **Extend “Review goals with AI”.** That is a report: the agent reads everything and proposes.
  Here the person thinks and the agent asks. Both stay.
- **Run the agent read-only.** It could not write the agreed wording, and backends differ in what
  they can restrict. A shell would get around a per-file rule anyway.
- **A separate page with its own chat.** It would repeat the composer, history, attachments and
  live output of the thread view.

## Consequences

- The rule on edits outside the goals note is an instruction, not a sandbox. Only child threads
  that name their parent are refused by the relay.
- Goals kept by the Console alone have no note. The agent gives the wording, and the person enters
  it with **Edit**.
- Without a settings store there is no mark. The reminder on every message still applies.
- Push notifications to other devices follow their own settings and are not silenced.
