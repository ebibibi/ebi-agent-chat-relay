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
| ✅ works | 46 | 40 | 24 |
| ❌ gap | 2 | 8 | 23 |
| ➖ n/a | 0 | 0 | 1 |

**Discord only** (7): Warn when two sessions edit the same file, Branch the conversation into a new one, Manage the local model runtime (Ollama), Show or change the allowed tools, Import CLI sessions and change sync settings, Resume a previous CLI session in a new conversation, List and clean up session worktrees.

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

- **Approve or deny a tool the agent asks for** on Console: ConsoleSurface.prompt_choice has no live buttons and returns None at once, so the prompt takes its default.
- **Send files to the agent** on Teams: TeamsSessionHost passes only the message text; attached files are counted for attention but never reach the agent.
- **Title the conversation** on Teams (n/a, `supports_thread_rename`): Teams reply chains have no name; the session card is retitled instead.

## Waits, schedules, notifications and triggers

| Capability | Discord | Console | Teams |
|---|---|---|---|
| Wait for an external job and resume the conversation 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Scheduled task opens a conversation 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Scheduled notification (/api/schedule) 🧪 | ✅ | ✅ | ✅ |
| Immediate notification (/api/notify) 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Message another conversation (/api/threads/{id}/message) | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Start a child conversation (/api/spawn) | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Mark the outcome (candidate, waiting, review, action) | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Complete and archive a conversation | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Receive upgrades after a merge (`/upgrade`) 🧪 | ✅ | ✅ | ✅ |
| React to an external event (docs-sync, docs-translate) 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Investigate alerts and job failures 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Warn when two sessions edit the same file | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Post project links when a conversation starts | ✅ | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Answer a decision request card | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Review a deck of visual checks | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |

- **Wait for an external job and resume the conversation** on Teams: WaitWatcherCog resumes a Console or a Discord thread only; a Teams key is looked up as a Discord thread, found missing, and the resume is dropped.
- **Scheduled task opens a conversation** on Teams: /api/tasks stores channel_id as an integer, and new conversations open on the router's primary frontend, which is Discord whenever Teams is enabled.
- **Immediate notification (/api/notify)** on Teams: /api/notify handles a Console conversation, otherwise a Discord channel id; a Teams key is not found.
- **Message another conversation (/api/threads/{id}/message)** on Teams: _dispatch_relay delivers to a Console conversation, otherwise looks the key up as a Discord thread.
- **Start a child conversation (/api/spawn)** on Teams: /api/spawn creates a Console conversation or a Discord thread; it cannot open a Teams conversation.
- **Mark the outcome (candidate, waiting, review, action)** on Teams: _apply_thread_outcome looks a non-Console key up as a Discord thread and answers 404.
- **Complete and archive a conversation** on Teams: Completion marks go through the same Console-or-Discord lookup as outcome markers.
- **React to an external event (docs-sync, docs-translate)** on Teams: Trigger runs open on the router's primary frontend, which is Discord whenever Teams is enabled.
- **Investigate alerts and job failures** on Teams: Investigations open on the router's primary frontend, which is Discord whenever Teams is enabled.
- **Warn when two sessions edit the same file** on Console: The lounge line reaches every session, but the in-conversation warning is sent with bot.get_channel.
- **Warn when two sessions edit the same file** on Teams: The lounge line reaches every session, but the in-conversation warning is sent with bot.get_channel.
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
| Find a past conversation (`/search`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show rate-limit usage (`/usage`) | ✅ | ✅ | ✅ |
| Manage the session slot queue (`/queue`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Run a skill (`/skill`) | ✅ | ✅ | ✅ |
| Compact the conversation (`/compact`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show context window usage (`/context`) | ✅ | ✅ | ✅ |
| Ask an external model one anonymized question (`/ask`) | ✅ | ✅ | ✅ |
| Estimate time spent on threads (`/attention`) | ✅ | ✅ | ✅ |
| Toggle the Codex usage line after each turn (`/engine-status`) | ✅ | ✅ | ✅ |
| Set a completion condition for the agent (`/goal`) | ✅ | ✅ | ✅ |
| Reset the agent session (`/clear`) | ✅ | ✅ | ✅ |
| Go back to an earlier point (`/rewind`) | ✅ | ✅ | ✅ |
| Branch the conversation into a new one (`/fork`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Choose where the agent runs (execution environment) (`/sandbox`) | ✅ | ✅ | ✅ |
| Manage the local model runtime (Ollama) (`/model install`, `/ollama status`, `/ollama list`, `/ollama ps`, `/ollama show`, `/ollama pull`, `/ollama rm`, `/ollama use`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show or change the allowed tools (`/tools-show`, `/tools-set`, `/tools-reset`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Import CLI sessions and change sync settings (`/sync-sessions`, `/sync-settings`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Resume a previous CLI session in a new conversation (`/resume`, `/resume-info`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| List and clean up session worktrees (`/worktree-list`, `/worktree-cleanup`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |

- **Find a past conversation** on Teams: No search command exists for Teams.
- **Manage the session slot queue** on Teams: No queue command exists for Teams.
- **Compact the conversation** on Teams: Typed text reaches Claude's CLI as a built-in, but Codex compaction is not handled.
- **Branch the conversation into a new one** on Console: Discord slash command only.
- **Branch the conversation into a new one** on Teams: Discord slash command only.
- **Manage the local model runtime (Ollama)** on Console: Discord slash commands only.
- **Manage the local model runtime (Ollama)** on Teams: Discord slash commands only.
- **Show or change the allowed tools** on Console: Discord slash commands only.
- **Show or change the allowed tools** on Teams: Discord slash commands only.
- **Import CLI sessions and change sync settings** on Console: Discord slash commands only; imported sessions become Discord threads.
- **Import CLI sessions and change sync settings** on Teams: Discord slash commands only.
- **Resume a previous CLI session in a new conversation** on Console: Discord slash commands only.
- **Resume a previous CLI session in a new conversation** on Teams: Discord slash commands only.
- **List and clean up session worktrees** on Console: Discord slash commands only.
- **List and clean up session worktrees** on Teams: Discord slash commands only.
