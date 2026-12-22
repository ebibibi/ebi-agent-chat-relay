---
type: kb
title: Decision review reports JSONDecodeError after a backend timeout
symptom: decision review failed follows a triage backend timeout
status: solved
date: 2026-11-19
updated: 2026-12-22
component: [console, decision_cleanup, triage_models]
tags: [timeouts, decision-review]
scope: context
context: ebi-agent-chat-relay
---

# Decision review reports JSONDecodeError after a backend timeout

## Symptom and cause

The Console logs `decision review failed` with `JSONDecodeError: Expecting value`
after the triage backend reports a timeout. `ask_codex()` returns `None` when it
cannot answer, but the reviewer used to parse that as an empty JSON string.
The exception handler kept the decision cards open and scheduled a retry;
the traceback was a secondary error, not evidence that stored JSON was corrupt.

A model can also answer with malformed JSON, text after the JSON object or the wrong
structure. The reviewer used to log these replies as errors with a traceback too.

## Resolution

`DecisionReviewer` now checks for absent or blank replies before JSON parsing.
It keeps every card open, logs a warning without model output, and retries after
the existing 60-second cooldown. Other threads can still be reviewed. A later
valid answer must still contain evidence from a later human message to close a card.

Nonempty replies that are not exactly one JSON object with a `resolved` list are handled
the same way, with a separate warning: `decision review returned an invalid answer`.
The reviewer never uses a valid-looking prefix of such a reply, because an ambiguous
answer must not close a card. Unexpected failures, such as an exception from the backend,
are still logged as `decision review failed` with a traceback.

Run the regression tests with:

```bash
uv run pytest tests/test_decision_cleanup.py tests/test_console_triage_models.py -q
```

This handling covers missing and malformed answers; it does not fix or extend backend timeouts.
Treat the backend's optional return value explicitly at its consumer rather than
turning a transport failure into a parsing failure.

Related: [Issue #1459](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1459).
