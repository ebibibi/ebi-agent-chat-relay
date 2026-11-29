---
type: adr
id: ADR-0030
title: Add review decks beside decision requests, not as a kind of them
decision: Visual checks are a separate store of decks the person swipes through; the answer returns through the Console reply path. Decision requests and pages are unchanged.
status: accepted
date: 2026-11-30
decided_by: ai
deciders: [Claude]
scope: repository
---

# ADR-0030: Add review decks beside decision requests, not as a kind of them

## Context

Agents finish implementation on their own, but a person still has to look at the result:
structure, wording, whether a screen looks right. Doing that at a desk is tiring; the requested
experiment is to cut the checks into small cards and answer them on a phone with a swipe, then
hand all answers back to the agent at once.

Three existing mechanisms are close:

- **Decision requests** (ADR-0024): one question per card, written for someone who has forgotten
  the matter, at most three options, answered by one tap that becomes a reply in the thread.
- **Console pages** (ADR-0018/0028): registered lists of things only a person can finish, resolved
  item by item, with no thread to resume.
- **Console replies**: the path that hands a person's words to a thread, into a running turn or
  queued behind it.

## Options considered

- **A new decision request kind.** Rejected: a card's validation (six lines, two or three options,
  exactly one recommended, seven detail parts) is the opposite of a deck's (many cards, a fixed
  approve/send back choice, content to look at). Bending it would weaken the bar ADR-0024 exists to
  hold, and every surface that shows cards (secretary home, family panel, cleanup, defaults) would
  have to learn to skip decks.
- **A page `kind`.** ADR-0018 named it as the place for a screen that does not fit. Rejected for
  now: page items resolve one by one and belong to no thread, while a deck is answered as a whole
  and must resume the thread that asked.
- **A separate deck store, answered through the reply path.** Selected.

## Decision

- A deck is registered over the control plane (`POST /api/threads/{id}/reviews`), validated
  deterministically like a decision request (every problem listed in one `400`), and kept in its
  own `review_decks` table, closed and never deleted.
- The Console reads open decks with every board and draws a full-screen swipe view at
  `#review/<id>`. Agent text is drawn as text; Markdown goes through the vendored parser and
  sanitizer, HTML into an iframe with an empty sandbox (ADR-0021). Images are https or byte-checked
  uploads served inert to a signed-in person, reusing the page file store.
- The answer is checked against the deck, claimed atomically (sent once), and delivered with
  `ConsoleServer._deliver`, the same path as a typed Console reply. No new way of resuming a
  thread exists; if delivery fails the deck is released and stays answerable.
- The agent guide gains one short section next to the decision request guide.

These implementation choices are AI decisions taken for an experiment; they may be revised while
keeping the requested behaviour.

## Consequences

- Decision requests, the secretary home and pages behave exactly as before.
- A deck's answer is an ordinary message in the thread, so it shows in the chat history, and a
  busy thread queues it like any reply.
- Only https images and uploaded files are shown; a deck cannot make the Console fetch arbitrary
  same-origin URLs.
- If the experiment is kept, folding decks into a page `kind` remains possible: the store is small
  and the routes are separate.

## Related

- [Review decks](../review-decks.md)
- [Issue #1609](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1609)
