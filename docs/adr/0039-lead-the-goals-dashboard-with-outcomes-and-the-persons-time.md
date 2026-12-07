---
type: adr
id: ADR-0039
title: Lead the goals dashboard with outcomes and the person's own time, and drop embedded dashboards
decision: Each goal's row leads with the outcome it aims at, read from a "指標" line of the goals note (current / target, the change when a previous value is written). The level, the counts and the share of work serving a goal count only threads a person wrote in, taken from the attention record (human_activity); threads that moved without the person are shown apart as "AI only". A goal's "いまの注力" line stars it, lists it first and is shown with the first open next action of its first linked project. Embedded dashboards (iframes, frame-src origins, the frame: setting) are removed; dashboard and 参考リンク lines are plain links.
status: accepted
date: 2026-12-07
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0036
---

# ADR-0039: Lead the goals dashboard with outcomes and the person's own time, and drop embedded dashboards

## Context

The goals dashboard (ADR-0036) became the Console's first screen. After a few days of use the
owner found four things wrong with it:

1. It said how many threads moved, not whether the goal was getting closer. A goal such as
   "one inquiry a month from what I publish" has a number; the screen never showed it.
2. The level (worked on / little / not at all) and "active" counted every thread — scheduled
   runs and child threads included. A goal looked worked on while the owner spent no time on it.
   What the owner can spend is their own time; AI work is not the scarce resource.
3. Nothing on the row said what to do next.
4. Embedded dashboards were too narrow to read inside a card and added nothing a link did not.

## Decision

- **The outcome leads the row.** A goal may carry `- **指標**: <name> <current> / <target>`
  (also `Metric`, `KPI`; up to three lines). The first is shown first on the row's side, its
  current value large; the others are listed when the goal is opened. `（前回 <value>）` /
  `(prev <value>)` at the end records the value before it, and when both are numbers the row
  shows the change (▲ / ▼ / ±0). The note keeps no history of its own; whoever updates the
  current value writes the previous one. Values are never fetched — no external JSON, no
  network: a metric is what the note says. A goal without a metric line says "指標未設定"
  quietly. A line that does not have `/` is kept as its name alone.
- **Only the person's time is counted.** A thread counts for a goal when a person wrote in it
  within the window. The source is the attention record (`human_activity`, the table behind
  `/attention`): one row per message a person typed on any frontend (Discord, Console, Teams),
  keyed by thread id, written only for genuine human turns — never the relay's own prompts,
  scheduled runs, or the turns of child threads. The dashboard reads the person's last message
  per thread for the last 31 days (cached for 20 seconds, the screen polls) and matches it to a
  board item's `thread_id`.
  - `level`: **worked on** with 3 or more such threads in the last 7 days, **little** with any in
    the last 30, else **not worked on at all**. `touched_7` / `touched_30` count them.
  - `started_*` and `done_30` count only threads the person wrote in during the last 30 days.
  - **The share of work serving a goal** counts only the person's threads in each window.
  - `ai_only_7` / `ai_only_30`: threads that moved in the window (last activity) without a
    message from the person. The row shows the 7-day figure, small ("🤖 AI only n").
  - ⚡ running and 🙋 waiting on you are unchanged: they say what needs attention, not whose
    time was spent.
  - When metering is off (no `attention_recorder`, or it is disabled) or the record cannot be
    read, the dashboard counts every thread as before, `basis` is `"all"`, and the screen says so.
- **The next step is one line.** The goal's `- いまの注力: …` line (also `Focus now`) stars the
  goal and lists it before the others (note order otherwise), and is shown under the title.
  Beside it, the first open next action — in file order — of the first project the goal links
  by name that has one (status.md "次のアクション", the tasks the Workspace already parses).
  Contexts are skipped: a context's single actions are not a project's next action. Nothing
  is shown when neither exists.
- **No embedded pages.** `frame()`, the iframes and their CSS, the CSP `frame-src` additions and
  the `frame:` config lines / `CCDB_CONSOLE_FRAME_ORIGINS` are removed; an old `frame:` line or
  variable is ignored. `ダッシュボード` / `Dashboard` lines and the new `参考リンク` / `Links`
  lines are https links (no credentials) shown in the opened goal, opening in a new tab.

## Considered and rejected

- **Counting the person by thread ownership or the first message.** Child threads and scheduled
  runs start from a person's intent but take none of their time; and a person can join an AI's
  thread later. The time of the last message a person typed in the window is what was spent.
- **Reading `console_messages` and Discord history on every poll.** Two stores, one per
  frontend, and Discord history is an API call per thread. The attention record already joins
  every frontend into one indexed table.
- **Fetching metric values automatically.** Asked for later, not now; a source per metric would
  need its own trust and failure handling. The note is the only copy.
- **Keeping the note's metric history in a sidecar file.** The previous value written on the
  line is enough for one change and keeps the note the only copy.
- **Sorting the goals in the API.** Other views (the tree, the goal picker) keep the note's
  order; only the dashboard puts the focus first.

## Consequences

- A goal worked on only by agents now reads "not worked on at all", with its AI-only count
  beside it — which is the point.
- A thread a person starts from the Console counts as theirs (its title and note are recorded
  as typed, the way the start has always been metered); threads an agent spawns
  (`/api/spawn`), scheduled runs and the relay's automatic prompts (resume, night shift,
  decision defaults) do not.
- Deployments without attention metering see the old numbers, labelled as counting every thread.
- A dashboard page that was framed is now a link; the operator's `frame:` line can be deleted.
