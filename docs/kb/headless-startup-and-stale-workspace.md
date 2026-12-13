---
type: kb
title: Scheduled startup and completion follow-up readiness failures
symptom: Scheduled work calls an uninitialized Discord client, or completion cannot gather a Workspace brief
status: solved
date: 2026-12-13
updated: 2026-12-13
component: [scheduler, headless, console, workspace]
tags: [startup, completion-followup]
scope: context
context: Ebi Agent Chat Relay
---

# Scheduled startup and completion follow-up readiness failures

## Symptoms

- With Discord disabled, a due task fails during startup with
  `AttributeError: '_MissingSentinel' object has no attribute 'is_set'` inside
  `discord.http.HTTPClient.request`.
- Completing a conversation reports `completion follow-up ... did not start` and
  `WorkspaceError: Unknown Workspace entry` when its saved Workspace entry no
  longer exists at that path.

## Causes and fixes

`setup_bridge` loads background Cogs before the Console and Teams hosts start.
The headless bot previously returned immediately from `wait_until_ready`, allowing
the scheduler to claim work while its router still pointed at the uninitialized
Discord client. It now waits on a frontend readiness event. The standalone startup
releases that event after host setup and Console conversation adoption, before
restoring pending sessions. Existing Discord deployments still wait for Discord's
own ready event. No new configuration is required.

A saved Workspace binding can outlive its directory after archiving or moving a
project. Gathering an optional brief previously let `WorkspaceError` abort the
completion follow-up. The Console now logs a warning and omits that brief while
retaining goal context. It does not guess a replacement path or weaken Workspace
path validation; new invalid bindings are still rejected.

## Verification

Run from the repository:

```bash
uv run pytest tests/test_headless.py tests/test_completion_followup_console.py \
  tests/test_console_workspace_api.py tests/test_scheduler.py -q
```

The regression tests keep scheduled work unclaimed before frontend readiness and
archive a bound project between its initial turn and completion. The latter must
still start its follow-up and preserve goal context.

## Related

- [Issue #1942](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1942)
- [Earlier wait-delivery race, #1883](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1883)
