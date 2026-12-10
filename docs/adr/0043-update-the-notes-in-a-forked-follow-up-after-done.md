---
type: adr
id: ADR-0043
title: Update the Workspace notes in a forked follow-up conversation when a thread is marked done
decision: When a person (Done button, /api/threads/{id}/complete) or evidence-based auto-completion marks a thread done, the Console starts one follow-up conversation filed under it. It forks the finished session (--fork-session) on the same backend, model and effort when it can, and otherwise starts fresh with the summary, the notes the thread wrote, its last messages and the Workspace binding. It edits only Workspace notes, closes itself after a successful turn, never triggers another follow-up, and runs at most once per stretch of activity. While it runs, the string-matching Done mirror is skipped. Off by default (Console setting or CCDB_COMPLETION_FOLLOWUP); the follow-up's AI can be pinned in the Console.
status: accepted
date: 2026-12-10
decided_by: human
deciders: [owner, Claude]
scope: repository
extends: ADR-0042
---

# ADR-0043: Update the Workspace notes in a forked follow-up conversation when a thread is marked done

## Context

The owner's observation (2026-12-10): seen at the level of the goal tree (ADR-0042), the notes
and the threads disagree in many places. A thread finishes; its project's `status.md` still lists
the task as open, `log.md` has no entry, and the overview describes an earlier state.

The Done button already mirrors itself into the Workspace (`_workspace_finish`): it looks for a
next action whose text matches the thread's title and checks it, or writes "会話完了: <title>"
to `log.md`. That is string matching. It cannot know that the thread finished a *differently
worded* task, left a follow-up step behind, or changed what the overview should say. Only
something that knows what happened in the thread can write that — the agent that did the work.

Asking the person to tell the agent "now update the notes" before every Done is exactly the
chore the Console exists to remove. Asking the thread's own agent to do it in the same
conversation would reopen a thread the person just closed.

## Decision

1. **Trigger.** `ConsoleServer.complete_item(..., mirror_workspace=True)` — the path shared by the
   Done button, `POST /api/threads/{id}/complete` (the user's explicit request) and evidence-based
   auto-completion — starts the follow-up. Automatic housekeeping closes (`auto_close`, which
   passes `mirror_workspace=False`) do not: they end idle threads, not finished work.

2. **Context by forking, not summarising.** When the finished session can be branched — Claude
   Code, the follow-up's backend equals the session's backend, and the transcript is on disk —
   the follow-up resumes it with `--fork-session` through the existing `/fork` machinery (#1870,
   `ConsoleSessionHost.open_session`). It then knows everything the thread knew, without a lossy
   re-summary, and the original session is untouched.

   Backends that cannot fork are **never** resumed: resuming a Codex session would *continue* the
   finished thread's own session rather than branch it. They — and a missing transcript, or a
   pinned AI on another backend — get a fresh conversation with the material that is cheap and
   reliable to gather: the title, the session summary, the notes the transcript wrote, the last
   8 messages (cut at 1,500 characters each) and the Workspace binding with its brief.

3. **The AI.** The default is the finished thread's own backend, model and effort: the prompt
   cache is per model, and a fork on another model re-reads the whole conversation uncached.
   A person may pin a different AI in the Console (e.g. a cheaper model); it is validated like any
   screen AI. A pinned AI on the same backend still forks; on another backend it goes fresh.

   *Cache expiry.* When the person presses Done long after the last turn, the cache has expired
   and the fork re-reads the transcript at full input price. We fork anyway: that one read costs
   the same as a person typing `/fork`, it is bounded by the conversation's size (which the CLI
   already compacts), and the alternative — a summary — is the lossy path that produced the
   inconsistencies in the first place. In the common case Done follows the last turn within
   minutes and the cache is warm. Anyone for whom the cost matters pins a cheaper model.

4. **Scope of the follow-up.** Its prompt carries the Ebi Workspace recording rules in short
   (completed next actions → `[x]`, the next step → next actions, `最終更新:` → today, a dated
   `log.md` entry, the overview or goal-node note only where now wrong, one line in the daily
   note) and forbids everything else: no PRs, issues, comments, chat/Teams posts, mail, lounge
   posts, commits or pushes; no outcome markers, no spawning, no questions. If the notes already
   match, it changes nothing.

5. **Place on the board.** It is filed under the finished thread (lineage, family tag), so it is
   reachable from it. The finished parent keeps its ✅ — `mark_parent_thread_name` now leaves
   status markers in front (before this change, tagging a finished parent dropped its outcome).
   After a turn that ran, the relay completes the follow-up itself
   (`complete_item(..., mirror_workspace=False)`), so it never appears under "needs you". A
   failed turn stays open: its error is the thing to look at.

6. **Loops and duplicates.** `completion_followup.of.<key>` marks a follow-up; completing one
   never starts another (and the relay's own close passes `mirror_workspace=False` as well).
   `completion_followup.ran.<thread>` records the activity covered (`session_id@last_used_at`),
   claimed under a per-thread lock *before* the spawn and rolled back if the spawn fails: the same
   completion twice starts one follow-up, and reopen → Done again starts another only when the
   thread had a new turn in between.

7. **Relation to the mechanical mirror.** When a follow-up starts, `_workspace_finish` is skipped —
   two writers on the same `status.md` would race, and the follow-up's judgement supersedes a
   title match. When none starts (off, no session, no new turns, or a start failure), the mirror
   runs exactly as before. Reopen still unchecks what the mirror would.

8. **Switch.** Off by default. The person turns it on in the Console ("📝 Notes after Done" in the
   menu; settings table `console.completion_followup`), or the operator forces it with
   `CCDB_COMPLETION_FOLLOWUP=1|0`, which the Console then shows read-only.

## Consequences

- Every Done in a Workspace-bound deployment with the switch on costs one extra agent turn. On a
  warm cache that is mostly cached input; on a cold one it is one full read of the transcript.
- Notes and threads converge without the person asking — the inconsistency ADR-0042 made visible
  is closed at the moment it arises.
- A thread with no Workspace binding still gets a follow-up; it is told to pick the project
  only when one clearly fits, and otherwise to change nothing.
- A follow-up for a Discord or Teams thread opens in the Console (it is relay housekeeping, not a
  conversation the person takes part in).

## Alternatives considered

- **Improve the string matching.** Cannot learn about work the title does not name.
- **Ask the thread itself before closing.** Reopens the thread the person just closed, and blocks
  the Done on an agent turn.
- **A scheduled sweep over finished threads.** Later and coarser; it would summarise instead of
  fork, and the cache would always be cold.
- **Always summarise (never fork).** Simpler, but lossy exactly where accuracy matters, and it
  throws away the warm cache.
