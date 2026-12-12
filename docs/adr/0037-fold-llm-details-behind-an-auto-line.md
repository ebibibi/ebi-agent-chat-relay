---
type: adr
id: ADR-0037
title: Fold the LLM details of a thread behind one "Auto" line instead of adding a simple mode
decision: The thread view folds the pickers that exist because of how LLMs work (backend / model / effort for the thread and its children, the model line above the reply box; since #1938 the 🧠 context percentage and the usage strip are never folded) into one "🤖 Auto: <current settings>" line that one tap opens. Nothing is removed. A context window at 90% or more and a backend near its limit stay on screen while folded. The choice is per browser; CCDB_CONSOLE_AI_DETAILS=open makes open the instance default, and with no configuration it is folded.
status: proposed
date: 2026-12-04
decided_by: ai
deciders: [Claude]
scope: repository
extends: ADR-0036
---

# ADR-0037: Fold the LLM details of a thread behind one "Auto" line instead of adding a simple mode

## Context

A consumer agent that hides the model, its settings and its limits (Meta's Muse) is praised for
how light it feels to newcomers, and criticised for how little it shows of what it does. The
Console is the opposite: it shows everything, including controls that only make sense to someone
who knows how LLMs work — backend / model / effort pickers for a thread and for its future
children, the 🧠 context-window percentage, the model line above the reply box and the per-backend
usage strip. For a person handed a Console to get work done, those are six things to ignore before
they can read the conversation.

Two obvious answers were already rejected: ADR-0036 removed the classic / secretary display-mode
switch the same day ("modes hide steps"), and an AI-composed canvas mode was tried and retired.
The owner also asked that no professional control be lost.

## Decision

- One disclosure, not a mode. The LLM details carry the class `ai-detail`; the page hides them
  unless the root has `ai-open`. Opening shows the same controls in the same places.
- The folded line names what is in effect: `🤖 Auto: Claude · opus · high`. "Auto" never means a
  different setting is chosen for you.
- What matters even to someone who does not care about models stays out while folded: a context
  window at 90% or more (`CONTEXT_ALERT_PCT`, the level where the next turns may compact), a
  backend that is nearly used up or at its limit, sign-in chips. Parent mode stays out too: it is
  how the work is split, not an LLM detail.
- Per browser (`localStorage`), because the same person may tune models at their desk and not on
  their phone. A browser that never chose follows the operator: `CCDB_CONSOLE_AI_DETAILS=open`
  restores the old behaviour for an instance whose users all tune models; unset folds
  (Zero-Config). The value reaches the page in `GET /api/me` → `ui.ai_details`.
- Slash commands (`/backend`, `/model`, `/effort`, `/compact`) are unaffected.

## Consequences

- A newcomer sees one line instead of three pickers and a percentage; a professional is one tap
  (and, after that, zero taps) away from every control they had.
- A wide screen's usage strip now folds to the default backend while the details are folded, like
  a phone always did. People who watch every backend's quota open the details once.
- The fold is per browser, not per user: a second device starts from the operator default. Storing
  it server-side was not worth a new table while the Console has one person per instance.
- The navigation's default-backend and child-AI lines are global settings, not part of a thread,
  and stay as they are; folding them would hide the only way to set a default before the first
  thread exists.

## Amendment (2026-12-12, #1938): fold settings, never readings

The owner did not notice that the 🧠 context percentage had gone, and could not find where it
went: the toggle lives inside one thread (on a phone, inside the tools panel), while what it hid
was spread over the list rows, the thread head and the usage strip — which then had a second
fold of its own that followed the first. A disclosure that hides information the person reads
every turn is not "nothing is removed" in practice.

- The Auto line now folds **settings only**: the thread's and its children's backend / model /
  effort pickers and the model line above the reply box. Its own text already names what is in
  effect, so nothing about the model is hidden either.
- The 🧠 context percentage is shown in list rows and in the thread head at every level, folded
  or not, on every width. The 90% "stays out while folded" rule and `ConsoleAiFold.urgent` are
  gone with it.
- The usage strip no longer follows the Auto line: a wide screen shows every backend, as before
  #1760; a phone folds it to the default backend as it always did.
- The Auto line is no longer dimmed, so it reads as a control rather than a caption.
