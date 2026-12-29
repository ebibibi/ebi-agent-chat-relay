# Goals in the Console

When agents finish work all day, it is easy to stay busy and still miss what matters. Goals helps you check. Write down what you want in six months, in a few years or in your life, then see whether your daily work moves toward it. A single task needs no goal: ask for it in a conversation.

A useful rhythm is ten minutes once a week: look at which goals got attention, choose what to focus on and drop what serves none of them. The Console alone keeps your goals and the conversations you start from them. Sorting other conversations under goals, the 7- and 30-day shares and the AI review need a [connected goals note](#connect-an-optional-workspace).

![Goals with a goals note: the share of your conversations that served a goal over 7 and 30 days, and each goal with its project, milestone and next action](images/guide/en/goals-activity.png)

<sub>Every screenshot on this page uses fictional sample data. Regenerate them with
[`scripts/docs_screenshots/run.sh`](../scripts/docs_screenshots/run.sh).</sub>

| | Console alone | With a goals note |
|---|---|---|
| Where goals live | The Console settings database | A Markdown note you choose |
| Save, edit and mark goals achieved | ✅ | ✅ (edits the note) |
| Plan with AI, Talk to AI, linked conversations | ✅ | ✅ |
| Take time with your goals: a quiet conversation about the goals themselves | ✅ once you save a goal; you enter agreed changes | ✅ writes agreed changes to the note |
| Sort other conversations under goals | — | ✅ by your choice, project, parent or context |
| Stopped goals, passed dates and the next step, without AI | ✅ | ✅ also milestones, tasks and metrics |
| 7- and 30-day shares, neglected goals | — | ✅ |
| AI review of priorities, goal tree, milestones | — | ✅ |
| Needs a plugin or a scheduler | No | No. A folder of Markdown notes is enough; [Ebi Workspace](console.md#optional-ebi-workspace) can provide one |

## See what needs you now

**Goals that need you now** leads the Goals screen and appears on the Secretary home. It names up to three goals, why each is there and one step that moves it on. On the Goals screen, the rest are under **more**. Filtering by area hides this section. The list comes from your records by fixed rules. It never uses AI and never starts work by itself.

| What it notices | What the first button does |
|---|---|
| The goal's due date passed | Edit the goal |
| A milestone is past its date, or a record is older than its conversations | Bring the goal's records up to date with AI, after a confirmation. In the flat list, a late milestone asks AI for a next step instead |
| A task is overdue | Run it, ask for steps, or open its conversation |
| A conversation finished but its task is still open | Mark the task done, without AI |
| Every conversation of a Console goal finished | Plan the next step, or mark the goal achieved |
| No linked conversation moved for 14 days, or nothing was started | Start the next task or ask AI for a next step. For a Console goal, open the quiet conversation or plan with AI |
| No next action, completion criteria, metric value or date | Write it, or work it out with AI |

Choose **Later** to put a goal off for 7 days, or 30 days when a detail is missing or a record is out of date. It returns sooner if its dates, tasks or conversations change. After you start work from a card, the goal gets three days before it can appear again.

If your notes folder has a [delivery queue](workspace-delivery.md), the section also says how many note updates have not arrived, how many stopped and need a look, and since when. Until they arrive, this screen shows the older text. Check there before starting the same update again.

Milestones, tasks and metrics need a goals note. The two checks that compare notes with conversations also need the goal tree layout. Overdue tasks have their own list on the Secretary home, so that home leaves them out here.

## Take time with your goals

**🧭 Take time with your goals**, at the top of the Goals screen, opens a conversation about the goals themselves: what you have done, what is moving, what comes next and whether each goal is still the right one. The menu, the lists and the controls of the thread disappear, and other threads ring no chime in that window.

The AI reads your records first, then asks one question at a time. It is told to start no other work. A bug, a task or an idea that comes up goes on a list of things set aside, even if you ask for it on the spot. The relay also refuses to open child threads from this conversation. The rule on edits is an instruction to the AI, not a technical lock.

You can keep a goal as it is, record progress, or change, add, pause or drop one. The AI shows the wording before and after, and writes it to your goals note once you agree. For goals kept by the Console alone, it gives you the wording to enter with **Edit**.

When you say you want to stop, the AI sums up and asks whether to write down the list of things set aside. **✅ End this session** then marks the conversation done. **✕ Full console** (or Esc) brings the normal screen back without ending it. Until you end it, the button on Goals reads **🧭 Continue the last session**, and **Start afresh** opens a new one.

For a written report with proposals instead of a conversation, use [Review goals with AI](#review-priorities).

## Open and set up Goals

Choose **🧭 Goals** at the top of the menu, press **g → o**, or visit `/#goals`. Old `/#page/goals-preview` links and saved browser preferences still work. Without a view in the URL, the Console opens your chosen home board. It falls back to Goals if the choice is missing or unavailable.

### Start with Console alone

1. Under **Console goals**, choose **＋ Add goal**. Enter something you want over months or years, how you will know you are there and, if you like, a due date. For example, “The office IT runs without me” is done when “I take two weeks off and nobody has to call me.”

   ![The Add goal form: a title and what done looks like](images/guide/en/goal-add.png)
2. Choose **Save**. Anyone using this Console can see and edit these goals. Saving starts no AI work. Reopen Goals after a restart to see the same records in the Console settings database.

   ![Three Console goals, each with Edit, Mark achieved, Talk to AI and Plan with AI](images/guide/en/goals-console.png)
3. Choose **Plan with AI** and confirm to start a conversation using your usual permissions and quota. The prompt includes the title and completion criteria and asks for a plan before taking action. This instruction does not restrict tools.

   ![Plan with AI opens a conversation that proposes a plan and waits for approval](images/guide/en/goal-plan-thread.png)

   For a question or an instruction of your own, use **💬 Talk to AI**. Your message goes with the title and completion criteria.

   ![Talk to AI: write your own question about the goal and start the conversation](images/guide/en/goal-talk.png)

   Expand the goal (▸) to see and reopen its linked conversations. The row counts how many finished and marks a due date that has passed. The count is activity, not progress: only you mark the goal achieved. Once a goal has a linked conversation, **Plan with AI** becomes **Plan the next step with AI**. It gives the new conversation the titles of up to ten finished ones.

   ![An expanded goal lists the conversations started from it](images/guide/en/goals-console-linked.png)
4. Use **Edit** to revise the record. Confirm **Mark achieved** when the criteria are met. **Reopen** reverses that change. Refresh before retrying a stale action.

The board supports 100 Console goals, including completed ones, with titles up to 160 characters and criteria up to 480. Each goal shows up to ten linked conversations. Keep the settings database when upgrading. No Workspace, vault, scheduler or Board pages preview is required.

To check for open work after marking goals achieved, run the
[goal consistency check](routines.md#check-a-goal-without-starting-ai) in Automation.

### Connect an optional Workspace

Existing Console goals stay in their own section. Connecting a note never copies or merges them. The remaining sections describe note-backed goals.

Set up Ebi Workspace. If Console was already running, open **Ebi Workspace** and choose **Check connection**. Then enter the vault path to your [goals note](console.md#goals). **＋ Add goal** writes to that note. To filter by area, group goal numbers near the top of the note.
Each `###` heading is one goal. **Done when**, **Due**, **Metric** and **Projects** lines are read by label.

![A goals note: each heading is a goal with Done when, Due, Metric and Projects lines](images/guide/en/note-viewer.png)

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

Check the groups after renumbering. Select **All** to see the overall AI report again.

## Define outcomes

**Goals and outcomes** leads the list in note order. Even goals with metrics show your completion criteria. Choose **Open** for the full text. Choose **Edit** in the detail panel, enter the criteria and select **Save changes**. Changing a deadline replaces the entire field, including annotations.

![Goals and outcomes from a goals note, under AI review and next steps](images/guide/en/goals-note-board.png)

For help, choose **Open** → **Refine with AI**. A new thread proposes before and after wording. If a metric contains `?`, use **Review metric with AI**. Approve changes in the thread.

## Delegate and track work

**💬 Talk to AI** on a goal opens an empty message for it. Send a question or an instruction to start a conversation linked to that goal. If the board refreshes while you write, the draft can still be sent.

Goals and Focus share a capture box. Choose a workspace or leave placement automatic. You can also pin the task, attach files and select a goal. When you switch between Goals and Focus, your draft, attachments and selected goal stay in the box. Clear the goal before submitting if you no longer want to link the task to it.

Check **AI starts right away** to start work or leave it unchecked to save a to-do. Press Ctrl+Enter (⌘+Enter on Mac) to submit. If submission fails, the draft stays in the box so you can retry.
Every row in Focus shows its goal and a picker to change it.

![Focus: the capture box and each conversation with its goal](images/guide/en/focus-goals.png)

In the thread header, choose a goal, **No goal** to block automatic placement or **Automatic** to restore placement by project and other rules. Answer cards below each outcome or in **Unlinked decisions**.

![A goal opened: completion criteria, next milestone, project and next actions](images/guide/en/goal-detail.png)

Open **Projects and decisions** inside a goal to see milestones and open tasks. Use **Check or delegate** to edit the status or request, then **Send to AI** to start a project thread. Confirm **Check with AI** to have a new thread compare logs with conversations. **Open milestone note** appears when the project can be identified.

**Next actions** highlights three tasks. Expand **more · by project** and choose a project to work on any remaining row. Use **Next** and **Previous** for longer lists. Each row lets you change its due date, confirm completion or open an existing conversation. A stale edit requires a refresh.

For a new conversation, 🧑 asks for preparation only, ⏳ asks for a reminder draft and other tasks can run with AI. The owner marker takes precedence. These instructions guide the agent and do not change tool permissions. Mark the original owner task done after carrying it out. Secretary groups open work by overdue, today, next seven days and later or undated.

## Switch layouts

The [goal tree](adr/0042-build-the-goal-tree-from-the-workspace-folders.md) is the default for note-backed goals. Use **Use flat list** or **Use goal tree** under the activity tools to change the shared layout. Switching views preserves the note, folder metadata and existing links. Explicit placement edits can write a `goal:` line to a folder’s `AGENTS.md` or `status.md`.

The original `console.preview.goal_tree` setting and `/console/api/preview/goal-tree` endpoint still work. An explicit `CCDB_CONSOLE_GOAL_TREE=1` forces the tree. Otherwise a saved on/off choice wins. With no saved choice, `CCDB_CONSOLE_GOAL_TREE=0` selects the flat layout. To undo a forced layout, unset the variable, restart and choose the desired view.

## Read the numbers

Select a count to see running threads, threads done this week (approximately, based on finished threads updated since Monday) or pending decisions. **Thread activity and tools** shows the share of threads linked to goals over 7 and 30 days, counting threads you wrote in. [Conversations about the goals themselves](#take-time-with-your-goals) are left out. These counts measure neither hours worked nor progress.
Under **Projects and conversations**, each goal shows how many threads you wrote in over 7 and 30 days, threads that moved only with AI, and milestone progress.
A goal with **You 7d 0 · 30d 0** got none of your attention: decide whether to start, pause or drop it.

With the optional [local importer](../examples/monthly/README.md), goal details show **Monthly results** by source and an optional target line. Expand a month for coverage and values. Anyone who can read the goal can see the results.

## Update progress and tasks

In the goal tree, choose **Reconcile all goals** under **AI review and next steps**. Confirm to start the update. It covers every goal, even when a filter hides some of them. The AI uses logs, conversations and repositories to update your workspace notes. While the update is running, choose **Open goals reconciliation** to follow the same conversation.

To limit the update to one pillar, context or folder, choose **Update** on its row and confirm.

When something needs your judgement, the AI is told to ask at most five questions in one decision card, starting with those that hold up the most work. It adds the others to the project notes as 🧑 tasks with choices and a recommendation. At most two are dated for the same day, starting tomorrow, so they come up with your daily work. The tree's **Check** action asks the same way.

## Review priorities

Under **Manage goals** (or **AI review and next steps** when suggestions are unavailable), confirm **Review goals with AI** to start a cross-project review using your usual AI quota. The agent checks records and proposes changes to the note. Approve, decline or request revisions in that thread. The agent checks approval and makes the edits there.

The dashboard shows reports prepared for display in Console threads with their timestamps. Editing the note hides the previous overall report. Up to three daily follow-up reports appear, newest first. If no suitable reply appears in a thread’s last 40 messages, check the original thread.

The collapsed **Dates and focus** section lists up to two active goals, prioritizing deadlines or suggested starts within seven days, then recorded focus, then overdue dates. For a next milestone named `7 consecutive days`, count back including the deadline. Check whether work has already begun.

With automatic triage available and **While open** selected, opening Goals uses the same AI and normal quota to review all active goals together, even when filtering the display. It receives titles, focus, outcomes, dates and constraints, metric excerpts (including partial monthly observations), upcoming milestones and up to three related task excerpts per goal. Suggestions and analysis times stay in memory until restart. Reviews default to manual. Saved preferences take precedence. The first visible suggestion appears above the list. Suggestions never execute automatically. While waiting or if unavailable, the board shows records. Set `CCDB_CONSOLE_GOAL_ADVICE=0` to disable suggestions.

Choose **Discuss suggestion** to edit the message before starting a conversation linked to the goal. If the advice refreshes while you type and the discussion still targets the same goal, you can still send your edited message.

If the suggestion disappears or the goal changes and the form says **Not sent**, your draft stays in the dialog. Copy it before closing the dialog. Check the latest suggestion and goal, then reopen **Discuss suggestion** if available and paste your draft.

### Choose when to review

Open **Review settings** beside **Review now** in **AI review and next steps** (or under the first suggestion). The settings apply to the whole Console and survive restarts.

![Review settings: automatic review mode, interval, start time and background triggers](images/guide/en/goals-review-settings.png)

**While open** checks for a review when viewed, normally every 24 hours. **Off** allows manual reviews only. **On · background** uses the usual AI quota even with the browser closed. Choose an interval from 15 minutes to 24 hours and optionally set a daily start time in server local time. Save in the language you want for scheduled suggestions. The first background check runs on the next Workspace pass, normally within a minute. Failed or incomplete reviews retry after 15 minutes in automatic modes.

In background mode, you can also trigger a review after completing a linked thread or answering a linked decision card in the Console. Events within a minute are combined. The review uses fresh records and event types, without forwarding the reply text. **Last review** tracks the last complete result. **Next review** shows the scheduled start, which can move earlier after activity. **Review now** skips the interval and shares any review in progress. Reviews do not start work or edit notes.

### Tell the AI what changed

Use **Share an update** on an active goal to replace the latest dated update (up to 500 characters) and review again. Clear and save to remove it. The text is shared in this Console, saved in its settings and included in future reviews for that goal. It does not change your vault.

To work on the record itself, choose **Open → Related notes and AI**. Open the goals note, a project status or a context’s AGENTS.md. **Ask AI** in the viewer starts a conversation with that note as context when you send your message. You can also follow up in a thread started from that note.

## Enable daily follow-up

Goals works with **Board pages** off. No schedule starts automatically. To use the optional daily follow-up feature, select the tree layout, enable **Board pages** in development previews and confirm **Enable daily follow-up** on an eligible goal with completion criteria. Daily research and drafting use normal permissions and quota. Switching to the flat list or turning off Board pages pauses runs.
