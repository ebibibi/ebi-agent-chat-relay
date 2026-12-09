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
| ✅ works | 45 | 28 | 6 |
| ❌ gap | 3 | 20 | 41 |
| ➖ n/a | 0 | 0 | 1 |

**Discord only** (19): Scheduled notification (/api/schedule), Receive upgrades after a merge, React to an external event (docs-sync, docs-translate), Investigate alerts and job failures, Warn when two sessions edit the same file, Post project links when a conversation starts, Ask an external model one anonymized question, Estimate time spent on threads, Toggle the Codex usage line after each turn, Set a completion condition for the agent, Reset the agent session, Go back to an earlier point, Branch the conversation into a new one, Choose where the agent runs (execution environment), Manage the local model runtime (Ollama), Show or change the allowed tools, Import CLI sessions and change sync settings, Resume a previous CLI session in a new conversation, List and clean up session worktrees.

## Conversation

| Capability | Discord | Console | Teams |
|---|---|---|---|
| Start a conversation | ✅ | ✅ | ✅ |
| Reply and continue the same session 🧪 | ✅ | ✅ | ✅ |
| Stop the running turn (`/stop`) | ✅ | ✅ | ✅ |
| Switch the AI backend (`/backend`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show or switch the model (`/model show`, `/model set`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Set the reasoning effort (`/effort`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Choose the subscription or provider (connection) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Approve or deny a tool the agent asks for | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ |
| Answer a question the agent asks | ✅ | ✅ | ✅ |
| Send files to the agent | ✅ | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Receive files from the agent | ✅ | ✅ | ✅ |
| Title the conversation | ✅ | ✅ | ➖ |

- **Switch the AI backend** on Teams: No backend command exists for Teams.
- **Show or switch the model** on Teams: The Teams manifest advertises `model`, but TeamsSessionHost does not answer it; the text goes to the agent.
- **Set the reasoning effort** on Teams: No effort command exists for Teams.
- **Choose the subscription or provider (connection)** on Discord: Only the Console has a connection command; Discord has no slash command for it.
- **Choose the subscription or provider (connection)** on Teams: No connection command exists for Teams.
- **Approve or deny a tool the agent asks for** on Console: ConsoleSurface.prompt_choice has no live buttons and returns None at once, so the prompt takes its default.
- **Send files to the agent** on Teams: TeamsSessionHost passes only the message text; attached files are counted for attention but never reach the agent.
- **Title the conversation** on Teams (n/a, `supports_thread_rename`): Teams reply chains have no name; the session card is retitled instead.

## Waits, schedules, notifications and triggers

| Capability | Discord | Console | Teams |
|---|---|---|---|
| Wait for an external job and resume the conversation 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Scheduled task opens a conversation 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Scheduled notification (/api/schedule) | ✅ | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) |
| Immediate notification (/api/notify) 🧪 | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Message another conversation (/api/threads/{id}/message) | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Start a child conversation (/api/spawn) | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Mark the outcome (candidate, waiting, review, action) | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Complete and archive a conversation | ✅ | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Receive upgrades after a merge (`/upgrade`) | ✅ | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) |
| React to an external event (docs-sync, docs-translate) | ✅ | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) |
| Investigate alerts and job failures | ✅ | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) |
| Warn when two sessions edit the same file | ✅ | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) | ❌ [#1846](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1846) |
| Post project links when a conversation starts | ✅ | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) | ❌ [#1844](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1844) |
| Answer a decision request card | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |
| Review a deck of visual checks | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) | ✅ | ❌ [#1838](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1838) |

- **Wait for an external job and resume the conversation** on Teams: WaitWatcherCog resumes a Console or a Discord thread only; a Teams key is looked up as a Discord thread, found missing, and the resume is dropped.
- **Scheduled task opens a conversation** on Teams: /api/tasks stores channel_id as an integer, and new conversations open on the router's primary frontend, which is Discord whenever Teams is enabled.
- **Scheduled notification (/api/schedule)** on Console: NotificationDispatchCog posts to a Discord channel id through bot.get_channel.
- **Scheduled notification (/api/schedule)** on Teams: NotificationDispatchCog posts to a Discord channel id through bot.get_channel.
- **Immediate notification (/api/notify)** on Teams: /api/notify handles a Console conversation, otherwise a Discord channel id; a Teams key is not found.
- **Message another conversation (/api/threads/{id}/message)** on Teams: _dispatch_relay delivers to a Console conversation, otherwise looks the key up as a Discord thread.
- **Start a child conversation (/api/spawn)** on Teams: /api/spawn creates a Console conversation or a Discord thread; it cannot open a Teams conversation.
- **Mark the outcome (candidate, waiting, review, action)** on Teams: _apply_thread_outcome looks a non-Console key up as a Discord thread and answers 404.
- **Complete and archive a conversation** on Teams: Completion marks go through the same Console-or-Discord lookup as outcome markers.
- **Receive upgrades after a merge** on Console: The upgrade starts from a Discord webhook message; without Discord nothing triggers it.
- **Receive upgrades after a merge** on Teams: The upgrade starts from a Discord webhook message; without Discord nothing triggers it.
- **React to an external event (docs-sync, docs-translate)** on Console: WebhookTriggerCog listens to Discord messages only.
- **React to an external event (docs-sync, docs-translate)** on Teams: WebhookTriggerCog listens to Discord messages only.
- **Investigate alerts and job failures** on Console: The watchers start from messages arriving in a Discord channel.
- **Investigate alerts and job failures** on Teams: The watchers start from messages arriving in a Discord channel.
- **Warn when two sessions edit the same file** on Console: The lounge line reaches every session, but the in-conversation warning is sent with bot.get_channel.
- **Warn when two sessions edit the same file** on Teams: The lounge line reaches every session, but the in-conversation warning is sent with bot.get_channel.
- **Post project links when a conversation starts** on Console: Runs on Discord's thread-create event only.
- **Post project links when a conversation starts** on Teams: Runs on Discord's thread-create event only.
- **Answer a decision request card** on Discord: Cards are shown and answered in the Console only; Discord shows the marker.
- **Answer a decision request card** on Teams: Cards are shown and answered in the Console only.
- **Review a deck of visual checks** on Discord: Decks are answered in the Console only.
- **Review a deck of visual checks** on Teams: Decks are answered in the Console only.

## Commands

| Capability | Discord | Console | Teams |
|---|---|---|---|
| Show what the bot can do (`/help`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| List running and known sessions (`/sessions`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Find a past conversation (`/search`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show rate-limit usage (`/usage`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Manage the session slot queue (`/queue`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Run a skill (`/skill`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Compact the conversation (`/compact`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show context window usage (`/context`) | ✅ | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Ask an external model one anonymized question (`/ask`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Estimate time spent on threads (`/attention`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Toggle the Codex usage line after each turn (`/engine-status`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Set a completion condition for the agent (`/goal`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Reset the agent session (`/clear`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Go back to an earlier point (`/rewind`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Branch the conversation into a new one (`/fork`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Choose where the agent runs (execution environment) (`/sandbox`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Manage the local model runtime (Ollama) (`/model install`, `/ollama status`, `/ollama list`, `/ollama ps`, `/ollama show`, `/ollama pull`, `/ollama rm`, `/ollama use`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Show or change the allowed tools (`/tools-show`, `/tools-set`, `/tools-reset`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Import CLI sessions and change sync settings (`/sync-sessions`, `/sync-settings`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| Resume a previous CLI session in a new conversation (`/resume`, `/resume-info`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |
| List and clean up session worktrees (`/worktree-list`, `/worktree-cleanup`) | ✅ | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) | ❌ [#1845](https://github.com/ebibibi/ebi-agent-chat-relay/issues/1845) |

- **Show what the bot can do** on Teams: The Teams manifest advertises `help`, but TeamsSessionHost does not answer it.
- **List running and known sessions** on Teams: The Teams manifest advertises `sessions`, but TeamsSessionHost does not answer it.
- **Find a past conversation** on Teams: No search command exists for Teams.
- **Show rate-limit usage** on Teams: No usage command exists for Teams.
- **Manage the session slot queue** on Teams: No queue command exists for Teams.
- **Run a skill** on Teams: No skill command exists for Teams.
- **Compact the conversation** on Teams: Typed text reaches Claude's CLI as a built-in, but Codex compaction is not handled.
- **Show context window usage** on Teams: No context command exists for Teams.
- **Ask an external model one anonymized question** on Console: Discord slash command only.
- **Ask an external model one anonymized question** on Teams: Discord slash command only.
- **Estimate time spent on threads** on Console: The Console records attention but has no view of the estimate.
- **Estimate time spent on threads** on Teams: Discord slash command only.
- **Toggle the Codex usage line after each turn** on Console: The usage page shows Codex limits but cannot toggle the per-turn line.
- **Toggle the Codex usage line after each turn** on Teams: Discord slash command only.
- **Set a completion condition for the agent** on Console: Discord slash command only (Console goals are a different, workspace-level feature).
- **Set a completion condition for the agent** on Teams: Discord slash command only.
- **Reset the agent session** on Console: Discord slash command only.
- **Reset the agent session** on Teams: Discord slash command only.
- **Go back to an earlier point** on Console: Discord slash command only.
- **Go back to an earlier point** on Teams: Discord slash command only.
- **Branch the conversation into a new one** on Console: Discord slash command only.
- **Branch the conversation into a new one** on Teams: Discord slash command only.
- **Choose where the agent runs (execution environment)** on Console: Discord slash command only.
- **Choose where the agent runs (execution environment)** on Teams: Discord slash command only.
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
