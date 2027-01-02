---
type: adr
id: ADR-0049
title: Make Goals and scheduled work part of the standalone Console
decision: Ship Goals as a supported Console workflow and let operators register local routines that run without an agent. Keep storage providers and external scheduling optional.
status: accepted
date: 2026-12-21
decided_by: human
scope: repository
extends: [ADR-0014, ADR-0027, ADR-0042]
amended_by: [ADR-0061]
---

# ADR-0049: Goals and scheduled work in Console 6

## Context

A person can finish ten threads and still have no evidence that a goal is any
closer. The Console needs to connect an outcome to its work, decisions and results.
A new user should be able to try that loop without buying a plugin, installing
another service or copying an operator's configuration.

The distinction matters for recurring work too. A queued delivery request says
where a record should go. It tells us nothing about whether a worker is running,
whether an editor has unsaved changes, or whether the record arrived.

## Decision

- Graduate the goal tree from the development preview in ADR-0042. Preserve
  existing links and notes. Give new users an explicit way to start. Showing
  Goals does not grant permission to start autonomous AI work.
- Keep scheduled AI tasks and notifications. Add local scheduled routines for
  work that needs no model. An operator registers trusted handlers. The
  authenticated UI manages those jobs by identifier. It must never accept
  executable code or turn note contents into commands.
- Keep the external scheduler integration in ADR-0027. An external job stays
  under its current scheduler until an operator chooses to move it. Use only
  one writer per queue. Do not infer a migration from the presence of a plugin.
- The open-source Console owns conversation, goals, scheduling, job controls,
  run history, retries, notifications and optional integration points.
  A separately installed provider owns its storage format, validation and
  safe delivery. Deployment-specific jobs, credentials, synchronization and
  rollout policies belong to the operator.

## Consequences

Version 6 marks a change to the workflow people can complete in the product.
Existing integrations should keep working. Test a clean Console, an upgrade
with existing notes and settings, and an installation with an optional
provider. Verify a provider independently of the Console too.

A successful scheduler tick is not evidence that a note arrived. Verify the
destination before reporting delivery. Preserve conflicting edits and keep
deferred work distinct from execution failures. Test restart, duplicate
delivery, missing providers and a stopped consumer with disposable data.
