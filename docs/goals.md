# Goals in the Console

## Open and set up Goals

Choose **🧭 Goals** at the top of the menu, press **g → o**, or visit `/#goals`. Old `/#page/goals-preview` links and saved browser preferences still work. Without a view in the URL, the Console opens your chosen home board. It falls back to Goals if the choice is missing or unavailable.

Set up Ebi Workspace and enter the vault path to your [goals note](console.md#goals). **＋ Add goal** writes to that note. To filter by area, group goal numbers near the top of the note.

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Check the groups after renumbering. Select **All** to see the overall AI report again.

## Define outcomes

**Goals and outcomes** leads the list in note order. Even goals with metrics show your completion criteria. Choose **Open** for the full text. Choose **Edit** in the detail panel, enter the criteria and select **Save changes**. Changing a deadline replaces the entire field, including annotations.

For help, choose **Open** → **Refine with AI**. A new thread proposes before and after wording. If a metric contains `?`, use **Review metric with AI**. Approve changes in the thread.

## Delegate and track work

Goals and Focus share a capture box. Choose a workspace or leave placement automatic. You can also pin the task, attach files and select a goal. When you switch between Goals and Focus, your draft, attachments and selected goal stay in the box. Clear the goal before submitting if you no longer want to link the task to it.

Check **AI starts right away** to start work or leave it unchecked to save a to-do. Press Ctrl+Enter (⌘+Enter on Mac) to submit. If submission fails, the draft stays in the box so you can retry.

In the thread header, choose a goal, **No goal** to block automatic placement or **Automatic** to restore placement by project and other rules. Answer cards below each outcome or in **Unlinked decisions**.

Open **Projects and decisions** inside a goal to see milestones and open tasks. Use **Check or delegate** to edit the status or request, then **Send to AI** to start a project thread. Confirm **Check with AI** to have a new thread compare logs with conversations. **Open milestone note** appears when the project can be identified.

**Next actions** highlights three tasks. Expand **more · by project** and choose a project to work on any remaining row. Use **Next** and **Previous** for longer lists. Each row lets you change its due date, confirm completion or open an existing conversation. A stale edit requires a refresh.

For a new conversation, 🧑 asks for preparation only, ⏳ asks for a reminder draft and other tasks can run with AI. The owner marker takes precedence. These instructions guide the agent and do not change tool permissions. Mark the original owner task done after carrying it out. Secretary groups open work by overdue, today, next seven days and later or undated.

## Read the numbers

Select a count to see running threads, threads done this week (approximately, based on finished threads updated since Monday) or pending decisions. **Thread activity and tools** shows the share of threads linked to goals over 7 and 30 days, counting threads you wrote in. These counts measure neither hours worked nor progress.

With the optional [local importer](../examples/monthly/README.md), goal details show **Monthly results** by source and an optional target line. Expand a month for coverage and values. Anyone who can read the goal can see the results.

## Update progress and tasks

With the [Goal tree preview](console.md#goal-tree-preview) on, choose **Reconcile all goals** under **AI review and next steps**. One tap starts the update without confirmation. It covers every goal, even when a filter hides some of them. The AI uses logs, conversations and repositories to update your workspace notes. While the update is running, choose **Open goals reconciliation** to follow the same conversation.

To limit the update to one pillar, context or folder, choose **Update** on its row and confirm.

## Review priorities

Under **Manage goals** (or **AI review and next steps** when suggestions are unavailable), confirm **Review goals with AI** to start a cross-project review using your usual AI quota. The agent checks records and proposes changes to the note. Approve, decline or request revisions in that thread. The agent checks approval and makes the edits there.

The dashboard shows reports prepared for display in Console threads with their timestamps. Editing the note hides the previous overall report. Up to three daily follow-up reports appear, newest first. If no suitable reply appears in a thread’s last 40 messages, check the original thread.

The collapsed **Dates and focus** section lists up to two active goals, prioritizing deadlines or suggested starts within seven days, then recorded focus, then overdue dates. For a next milestone named `7 consecutive days`, count back including the deadline. Check whether work has already begun.

With automatic triage available, opening Goals uses the same AI and normal quota to review all active goals together, even when filtering the display. It receives titles, focus, outcomes, dates and constraints, metric excerpts (including partial monthly observations), upcoming milestones and up to three related task excerpts per goal. Suggestions and analysis times stay in memory until restart. By default the board requests a new review when viewed after 24 hours. The first visible suggestion appears above the list. Suggestions never execute automatically. While waiting or if unavailable, the board shows records. Set `CCDB_CONSOLE_GOAL_ADVICE=0` to disable suggestions.

Choose **Discuss suggestion** to edit the message before starting a conversation linked to the goal. If the advice refreshes while you type and the discussion still targets the same goal, you can still send your edited message.

If the suggestion disappears or the goal changes and the form says **Not sent**, your draft stays in the dialog. Copy it before closing the dialog. Check the latest suggestion and goal, then reopen **Discuss suggestion** if available and paste your draft.

### Choose when to review

Open **Review settings** under the first suggestion. The settings apply to the whole Console and survive restarts. **While open** keeps the default behavior. **Off** allows manual reviews only. **On · background** uses the usual AI quota even with the browser closed. Choose an interval from 15 minutes to 24 hours and optionally set a daily start time in server local time. Save in the language you want for scheduled suggestions. The first background check runs on the next Workspace pass, normally within a minute. Failed or incomplete reviews retry after 15 minutes in automatic modes.

In background mode, you can also trigger a review after completing a linked thread or answering a linked decision card in the Console. Events within a minute are combined. The review uses fresh records and event types, without forwarding the reply text. **Last review** tracks the last complete result. **Next review** shows the scheduled start, which can move earlier after activity. **Review now** skips the interval and shares any review in progress. Reviews do not start work or edit notes.

### Tell the AI what changed

Use **Share an update** on an active goal to replace the latest dated update (up to 500 characters) and review again. Clear and save to remove it. The text is shared in this Console, saved in its settings and included in future reviews for that goal. It does not change your vault.

To work on the record itself, choose **Open → Related notes and AI**. Open the goals note, a project status or a context’s AGENTS.md. **Ask AI** in the viewer starts a conversation with that note as context when you send your message. You can also follow up in a thread started from that note.

## Enable daily follow-up

Goals works with **Board pages** off in developer previews. **Goal tree** shows the folder hierarchy. No schedule starts automatically. Turn on both previews and confirm **Enable daily follow-up** on an eligible goal with completion criteria. Daily research and drafting use normal permissions and quota. Turning off either preview pauses runs.
