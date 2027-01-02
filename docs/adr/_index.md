# Architecture Decision Records

This directory is the canonical history of repository-specific architectural and
product decisions. ADRs are immutable once accepted: a later decision supersedes an
earlier ADR instead of rewriting its history.

## Records

- [ADR-0001: Adopt Ebi Agent Chat Relay as the product name](0001-adopt-ebi-agent-chat-relay.md)
- [ADR-0002: Gate session completion on owner PR lifecycle](0002-gate-session-completion-on-owner-prs.md)
- [ADR-0003: Anonymize by rule, inspect by model](0003-anonymize-by-rule-inspect-by-model.md)
- [ADR-0004: Add AG-UI as an optional backend transport](0004-add-ag-ui-as-an-optional-backend.md)
- [ADR-0005: Classify new optional backends as minor releases](0005-classify-feature-backends-as-minor-releases.md)
- [ADR-0006: Publish the multi-frontend platform as version 4](0006-publish-the-multi-frontend-platform-as-v4.md)
- [ADR-0007: Require an operator opt-in for the unsandboxed pi backend](0007-require-an-opt-in-for-the-unsandboxed-pi-backend.md)
- [ADR-0008: Let the operator choose the execution environment](0008-let-the-operator-choose-the-execution-environment.md)
- [ADR-0009: Route turns across operator-configured account pools](0009-route-turns-across-account-pools.md)
- [ADR-0010: Add an API-first console on its own listener](0010-add-an-api-first-console-on-its-own-listener.md)
- [ADR-0011: Let the Relay Console own its conversations](0011-let-the-console-own-its-conversations.md)
- [ADR-0012: Sign in to the console with passkeys by default](0012-sign-in-to-the-console-with-passkeys-by-default.md)
- [ADR-0013: Keep the relay an interface layer; leave governance to an external control plane](0013-keep-the-relay-an-interface-layer.md)
- [ADR-0014: Publish the Ebi AI Console as version 5](0014-publish-the-ebi-ai-console-as-v5.md)
- [ADR-0015: Center thread families on the parent conversation](0015-center-thread-families-on-the-parent-conversation.md)
- [ADR-0016: Map ccdb permissions onto agy's own flags instead of gating the Antigravity backend](0016-map-ccdb-permissions-onto-agy-flags.md)
- [ADR-0017: Keep a family's situation beside the conversation, per thread](0017-keep-a-family-situation-beside-the-conversation.md)
- [ADR-0018: Add Console screens as registered data, not loaded code](0018-add-console-screens-as-registered-data.md)
- [ADR-0019: Measure relay duplicates and peer exchanges separately from fan-out](0019-measure-relay-duplicates-and-peer-exchanges.md)

- [ADR-0020: Select Console-only operation explicitly](0020-select-console-only-operation-explicitly.md) — Explicit CLI choice and native control-plane routing (accepted, 2026-11-11).

- [ADR-0021: Render document images with scoped attachment resources](0021-render-document-images-with-scoped-resources.md) — Authenticated native images, safe web images, viewport reading (accepted, 2026-11-11).

- [ADR-0022: Measure context occupancy separately from token usage](0022-measure-context-separately-from-usage.md) — Codex compact input and truthful context measurements (accepted, 2026-11-11).
- [ADR-0023: Persist relative pin moves atomically](0023-persist-relative-pin-moves.md)
- [ADR-0024: Add a secretary mode built around decisions, written by the agent that asks](0024-add-a-secretary-mode-built-around-decisions.md)
- [ADR-0025: Let a resident secretary agent lay out the Console as a canvas of widgets](0025-let-a-resident-secretary-lay-out-the-console.md) — **rejected, retired 2026-11-23**
- [ADR-0026: Restart the bot only when nobody is using it, and only when a change needs it](0026-restart-only-when-nobody-is-using-the-bot.md)
- [ADR-0027: Keep the automation AI policy in the relay; the scheduler's file only seeds it](0027-keep-the-automation-ai-policy-in-the-relay.md)
- [ADR-0028: Make Console pages a posting queue for any network](0028-make-pages-a-posting-queue-for-any-network.md) — Free target labels, byte-checked attachments, named counting rules (accepted, 2026-11-22).
- [ADR-0029: Keep goals in one Markdown note and place threads under them](0029-keep-goals-in-a-markdown-note-and-place-threads-under-them.md) — Goals view: note as the only copy, goal → project → thread, pins stay (accepted, 2026-11-24).
- [ADR-0030: Add review decks beside decision requests, not as a kind of them](0030-add-review-decks-beside-decision-requests.md) — Swipe visual checks, answered through the reply path (accepted, 2026-11-30).
- [ADR-0031: Run agents as a separate OS user to keep the relay's secrets out of reach](0031-run-agents-as-a-separate-os-user-to-isolate-relay-secrets.md) — Opt-in `CCDB_AGENT_USER`: allowlisted environment and a setpriv drop on every launch (accepted, 2026-11-30).
- [ADR-0032: Verify the proxy's assertion at the Console origin, as a gate separate from sign-in](0032-verify-the-proxy-assertion-at-the-console-origin.md) — Opt-in `CCDB_FRONT_DOOR`: Cloudflare Access, IAP or any JWKS-signed JWT, checked before everything (accepted, 2026-12-01).
- [ADR-0033: Make each Workspace project a goal, show goals as a tree, and count the work no goal holds](0033-make-each-workspace-project-a-goal-and-count-unplaced-work.md) — Project overview's done-when is the goal; focus note is the upper level; unplaced share warns (accepted, 2026-12-03).
- [ADR-0034: Backfill the placement of older threads, and let an upper goal hold a context](0034-backfill-placement-of-older-threads-and-let-goals-hold-contexts.md) — Once-per-state background placement of unplaced threads; contexts on a goal's projects line (accepted, 2026-12-03).
- [ADR-0035: Let projects inside a goal-linked context follow that goal](0035-let-projects-in-a-goal-linked-context-follow-it.md) — A project no goal links goes under the goal linking its deepest context; explicit project links win (accepted, 2026-12-04).
- [ADR-0036: Open the Console on a goals dashboard, and drop the display-mode switch](0036-open-the-console-on-a-goals-dashboard.md) — Goals dashboard as the first screen, operator-allowed embedded dashboards, one display mode (accepted, 2026-12-04).
- [ADR-0037: Fold the LLM details of a thread behind one "Auto" line instead of adding a simple mode](0037-fold-llm-details-behind-an-auto-line.md) — Backend/model/effort pickers fold behind one line; 🧠 context and the usage strip always stay on screen (#1938)
- [ADR-0038: Let scripts register on/off switches that a person flips in the Console](0038-add-console-switches-as-registered-data.md) — Boolean switch groups registered over /api/switches, one-tap toggles in the Console, values kept across re-registration (accepted, 2026-12-05).
- [ADR-0039: Lead the goals dashboard with outcomes and the person's own time, and drop embedded dashboards](0039-lead-the-goals-dashboard-with-outcomes-and-the-persons-time.md) — Metric line leads each goal, level counts only threads a person wrote in (attention record), focus star and next action, related pages as plain links (accepted, 2026-12-07).
- [ADR-0040: Make every feature work the same on every frontend](0040-make-every-feature-work-the-same-on-every-frontend.md) — Features written once in the core, frontends translate; triggers as core events, one command registry, router-only access, person-addressed notifications, parity matrix enforced in CI (accepted, 2026-12-09).
- [ADR-0041: Rank the secretary's cards by urgency and leverage, sign-in waits first](0041-rank-secretary-cards-by-urgency-and-leverage.md) — Optional due_at / unblocks on decision requests; tiers: sign-in waits, due soon, ≥1h of agent work, then Focus order; reasons shown on cards and in the morning brief (accepted, 2026-12-09).
- [ADR-0042: Build the goal tree from the Workspace folder tree, change a parent with one frontmatter key, and ship it behind a preview switch](0042-build-the-goal-tree-from-the-workspace-folders.md) — Folder tree is the goal tree; `goal: top|<pillar id>|none` in the folder's own file; pillars nest by heading depth with an ID line; GUI writes only that line with undo; preview behind CCDB_CONSOLE_GOAL_TREE or the Console's development preview setting (accepted, 2026-12-10).
- [ADR-0043: Check the goal tree for notes and threads that disagree](0043-check-the-goal-tree-for-notes-and-threads-that-disagree.md) — Rules find the mismatches (task vs thread, closed project/pillar with open work, stale records, gone bindings, unplaced folders) without a model; GET lists them, POST starts one agent check per scope that fixes the obvious and asks the rest in one decision request; behind the goal tree preview (accepted, 2026-12-10).
- [ADR-0044: Update the Workspace notes in a forked follow-up conversation when a thread is marked done](0044-update-the-notes-in-a-forked-follow-up-after-done.md) — Done (button, /complete, auto-completion) starts one follow-up filed under the thread; forks the session on the same AI when possible, else fresh with summary/notes/last messages; edits only notes, closes itself, no loops, once per activity; replaces the string-matching mirror while it runs; off by default (accepted, 2026-12-10).
- [ADR-0046: Accept every decision card, and make a tap a complete answer](0046-accept-every-decision-card-and-make-a-tap-a-complete-answer.md) — the relay never refuses a card for its content (normalize, repair, fill, cut, or build one; warnings say what changed); card types choice/multi/input with a note field; a tap sends the choice and the relay writes the complete answer from the stored card; agents use ccdb-ask instead of JSON (accepted, 2026-12-13).
- [ADR-0047: Bring a goal tree scope up to date from its records](0047-bring-a-goal-tree-scope-up-to-date-from-its-records.md) — 🔄 on every pillar/context/folder row and the heading starts one agent per scope that reads the notes, bound threads, repositories (read only) and daily notes and rewrites the sources the tree reads (milestone table, next actions, last update) from evidence; notes only, judgement in one decision request; behind the goal tree preview. Amended: a scope with several folders starts as a manager in parent mode, one child per project, then a review of each pillar against its done-when (accepted, 2026-12-13).
- [ADR-0048: Build Console screens from page kinds and a shared widget catalog](0048-build-console-screens-from-page-kinds-and-a-widget-catalog.md) — pages get a `kind`; `board` lays out a Console-owned catalog: data widgets, live ones (threads, decisions, ask), filters and detail; providers push board JSON over `/api/pages` or are Python files the operator enables, and answer declared actions with a fixed set of effects; no provider code in the browser; Goals is the first provider, switched over only when its browser tests pass on the board (accepted, 2026-12-15).

- [ADR-0049: Goals and scheduled work in Console 6](0049-goals-and-scheduled-work-in-console-6.md)
- [ADR-0050: Offer Kanban as a layout of the current work list](0050-kanban-work-list.md)
- [ADR-0051: Let Goals say by itself which goals need the person and what moves them on](0051-let-goals-say-what-needs-the-person.md) — Goals and the Secretary home lead with up to three goals found by rules without AI (past a date, stopped, finished work not recorded, something missing), each with its reason and one existing action; Later returns when the facts change; Console goals follow their conversations (accepted, 2026-12-25).
- [ADR-0052: Give the goals a conversation of their own that starts no other work](0052-give-the-goals-a-conversation-that-starts-no-work.md) — A goal session on a quiet screen; only the goals note changes, the rest is set aside (accepted, 2026-12-26)
- [ADR-0053: Compute only what changed on the Console board](0053-compute-only-what-changed-on-the-console-board.md) — Each step of the board reuses, item by item, what was made from equal inputs; the home view loads recent items first and the board never waits long for pages that compute themselves (accepted, 2026-12-26)
- [ADR-0054: Search transcripts in a process of their own](0054-search-transcripts-in-a-process-of-their-own.md) — A body search reads the transcripts outside the relay process, newest first, and only three run at a time, so it cannot hold up the Console (accepted, 2026-12-27)
- [ADR-0055: Anonymize whole conversations on the API path](0055-anonymize-whole-conversations-on-the-api-path.md) — A loopback relay rewrites every request of Claude Code with an alias table and a CPU detector; what was sent is never changed later, and what cannot be covered is refused (accepted, 2026-12-27)
- [ADR-0056: Turn anonymization on per context, and let only a person turn it off](0056-turn-anonymization-on-per-context.md) — A context or project is On, Off or Inherit; a conversation keeps On wherever it moves; guesses can turn it on but never off; the relay's own model calls follow the same decision (accepted, 2026-12-27)
- [ADR-0057: Keep a record of scheduled runs and show every schedule in one list](0057-keep-a-record-of-scheduled-runs-and-show-every-schedule-in-one-list.md) — A row per run of an AI task, one-time work used up before it runs, success never inferred; tasks, routines and external jobs share one list but keep their engines (accepted, 2026-12-30)
- [ADR-0058: Anonymize Codex conversations with the ChatGPT sign-in](0058-anonymize-codex-with-its-chatgpt-sign-in.md) — The relay passes the CLI's own sign-in on to the ChatGPT endpoint and builds every request from known fields only (accepted, 2026-12-30)
- [ADR-0059: Settle every turn with a next step](0059-settle-every-turn-with-a-next-step.md) — An ended turn needs the person, is finished or resumes by itself; otherwise the agent is asked once and then the person gets a card (accepted, 2026-12-30)
- [ADR-0060: Record who controls each conversation title](0060-automatic-conversation-titles.md) — Protect manual and legacy names, share Discord edit capacity and persist retitle windows (accepted, 2026-12-31)
- [ADR-0061: Run every local job on one engine](0061-run-every-local-job-on-one-engine.md) — Standard jobs and an operator's private command files share one engine, which can live outside the Console; jobs that need an optional provider say so (accepted, 2027-01-01)
- [ADR-0062: Choose the AI of the relay's own jobs, and drop the external scheduler's job list](0062-choose-the-ai-of-the-relays-own-jobs.md) — The per-job AI screen lists private jobs marked `uses_ai`; the list read from another scheduler is gone (accepted, 2027-01-02)
