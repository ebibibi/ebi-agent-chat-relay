# ADR-0060: Record who controls each conversation title

- Status: proposed
- Date: 2026-12-31

## Context

A Console capture uses the opening line as a provisional label. A title entered in the
detail view has an entirely different lifetime. Previously both occupied the same field,
so a pinned label could hide a new conversation name. Discord thread ownership only
identifies the creator. A person can edit a bot-created thread later.

## Decision

The conversation owns the generated name. On creation, a client that derives a title
from the message sets `auto_title: true`. An explicit API title stays fixed by default.
Attaching a provisional capture moves its original label to `conversation_titles` and
leaves the board overlay empty. A title edit pins the overlay and revokes automation
in the same transaction, even if the person typed the same string.

Discord records permission only when the relay creates a thread from a human message.
A gateway update with a different name revokes it. Where audit events are available,
another author's rename revokes it independently. A fresh Discord read checks for
changes missed while offline. Discord has no conditional name update. A human edit
between that read and the HTTP write remains a race. Without audit events, an edit
and reversal while offline cannot be detected.

`THREAD_AUTO_RENAME` defaults to off. When enabled, the existing anonymized Claude
helper may propose a first title and reconsider it after three replies and 15 minutes
from the first reply or previous check. SQLite keeps up to five 400-character excerpts
on the relay until the next claim, pin or reset. They have the same sensitivity as
the local transcript. A failed proposal consumes its window. No alternative model
receives the prompt. Teams continues to use its session card.

The relay serializes Discord title and marker edits. Two reservations per thread
in a rolling ten minutes survive restarts in `discord_name_edits`. A full window
skips a generated suggestion. A marker waits and recomputes from the live name.

## Upgrade and rollback

Restart the relay to create both tables. No historical names change. Missing provenance
keeps a name protected, even when it matches the first message. Comparing labels with
opening messages cannot establish who last edited them. Disable the feature and
restart to stop generation. Older versions ignore the new tables.
