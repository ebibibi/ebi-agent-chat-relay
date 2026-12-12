---
type: adr
id: ADR-0045
title: Act on goal signals and review outcomes in the tree preview
status: proposed
date: 2026-12-12
scope: repository
extends: ADR-0043
---

# ADR-0045 — Act on goal signals and review outcomes

## Problem

A count of waiting conversations costs the owner a search before they can help.
A project can finish every planned milestone while the result is still unknown.
For example, shipping a subscription page completes a milestone. Verifying the
first renewal requires separate evidence. Counting completed tasks as progress
toward a renewal target would be misleading.

## Decision

Keep this work inside the optional Goals tree (ADR-0042). Keep existing Workspace
notes as the source of outcomes and next actions.

1. Open the items behind a count in the same subtree. Show the milestone numerator
   and denominator by project, including projects with no table. Ask for a missing
   criterion through the existing note conversation. Require the person to decide
   it before the agent writes it.
2. Run a read-only review on entry, then at intervals while the screen refreshes.
   The GTD rules look for missing next actions, missing outcomes, long inactivity
   with dated evidence and completed plans awaiting outcome review. Respect
   scheduled starts, waiting, closed projects and external trackers. The list is
   available without a model. A model can assess whether the plan covers the goal.
3. Reuse secretary cards and their ranking (ADR-0041). An answer goes to the
   asking thread. Its agent gets a reminder to record what was decided and resume
   permitted work. Reusing the owner of the work preserves its original context
   and avoids a second writer. Delivery alone cannot prove that a note changed.
4. Let the owner enable recurring work separately for each active pillar with
   a completion criterion. Bind consent to the goal, note and folder membership.
   The Console checks due work on its Workspace pass, even when the browser is
   closed. Use the existing check-thread ledger to avoid a second open review.
   Defer busy branches. Schedule at most one start per pass and one per goal in
   24 hours while enabled. Persist the reservation before launching.
5. Keep the automatic brief narrow. The agent may research, draft locally and
   record progress. It should ask about the highest-impact unresolved decision,
   cite evidence for completion and suggest a successor goal. A human decides
   whether to close the goal. The brief is an instruction to a normal agent,
   not an execution sandbox. Enable it only with trusted inputs and a suitably
   restricted deployment.

## Trade-offs and recovery

A separate planner database would duplicate the Workspace. Using ordinary board
threads instead makes the work visible and keeps answers and evidence together.
This assumes one Console process per work database. An open check, including one
waiting on a card, blocks a second automatic review of overlapping scope.
A failed start or detected scope change suspends the schedule. Inspect the goal,
turn follow-up off and enable it again to renew consent. Turning off stops future
starts. Use the thread controls to stop work already running. Disabling preview
pauses scheduling. The setting survives restarts and consumes model quota only
when the agent runs.

## Verification

Exercise an active goal, a paused branch, a stale scope, a manual check, and a
decision reply against a test host. In the browser, drill down to a waiting child,
answer once, inspect the milestone breakdown, and cancel or enable a cycle on a
phone. Keep the original dashboard available with preview off.
