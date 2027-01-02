# Frontend parity

<!-- Generated from claude_discord/parity/matrix.toml by
     `python -m claude_discord.parity --write`. Do not edit by hand:
     tests/test_parity_matrix.py fails when this page is out of date. -->

Which capabilities work on which frontend ([ADR-0040](adr/0040-make-every-feature-work-the-same-on-every-frontend.md),
[#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838)).
Parity means a person can do the same things and gets the same results; how it is
operated may follow the frontend (a button, a reaction or a typed `/command`).

- ✅ works · ❌ gap: does not work yet, with the issue that closes it · ➖ not applicable:
  the platform cannot do it (`SurfaceCapabilities` says so) and the row says what is offered instead
- Rows marked 🧪 are run on all three frontends by `tests/test_parity_scenarios.py`;
  a ✅ that stops working, or a ❌ that starts working, fails CI.

## Summary

| | Discord | Console | Teams |
|---|---|---|---|
| ✅ works | 52 | 64 | 48 |
| ❌ gap | 13 | 1 | 16 |
| ➖ n/a | 0 | 0 | 1 |

**Discord only** (0): .

## Conversation

| Capability | Discord | Console | Teams |
|---|---|---|---|
| Start a conversation | ✅ | ✅ | ✅ |
| Reply and continue the same session 🧪 | ✅ | ✅ | ✅ |
| Stop the running turn (`/stop`) | ✅ | ✅ | ✅ |
| Switch the AI backend (`/backend`) | ✅ | ✅ | ✅ |
| Show or switch the model (`/model show`, `/model set`) | ✅ | ✅ | ✅ |
| Set the reasoning effort (`/effort`) | ✅ | ✅ | ✅ |
| Choose the subscription or provider (connection) (`/connection`) | ✅ | ✅ | ✅ |
| Approve or deny a tool the agent asks for | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ |
| Answer a question the agent asks | ✅ | ✅ | ✅ |
| Send files to the agent | ✅ | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Receive files from the agent | ✅ | ✅ | ✅ |
| Title the conversation | ✅ | ✅ | ➖ |
| Group the current work list into status, project or goal columns | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Ask an AI a short question without starting a thread | ❌ [#2511](https://github.com/ebibibi/ebi-agent-chat-relay/issues/2511) | ✅ | ❌ [#2511](https://github.com/ebibibi/ebi-agent-chat-relay/issues/2511) |
| Edit a .drawio diagram and watch an agent's revision animate in place | ❌ [#2505](https://github.com/ebibibi/ebi-agent-chat-relay/issues/2505) | ✅ | ❌ [#2505](https://github.com/ebibibi/ebi-agent-chat-relay/issues/2505) |
| Have the AI read stopped threads and candidates and complete the finished ones | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |

- **Approve or deny a tool the agent asks for** on Console: ConsoleSurface.prompt_choice has no live buttons and returns None at once, so the prompt takes its default.
- **Send files to the agent** on Teams: TeamsSessionHost passes only the message text; attached files are counted for attention but never reach the agent.
- **Title the conversation** on Teams (n/a, `supports_thread_rename`): Teams reply chains have no name; the session card is retitled instead.
- **Group the current work list into status, project or goal columns** on Discord: Discord has no switch for the Console work list layout.
- **Group the current work list into status, project or goal columns** on Teams: Teams has no switch for the Console work list layout.
- **Ask an AI a short question without starting a thread** on Discord: Discord has no window for a question outside a thread.
- **Ask an AI a short question without starting a thread** on Teams: Teams has no window for a question outside a thread.
- **Edit a .drawio diagram and watch an agent's revision animate in place** on Discord: Discord cannot embed the draw.io editor.
- **Edit a .drawio diagram and watch an agent's revision animate in place** on Teams: Teams cards cannot embed the draw.io editor.
- **Have the AI read stopped threads and candidates and complete the finished ones** on Discord: Discord has no list of stopped threads to press a button on.
- **Have the AI read stopped threads and candidates and complete the finished ones** on Teams: Teams has no list of stopped threads to press a button on.

## Waits, schedules, notifications and triggers

| Capability | Discord | Console | Teams |
|---|---|---|---|
| Wait for an external job and resume the conversation 🧪 | ✅ | ✅ | ✅ |
| Scheduled task opens a conversation 🧪 | ✅ | ✅ | ✅ |
| Scheduled tasks keep a result per run, and one-time work runs once | ✅ | ✅ | ✅ |
| One screen for every schedule: create, edit, pause, run once, and results with their conversation | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Asks whether to pause a recurring task that keeps failing | ❌ [#2861](https://github.com/ebibibi/ebi-agent-chat-relay/issues/2861) | ✅ | ❌ [#2861](https://github.com/ebibibi/ebi-agent-chat-relay/issues/2861) |
| Scheduled notification (/api/schedule) 🧪 | ✅ | ✅ | ✅ |
| Immediate notification (/api/notify) 🧪 | ✅ | ✅ | ✅ |
| Message another conversation (/api/threads/{id}/message) 🧪 | ✅ | ✅ | ✅ |
| Start a child conversation (/api/spawn) 🧪 | ✅ | ✅ | ✅ |
| Reply to a conversation opened with auto_start: false 🧪 | ✅ | ✅ | ✅ |
| Mark the outcome (candidate, waiting, review, action) 🧪 | ✅ | ✅ | ✅ |
| Every ended turn needs you, is finished, or resumes by itself (one follow-up, then a card) 🧪 | ✅ | ✅ | ✅ |
| Complete and archive a conversation 🧪 | ✅ | ✅ | ✅ |
| Update the project notes after a conversation is completed (ADR-0044) | ✅ | ✅ | ✅ |
| Define an outcome, plan with AI and mark a goal achieved without a notes provider | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| See without AI which goals stopped or passed a date, and start the next step (ADR-0051) | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Review and rethink the goals in a quiet conversation that starts no other work (ADR-0052) | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Run, pause and retry registered routines and inspect run history | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Run an operator's own commands on time, and pause, run, stop and read them by ID (ADR-0061) | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Bring a goal tree scope's notes up to date, one project at a time (ADR-0047) | ✅ | ✅ | ✅ |
| Receive upgrades after a merge (`/upgrade`) 🧪 | ✅ | ✅ | ✅ |
| React to an external event (docs-sync, docs-translate) 🧪 | ✅ | ✅ | ✅ |
| Investigate alerts and job failures 🧪 | ✅ | ✅ | ✅ |
| Warn when two sessions edit the same file 🧪 | ✅ | ✅ | ✅ |
| Post project links when a conversation starts | ✅ | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Answer a decision request card | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Review a deck of visual checks | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |

- **One screen for every schedule: create, edit, pause, run once, and results with their conversation** on Discord: Ask the agent in chat, or use /api/tasks; the screen is in the Console.
- **One screen for every schedule: create, edit, pause, run once, and results with their conversation** on Teams: Ask the agent in chat, or use /api/tasks; the screen is in the Console.
- **Asks whether to pause a recurring task that keeps failing** on Discord: The question is a decision card, which only the Console shows.
- **Asks whether to pause a recurring task that keeps failing** on Teams: The question is a decision card, which only the Console shows.
- **Define an outcome, plan with AI and mark a goal achieved without a notes provider** on Discord: Managing Console goals requires the Goals screen.
- **Define an outcome, plan with AI and mark a goal achieved without a notes provider** on Teams: Managing Console goals requires the Goals screen.
- **See without AI which goals stopped or passed a date, and start the next step (ADR-0051)** on Discord: Goals needing attention are read on the Goals screen or the Secretary home.
- **See without AI which goals stopped or passed a date, and start the next step (ADR-0051)** on Teams: Goals needing attention are read on the Goals screen or the Secretary home.
- **Review and rethink the goals in a quiet conversation that starts no other work (ADR-0052)** on Discord: A goal session is opened from the Goals screen.
- **Review and rethink the goals in a quiet conversation that starts no other work (ADR-0052)** on Teams: A goal session is opened from the Goals screen.
- **Run, pause and retry registered routines and inspect run history** on Discord: The chat scheduler handles prompts. Routine controls require Console access.
- **Run, pause and retry registered routines and inspect run history** on Teams: Routine controls and history require Console access.
- **Run an operator's own commands on time, and pause, run, stop and read them by ID (ADR-0061)** on Discord: ccdb jobs serve runs them without the Console. Controls and results require Console access.
- **Run an operator's own commands on time, and pause, run, stop and read them by ID (ADR-0061)** on Teams: ccdb jobs serve runs them without the Console. Controls and results require Console access.
- **Post project links when a conversation starts** on Teams: A Teams conversation has no title to match a project against, so no conversation.started event is raised for it.
- **Answer a decision request card** on Discord: Cards are shown and answered in the Console only; Discord shows the marker.
- **Answer a decision request card** on Teams: Cards are shown and answered in the Console only.
- **Review a deck of visual checks** on Discord: Decks are answered in the Console only.
- **Review a deck of visual checks** on Teams: Decks are answered in the Console only.

## Commands

| Capability | Discord | Console | Teams |
|---|---|---|---|
| Show what the bot can do (`/help`) | ✅ | ✅ | ✅ |
| List running and known sessions (`/sessions`) | ✅ | ✅ | ✅ |
| Find a past conversation (`/search`) | ✅ | ✅ | ✅ |
| Show rate-limit usage (`/usage`) | ✅ | ✅ | ✅ |
| Manage the session slot queue (`/queue`) | ✅ | ✅ | ✅ |
| Run a skill (`/skill`) | ✅ | ✅ | ✅ |
| Compact the conversation (`/compact`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show context window usage (`/context`) | ✅ | ✅ | ✅ |
| Ask an external model one anonymized question (`/ask`) | ✅ | ✅ | ✅ |
| Estimate time spent on threads (`/attention`) | ✅ | ✅ | ✅ |
| Toggle the Codex usage line after each turn (`/engine-status`) | ✅ | ✅ | ✅ |
| Set a completion condition for the agent (`/goal`) | ✅ | ✅ | ✅ |
| Reset the agent session (`/clear`) | ✅ | ✅ | ✅ |
| Go back to an earlier point (`/rewind`) | ✅ | ✅ | ✅ |
| Branch the conversation into a new one (`/fork`) | ✅ | ✅ | ✅ |
| Choose where the agent runs (execution environment) (`/sandbox`) | ✅ | ✅ | ✅ |
| Hide real names from the model, per context or per conversation (`/anonymize`) | ✅ | ✅ | ✅ |
| Manage the local model runtime (Ollama) (`/model install`, `/ollama status`, `/ollama list`, `/ollama ps`, `/ollama show`, `/ollama pull`, `/ollama rm`, `/ollama use`) | ✅ | ✅ | ✅ |
| Show or change the allowed tools (`/tools-show`, `/tools-set`, `/tools-reset`) | ✅ | ✅ | ✅ |
| Import CLI sessions and change sync settings (`/sync-sessions`, `/sync-settings`) | ✅ | ✅ | ✅ |
| Resume a previous CLI session in a new conversation (`/resume`, `/resume-info`) | ✅ | ✅ | ✅ |
| List and clean up session worktrees (`/worktree-list`, `/worktree-cleanup`) | ✅ | ✅ | ✅ |

- **Compact the conversation** on Teams: Typed /compact reaches Claude's CLI as a built-in; Codex compaction runs through the Console's app-server path only.
