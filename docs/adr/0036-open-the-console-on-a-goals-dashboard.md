---
type: adr
id: ADR-0036
title: Open the Console on a goals dashboard, and drop the display-mode switch
decision: The Console's first screen is a dashboard of the goals note — each goal in its own words, how much work it got lately and how that reads, the dashboards it embeds, and the share of recent work that serves a goal. The menu leads with Goals, Focus and the secretary; the classic / secretary display-mode switch is removed. External dashboards are framed only from https origins the operator lists.
status: accepted
date: 2026-12-04
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0029
---

# ADR-0036: Open the Console on a goals dashboard, and drop the display-mode switch

## Context

The Goals view (ADR-0029, ADR-0033) showed goals as a tree of threads. The owner wanted
something else first: open the Console and see "this is what I am aiming at, and this is how it
stands" — per goal how many threads ran and finished, whether the goal is being worked on or not
at all, and overall what share of the work serves a goal. Next to each goal they want the
dashboards they already have elsewhere (a channel's subscriber curve, for example), without the
Console having to host those pages.

The intended day is: see the goals → answer what the secretary puts in front of you → work through
Focus. Two display modes (classic / secretary, ADR-0024) no longer fit that: the secretary is one
step of the day, not another way of looking at everything.

## Decision

- **The first screen is the goals dashboard.** Without a view in the address the Console opens on
  🧭 Goals, which draws the dashboard across the list and detail columns. A link to a view still
  opens that view. The thread tree of ADR-0033 is one tap below each goal.
- **What a card says.** Title, done-when, why, due; threads started (7 / 30 days), finished (30),
  running, waiting on the person, active (7 / 30). A goal reads **worked on** with 3 or more
  threads active in the last 7 days, **little** with any in the last 30, else **not worked on at
  all**. Counted over every non-archived thread, not only those the tree lists.
- **The share of work serving a goal** is, per window (7 / 30 days), the threads active in it
  that are placed under a goal, over all active threads. A project that no goal links does not
  count as a goal here: the owner's note says every piece of work belongs under one of the goals.
- **Embedded dashboards come from the note, the permission from the operator.** A goal's
  `ダッシュボード` / `Dashboard` lines carry https URLs (no credentials). The Console frames one
  only if its origin is listed by the operator (`frame:` lines in the goals config file,
  `CCDB_CONSOLE_FRAME_ORIGINS`), which also adds it to the CSP `frame-src`; any other URL is shown
  as a link with the line to add. Frames run with `sandbox="allow-scripts allow-popups
  allow-popups-to-escape-sandbox"`, plus `allow-same-origin` only for an origin other than the
  Console's, `referrerpolicy="no-referrer"`, lazily loaded, and are never rebuilt or moved by a
  board refresh (that would reload them every few seconds).
- **One display mode.** The switch is removed and a saved mode is forgotten. The menu leads with
  Goals, Focus and 🗂 Secretary; the language picker moves to the bottom of the menu.

## Considered and rejected

- **Hosting dashboards as Console pages.** More work than asked; the pages already exist elsewhere.
- **Allowing any https frame.** The goals note is edited from many places, including agents; the
  CSP allow list is the operator's decision, kept outside the note.
- **Keeping the mode switch with a third "goals" mode.** The day has one order; a mode would hide
  the steps instead of lining them up.
- **Thresholds relative to each goal's history.** Simple fixed counts read the same every week;
  revisit when a goal that is rightly quiet (health, family) reads as "not at all" for too long.

## Consequences

- Someone used to opening on Focus or the secretary lands on the goals first; bookmarks with a
  view keep working.
- Goals whose work rarely becomes a thread read "not worked on at all" — which is the point, but
  may need a different measure later.
- A dashboard page that forbids framing (`X-Frame-Options`, `frame-ancestors`) shows blank; the
  card says to open it in a new tab.
