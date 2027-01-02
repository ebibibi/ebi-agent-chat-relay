# Ebi AI Console

The Ebi AI Console is a triage screen for the agent threads ccdb runs. It shows every thread
sorted by whose move it is, with priority, due date, snooze, project and parent/child tree, and
lets you reply, mark things done, or write down new work and hand it to an agent. It works on
desktop and phone (add it to the home screen).

It was called the Relay Console until v5. Only the name changed: the URLs (`/console/…`), the
`CCDB_CONSOLE_*` settings, the `[console]` extra and the code keep the word `console`, so an
existing setup keeps working as it is.

The JSON API under `/console/api` is the contract. The bundled web client is one consumer of it.
For recording a demo without your own data on screen, see [docs/demo.md](demo.md).

**One owner per instance.** Console sign-ins are for the instance owner. Serving several people
means one instance and one execution environment per person ([ADR-0013](adr/0013-keep-the-relay-an-interface-layer.md)).

See [ADR-0010](adr/0010-add-an-api-first-console-on-its-own-listener.md) and, for sign-in,
[ADR-0012](adr/0012-sign-in-to-the-console-with-passkeys-by-default.md).

**ℹ️ About this Console**, under **⚙️ Settings** at the bottom of the menu, shows the running version, with links to the
repository, release notes, guide and issue form. It also introduces the optional Ebi Workspace
plugin and the author. The version is shown only after sign-in.

**⏱ Load times** in that dialog shows [how long opening the Console takes](#how-long-the-console-takes).

## On a phone

The conversation keeps its composer at the bottom while earlier messages scroll independently.
Its height follows the visible viewport when the software keyboard opens. Long drafts scroll
inside the input, leaving room to read the conversation.

On screens 700 pixels wide or narrower, 📎, 🌃, 📄 and **Send** form a 2×2 block to the right of the
reply box. If the screen is also 500 pixels tall or less, such as a small phone in landscape, they
stay in a single row without 📄.

The header keeps Back, Menu, a one-tap Stop while running, and **•••**. Open **•••** for
completion, AI settings, links, pinning and task details. Child-task summaries and live activity
start collapsed on mobile; tap their headings to expand them. Replying directly to a child
still requires the explicit child-reply action.

Swipes stand in for the header buttons. In a conversation or a note, swipe right to go back
(the same layers Escape closes, one at a time). On the list, swipe a row right to finish it
(with the usual Undo toast) or left to pin or unpin it: the row follows the finger over a green
or orange band naming the action, and acts only when let go past a third of its width; short
of that it springs back. Swipe right outside the rows to open Menu and left to close it. Text
fields, the note editor and sideways-scrolling code blocks keep their own drags.

Menu also closes with the ✕ at its top, or with a tap on the dimmed area beside it. That tap only
closes the menu; it does not open the thread underneath.

On screens 900 pixels wide or narrower, Focus folds its controls so the work itself stays in view:

- **Filters & queue** opens the workspace, status, place and time filters, along with
  🔁 Work through. The number on the button is how many of those four filters are in use.
- The [guide card](#the-focus-guide) shows only its headline, such as your next move. **Details**
  opens the reasons, the next step and the remaining sections; `(+N)` counts the entries in those
  sections (family decisions and records to update).
- Long next steps and reasons on the rows are cut to two lines, and long tags to one.

Both buttons stay open or closed while the board refreshes, until you reload the page.

Changing lists from Menu returns to the list. Drafts and pending uploads survive returning to
a conversation and rotating the screen. Bulk completion controls appear after selecting a row.
Desktop controls retain their existing layout.

## Views

Use Tab to reach a thread title, its bulk selection checkbox or its other actions separately.
Enter opens the focused title. On desktop, focus a column divider and press Left or Right
to change the width. Up and Down resize the reply box when its top edge has focus.
To avoid triggering actions with letters or numbers, clear **Single-key shortcuts** under
**Settings** in the menu. The browser remembers this setting. Tab, Enter, Escape, arrow keys
and shortcuts with modifier keys still work.

To change the Console language, use the **JA | EN** toggle beside the name at the top of the menu.
The current language is filled in. Switching does not reload the page, and text you are writing
stays in place. The browser remembers your choice; until you make one, the Console uses Japanese
if it is among the browser's languages and English otherwise.

| View | Shows |
|---|---|
| **Focus** (default) | What you can do now, across every list. Importance (priority first, P0 above P1 whatever else is true; then how close the deadline is; then whose move it is) and readiness are separate axes: only work you can act on right now ranks under "Do this first" and "Then"; anything waiting for a time, a person or a job goes under "⏳ Waiting", soonest first, and moves up once the time it named has come. Each row shows the next step and why it ranks there. Work bound to a place or device (📍 home, office, work PC) is tagged; pick where you are in the bar above the list — one place or several, matched with OR — and work bound to none of them moves to "📍 Somewhere else". Set an item's place with the 📍 button in its header (pick one, Anywhere, or type a new one); add, rename and delete places under "⚙ Manage places" — a rename or delete reaches every item. Below the ranking, every other unfinished item is listed exactly once, so nothing open goes missing: "📂 Other open items" (threads not ranked because it is not your move, or the triage is stale — review/action/waiting first, then the most recent), "🤖 Agents working", "🏁 Completion candidates" (folded behind a count) and "🔍 Hidden by filters" (items the time chip, a status chip, a saved view or the search kept out — folded, one tap shows them). Each header shows its count and opens or folds on a tap; the choice is remembered. A child whose family is already on screen is reached through that family's card instead of being listed again. Only finished (Done) items are left out. Reachable with `g f` |
| **🧭 Goals** | Check whether daily work serves your long-term goals, and plan with AI. An optional [Workspace](#optional-ebi-workspace) note adds due dates, milestones and project tasks. See [Goals](#goals). Reachable with `g o` |
| **Inbox** | The ball is on you: ❓ waiting for an answer, 👀 something to review, 📋 a task only you can do, ⚠️ a failed turn |
| **Done?** | 🏁 Completion candidates: the agent believes the work is finished. Confirm it with Done (`e`), or [let the AI check](#letting-the-ai-check-and-complete) the list and complete what is finished; until then it stays listed and is never hidden by "✅ Done hidden". **🃏 Confirm one by one** goes [through them in a row](#confirming-completion-candidates-one-by-one). Reachable with `g c` |
| **Running / waiting** | Turns in progress, turns queued for a slot and threads [waiting to resume automatically](turn-endings.md#what-resumes-by-itself), with the reason and the next run time |
| **To do** | Work you wrote down that no agent has yet |
| **Idle** | The agent stopped without saying whose move it is. New turns [no longer end like this](turn-endings.md); older threads stay until their next turn. [**🤖 Let the AI check and complete**](#letting-the-ai-check-and-complete) reads the listed threads and completes the finished ones |
| **Tree** | Everything open, grouped by project (or Workspace folder when none is typed in), children under their parent |
| **Recent** | Every item, finished ones included, newest activity first, grouped by day. Rows in Running / waiting show their specific status without a second list label |
| **Snoozed / Done** | Hidden until the snooze ends / finished — by you: an agent's marker never moves an item here |

The status chips above every list narrow it to the statuses you pick — ❓ your reply, 👀 to
review, 📋 your task, 🏁 completion candidates, and so on; several at once match with OR, "All"
clears them. Each chip counts what the current list holds, and the choice is remembered per browser.

Typing **/** in the reply box lists the commands of the shared registry (`claude_discord/commands`,
the same list Teams answers and Discord's slash commands mirror): `/backend`, `/model`,
`/effort`, `/connection`, `/anonymize`, `/sandbox`, `/stop`, `/clear`, `/rewind` (then `/rewind N`), `/goal`,
`/ask`, `/attention`, `/engine-status`, `/sessions`, `/usage`, `/tools`, `/worktrees`, `/queue`,
`/ollama` (a `pull` reports in the conversation when it ends), `/fork`, `/resume`, `/resume-info`,
`/sync-sessions`, `/sync-settings` and `/help`, then the current
backend's built-ins and skills. A command that answers with a list shows it under the reply box
until dismissed; `/goal` is sent to the agent as the next turn. See `docs/parity.md`.

`/fork` opens a new conversation that branches this one's session (the first turn runs with
`--fork-session`, on the same AI), and leaves this conversation as it was. `/resume` lists recent
sessions; `/resume <session id, an 8-character prefix or words>` opens a new conversation that
continues the one it finds. `/sync-sessions` opens a conversation for each CLI session ccdb does
not know yet (`CLI_SESSIONS_PATH`, filtered by `/sync-settings`); it starts when you reply.

For Codex, type **/compact** and press **Enter** to run native compaction. A partial name
still completes with Enter or Tab; Shift+Enter still inserts a newline. The progress message
stays beside the reply box until the operation finishes or reports an error, and a failed
command remains available for retry. Compaction is refused while a turn is running,
and in an [anonymized conversation](anonymize-contexts.md#the-relays-own-model-calls).

After a successful manual compaction, the old context badge is cleared until the next reply
measures the new history. An unknown measurement is not shown as zero. App-server turns
report the model's actual context window and count cached input once in context occupancy;
these measurements are separate from billing/usage counters.

Each thread also shows how full its context window was after its last turn — 🧠 and a percentage
on the row (amber from 70%, red from 90%), used / window tokens in the detail header — so a
thread close to compaction is visible before it happens. It is shown at every level, whether the
AI details (below) are folded or open.

### Pause list updates

Open **Settings** at the bottom of the menu and choose **List updates: on** to keep incoming
changes from reordering the list. It then reads **List updates: paused**, and the Settings entry
shows ⏸ while it is folded. A notice above the list tells you when changes are waiting.

- The open conversation still receives messages.
- This tab's chimes and desktop notifications for new work wait until the list refreshes.
- Your own edits and changes of view can refresh the list. It stays paused afterwards.
- Choosing it again fetches the current list immediately.
- Pausing is off by default, affects only this tab and ends on reload.

**🧪 Development preview** is under **⚙️ Settings** in the menu; while any preview is on, the
Settings entry shows **🧪 On** even when it is folded.

### Kanban layout (development preview)

Turn on **🧪 Development preview → Kanban** to add a **List / Kanban** switch above the work
lists. Kanban shows the current view as columns, grouped by **Status**, **Section**,
**Project** or **Goal**.
The view, the filter and the status chips still apply, and a card opens the same conversation.

- Status columns follow the order and counts of the chips. Project and goal columns sort by name,
  with unassigned work last. A card linked to two goals appears in both columns.
- Section columns are the sidebar's work lists (Inbox, Done?, Running / waiting, To do, Idle) side by
  side, whichever of them is open. Done, Snoozed, Recent and saved views keep their own cards.
- **✅ Done** and **💤 Tomorrow** (until 9:00) are on the card. Done also finishes the children and says
  how many; it is not offered while a child is running. A card whose own thread is running, finished
  work and standing conversations show neither button.
- **Select all** on a column selects its cards for **Complete selected**; press it again to clear them.
- A card with no project typed in goes under its Workspace folder. A card with no goal chosen goes
  under the goal the Goals page puts it in. Choosing **no goal** keeps it out of every goal, and work
  finished more than a week ago shows a goal only if one was chosen.
- The AI Lounge and Notifications stay above the columns.
- On a desktop, scroll sideways at the bottom of the list pane, even halfway down a long column.
  On a phone, swipe between columns.
- Dragging or swiping a card changes nothing. Reorder pins in List.
- Secretary, Goals and board pages keep their own layouts.

The preview is off by default and applies to the whole deployment. Each browser remembers its own
layout and grouping. Turning the preview off restores List. See
[ADR-0050](adr/0050-kanban-work-list.md).

### draw.io diagrams (development preview)

With `CONSOLE_DRAWIO_ORIGIN` set to a draw.io editor you host, **🧪 Development preview →
draw.io diagrams** opens delivered `.drawio` files and vault diagrams in that editor, saves them
after a revision check and sends change requests to the thread. It is off by default, and without
the variable the switch does not appear. See [Edit draw.io diagrams in the Console](drawio.md).

### Fluent 2 appearance (development preview)

Turn on **🧪 Development preview → Fluent 2 appearance** to try a dark neutral palette,
Fluent corner radii and outlined badges. Built-in menu and status symbols use bundled
Fluent System Icons. Emoji in thread titles and messages stay as written. A bar marks the selected row, an underline marks
active filters and italics indicate AI guesses. The layout stays the same. The switch is
off by default. The setting applies to everyone on the server. The tab where you change it updates
at once; other open tabs update when they are reloaded or open **🧪 Development preview**.

### Compact phone header (development preview)

Turn on **🧪 Development preview → 📱 Compact phone header** to give the list more of a phone
screen. At 390 × 844 the list then starts at 118px instead of about 440px. Wide screens are
unchanged.

- AI usage, message search and the filter become icons on one header row. **📊** opens the usage
  strip with every backend and **▴** closes it. The 📊 icon turns red with a dot while a backend
  is at its limit or a CLI needs signing in, and yellow while one is only nearly used up.
- The filter icon opens the filter, **show done**, **save as view** and the chip bars above the
  list (List / Kanban, context and status). Closing keeps every choice, and the icon stays lit while
  the text filter or a status or context chip narrows the list.
- The capture box shows one line until it is tapped. Its options, Send and the Workspace picker
  come back then and stay while there is text, an attachment or a chosen Workspace.

The preview is off by default and applies to the whole deployment.

### Ask AI: a short question without a thread (development preview)

Turn on **🧪 Development preview → Ask AI** to get an **Ask AI** button in the header.
**Alt+Q** opens the same window anywhere in the Console.

- Ask a short question and get one answer. Follow-ups carry the last four exchanges. Nothing is
  stored: closing the window forgets it.
- While it answers, the window shows the question, the AI asked, a moving bar (still with reduced
  motion) and the seconds waited. The next question can be typed meanwhile; the box gets the focus
  back with the answer. A failure says so in place and puts the question back to resend.
- The button at the top of the window opens the usual [backend, model and effort
  picker](#backend-model-and-effort). Claude, Codex, pi and agy can answer; `local` and `agui`
  cannot. The browser remembers the choice, and the relay checks it on every question.
- Each backend answers in one call with no session. Claude and agy may search the web and nothing
  else (agy runs with its allow rules emptied and commands, files, MCP and URL execution denied);
  pi runs with `--no-tools`. Codex runs in its read-only sandbox: it changes nothing, but it can read
  files on the relay's machine to answer. A backend with an account pool uses the first
  login with headroom, without pinning it.
- **Continue in a thread** writes the exchange down as a new item and starts it with the chosen
  AI pinned to that conversation. An exchange over 4,000 characters keeps its newest part and says
  that some was omitted.
- Two questions run at a time, and each gets 90 seconds. Closing the window does not stop a question
  already asked.

Off, the button and the shortcut are gone and `/console/api/quick-ask` answers 404. The preview is
off by default and applies to the whole deployment.

### AI details: folded behind one "🤖 Auto" line

Several controls exist only because of how LLMs work: which backend, model and effort this thread
and its future children use, and the model line above the reply box. Someone using the Console to
get work done rarely changes them, so by default they fold into one line under the thread header:

`🤖 Auto: Claude · opus · high ▸`

One tap opens it (`🤖 AI settings ▴`) and every control is back exactly as before — the
manager / this thread AI, the AI for future children and the model line above the reply box.
Nothing is removed and nothing is
chosen for you: "Auto" means "as currently set", and the summary names what that is.

- **Never folded** (#1938): what the person reads rather than sets — the 🧠 context percentage on
  every row and in the header (on a phone it stays in the header row, percentage only) and the
  usage strip (every backend on a wide screen; a phone folds it on its own, see above); parent
  mode (how work is split, not an LLM detail); the `/` command hint.
- **Remembered per browser** (`localStorage`). A browser that never chose starts from the
  operator's default: `CCDB_CONSOLE_AI_DETAILS=open` starts open, as the Console did before;
  unset or `folded` starts folded. Any other value is logged and folds. The default reaches the
  page as `ui.ai_details` in `GET /console/api/me`.
- **Not a display mode**: no switch, no second layout. It is one disclosure; the page is the same
  page with a few elements hidden (ADR-0037).
- `/backend`, `/model`, `/effort` and `/compact` in the reply box work whether it is open or not.

## Post to social networks

Open **Settings → Social destinations** in the sidebar or use the gear beside **Post to social networks**
in the capture box. Check the networks you want, then set each one up:

- **One language**: keep **Original** (the default) to post the text unchanged, or choose
  **Japanese** or **English** to request a translation.
- **Two languages in one post**: for example, **English → Japanese** puts the English text
  first and the Japanese text after it in the same post. If both do not fit a network's
  limit, the agent skips that network and reports it rather than cutting the text.
- **✏️ Instructions**: anything the list does not cover, in your own words (up to 200
  characters), such as "a divider between the languages" or "English: key points only".

Choose **Save** to remember these settings on the server. Every device that opens this Console
starts from the last saved choices, and everyone who signs in to it shares them. Choices an
earlier version kept in a browser move to the server the first time that browser opens the
Console, unless choices are already saved there. If the server cannot store them, that browser keeps its own copy, says
so, and tries again the next time it loads them. The settings use
`GET/POST /console/api/defaults/social` (`{"networks": [{"name", "on", "language", "note"}]}`)
behind the usual sign-in, CSRF header and rate limit.

Attachments stay unchanged. The agent needs posting access to each network
through its existing integrations.

1. Enter the full post, including the first line, and attach any files.
2. Check **Post to social networks** for this request. If you have no saved destinations,
   the picker opens automatically.
3. Submit the request and review the original text, attachment count and destinations.
   The confirmation shows the languages, their order and your instructions for each selected
   network. You won’t see a preview of the translated text. Cancel to make changes or
   confirm to authorize publication when the task starts.

With **AI starts right away** off, the saved task still carries that authorization.
Starting it later asks the agent to publish using the destinations, languages and instructions you confirmed,
even if you have since changed your settings. Check the thread for each network’s result.
The posting checkbox clears after a successful submission.

## Focus modes: one thread, or one after another

Two modes hide everything but the conversation — the navigation, the list and the usage strip:

- **🎯 Focus** (the button in a thread's header, or `z`) shows the open thread full screen.
  Esc, ✕ Exit or leaving the thread returns to the full console.
- **🔁 Work through** (the button in the Focus view's time bar; on a phone, open
  **Filters & queue** first) runs a queue: the threads you can
  act on here and now, in Focus order, narrowed to the time bucket chosen in that bar.
  Only parent and standalone conversations enter the queue; children and grandchildren stay
  with their parent, even when that parent is absent from the board. If a queued thread
  becomes a child, it leaves the queue on the next refresh. Each one
  opens full screen with the reply box focused; the strip at the top shows where you are
  (`2 / 7`), how many are left, the AI's estimate and the next step. Sending a reply, finishing
  the thread or ⏭ Skip (`n`) opens the next one — nothing is picked from a list. A thread that
  starts needing you while the queue runs (a new question, an agent that came back after your
  reply) joins the end; once the queue is empty the window says so and opens the next thread
  that arrives on its own. Esc or ✕ Exit leaves the queue and keeps the current thread open.

Both modes are a view of the same board; they change nothing on the server.

A [goal session](goals.md#take-time-with-your-goals) opens in a quieter screen of its own. It also
hides the thread's controls and keeps other threads from chiming in that window. Esc or
**✕ Full console** leaves it, and `z` brings it back.

## Pop out: one thread in its own window

**🪟 Pop out** in a thread's header opens that thread in a separate browser window
(`/#solo/<item id>`), for example to keep it on a second monitor while the main Console moves on.

- Each thread gets its own named window; pressing 🪟 again for the same thread focuses the
  window that is already open instead of opening another. Several threads can be popped out at once.
- The popped window shows only the conversation, the reply box and the situation panel — no
  navigation, list, usage strip or secretary home — and is titled after the thread. It polls,
  streams, sends and answers decision cards like the main window.
- It stays on its thread: Esc and the list shortcuts do nothing there, and opening another thread
  from it (a family link, a thread link in a message) shows that thread in the main window, or a
  new tab once the main window is closed. Notifications ring in the main window only.
- It uses the same sign-in (the session cookie); the URL carries no query string. A popup blocker
  that refuses the window is reported with a toast.
- Phones and narrow windows do not show the button: there a window is just another tab.

## The Focus guide

A card at the top of Focus turns the ranking into advice. It is computed from data the board
already has — status, priority, deadline, lineage and the triage guesses — with no extra
model call, so it costs nothing per poll and gives the same answer twice
(`claude_discord/console/guide.py`).

- **Your next move** — the top item that fits where you are, with the reasons it ranks
  there (overdue, due within 24 h, high priority, the agent asked you, a deliverable to
  review, a step only you can do, the last turn failed), the next step and, when an agent
  stopped to hand it over, a note that answering lets the agent carry on.
- **Nothing needs you** — when no item is yours to act on now, the card says so and shows
  how much is running, waiting and awaiting a "Done?" confirmation, instead of an empty list.
- **Decide together** — two or more decisions in one family are gathered under the root
  thread, so one sitting settles them all.
- **Records the Console could not write back** (only with an [Ebi Workspace](#optional-ebi-workspace)) —
  a thread marked done in the last three days whose Workspace task with the same text is
  still open, or whose project records (`status.md` / `single-actions.md` and `log.md`)
  were last changed before the conversation ended. The board first does the ✅ writeback
  itself (checks the task, or records the conversation in `log.md` and the daily note),
  once per conversation activity, so only what that could not settle is listed. A "Done?"
  candidate is not listed: confirming it with ✅ writes it back. The stale-records check
  needs a binding a person chose; a binding guessed from the working directory is too
  loose to accuse a record of being stale.

Everything except the last part works without a Workspace; without one the board sends
`guide.drift: null` and the card leaves that section out.

The next move also considers only parent and standalone conversations, so delegated children
cannot fill its candidate slots. Family decisions still link to the parent under **Decide
together**. Open the parent to inspect a child explicitly.

## Secretary mode

The classic lists are built around agent threads. Someone running dozens of them ends up
opening every thread that waits on them and re-reading it to learn what is being asked.
The secretary is a screen built around **decisions** instead
([ADR-0024](adr/0024-add-a-secretary-mode-built-around-decisions.md)). It began as a second
display mode beside the classic lists; since
[ADR-0036](adr/0036-open-the-console-on-a-goals-dashboard.md) there is one mode and
**🗂 Secretary** is always in the menu, right after **🧭 Goals** and **Focus** — the order a day
is meant to go in: see where the goals stand, answer what waits on you, then work through Focus.
A display mode saved by an older version is forgotten.

The cards are **decision requests** written by the agent that asks, not summaries
(v1 summarised each thread's last message with the triage model, and its cards could not be
answered; see the ADR). A card has at most six lines and is meant to be answerable by someone
who has forgotten the whole matter:

```
🔴 Delete hccjp now, or export its data first?
About: the HCCJP environment of GA v2 is deleted on 11/17; that cannot be undone.
A Delete as is [recommended]: no extra work; it holds mostly automated tests.
B Export first: 30-60 minutes of work; storage costs cents a month.
Deadline: before the deletion on 11/17
[A Delete as is] [B Export first] [✏️ Another answer]   More ▾
```

- **🔴 Decide now** — cards for questions (❓) and steps only you can do (📋), ranked by
  urgency and leverage ([ADR-0041](adr/0041-rank-secretary-cards-by-urgency-and-leverage.md)):
  sign-in waits first (a request with `"unblocks": {"kind": "auth"}`), then overdue or due
  within 24 hours (`"due_at"`, else the work item's deadline), then answers that unblock at
  least an hour of agent work (`"unblocks": {"ai_minutes": 60+}`), then like Focus with your
  own threads before delegated ones. Each card shows why it is there ("🔑 sign-in wait",
  "due 12/10", "unblocks ~2h of agent work"), and the morning brief prints the same reasons.
  The first three show, the rest are one click away. A button sends the choice to the thread that asked, restating the question
  (`「<title>」への回答: <label> — <effect>`), through the same reply endpoint as the detail pane.
  **✏️ Another answer** sends words of your own the same way. **More ▾** unfolds the full
  request: what it is about, what is happening and why now, what to decide, the choices and
  their results, the recommendation and why, the material to decide with (the draft, the
  diff, the numbers, rendered as Markdown), and the deadline.
  The buttons repeat under the unfolded request, and **✏️ Another answer** there opens its box
  right below them, so an answer can be typed without scrolling back up.
- **👀 To review** — the same cards for deliverables (👀).
- **⏱️ When nobody answers a card in time** — the last block, folded; its summary line says
  what proceeds (`Off` until the owner turns something on). Unfolded, it switches the kinds of
  reversible work for which a card proceeds with its recommendation once its time passes:
  **drafts** (write drafts, notes and documents; publish or send nothing) and **read-only
  checks**. Only that fixed list can be switched here; publishing, sending, payment, deletion
  and production changes cannot. Scopes listed only in the server's scope file are shown
  read-only. `GET/POST /console/api/defaults/decision-defaults` (`{"scope", "mode":
  "on"|"off"|"default"}`) behind the usual sign-in, CSRF header and rate limit. See
  [decision-defaults.md](decision-defaults.md).
- **One-tap cards** (#1828) for what needs you but carries no request. Each quotes the first
  five lines of the agent's last message verbatim (read by the browser for the cards on
  screen, never summarised); the first three of each kind show, the rest one click away:
  - **🏁 Finished? Confirm** — completion candidates, newest first: **✓ Complete** (the
    detail pane's finish, with the usual ✅ writeback) or **Keep going** with an optional note.
    The header also offers [**🃏 Confirm one by one**](#confirming-completion-candidates-one-by-one)
    and [**🤖 Let the AI check and complete**](#letting-the-ai-check-and-complete).
  - **📭 Waiting without a request** — threads that wait on you (❓/👀/📋/⚠️) but whose agent
    wrote no request.
  - **⏸ Stopped** — top-level threads whose agent ended its turn without a marker, from the
    last 14 days, most recent first (a child's stop is its parent's to handle).
    [**🤖 Let the AI check and complete**](#letting-the-ai-check-and-complete) in the header covers every
    idle thread, not only these cards.

  The last two offer **▶ Continue** (replies "続けてください。"), **✓ Complete**, **⏬ Later**
  (moves the card to the end of its list until something new happens in the thread),
  **⏸ Hold until tomorrow** (snoozes the item until 9:00 tomorrow; a snoozed item leaves these
  cards) and **✏️ Other instruction**.
  - **🧭 Goals that need you now** — up to three goals that stopped, passed a date or miss
    something, each with its reason, one step to take and **Later**. Found by rules, without AI.
    It is the first section of [Goals](goals.md#see-what-needs-you-now)
    ([ADR-0051](adr/0051-let-goals-say-what-needs-the-person.md)).
  - **🎯 Goal tasks** groups active goals' tasks by due date. Overdue work, today,
    the next seven days and later or undated work each have a separate list.
    Open an owner's preparation thread. For a pending reply, the agent is asked to
    check status and draft a reminder. When a task's facts have moved on, **📝 Open the
    note** shows its note with the task's line marked and the AI beside it: correct the
    text yourself or say what happened. **✓ Complete** closes any of these tasks.
- **🤖 Agents at work** (one line each, no progress text) and **✅ Finished today** (a
  candidate with its own card above is not listed again). With **✅ Done hidden**, only
  candidates awaiting confirmation appear in **Finished today**. If none remain to list,
  the section disappears.
- Each card names its thread (**↗ title**), one click away.

**Where the requests come from.** An agent sends its request as the JSON body of the marker
call (`POST /api/threads/{id}/waiting`, `/review` or `/action`). That store is the only place a
request lives: the secretary home lists the requests of every family, and a family's
[situation panel](#where-things-stand) shows the same cards for its own threads under
**🙋 Needed from you**. A parent never copies a child's question. Agents are given the format
and the bar in their run context, and a small command to send them with (`ccdb-ask`, below).
**The relay accepts every request** (#1946, [docs/decision-cards.md](decision-cards.md)): a
marker call never fails for what its body says. The format is still checked by deterministic
rules (`claude_discord/decision_request.py`; no model), but a request that fails is not refused:
`claude_discord/decision_accept.py` normalizes the shapes agents send by habit (an array where text
belongs, options as strings), repairs what `decision_repair.py` repairs, fills what is missing
from what is there, cuts what is long and drops invalid optional fields. Every change comes back
in `warnings`, and the reason codes are written to the relay log as `decision request coerced`
(thread ID, never the text). Broken JSON is salvaged; a bare ❓/👀/📋 on a thread with no open
card gets a free-answer card built from the thread's name and the agent's last message, except a
bare ❓ on a thread with an active wait, which is skipped: the wait resumes the thread.

**Card types.** `choice` (one tap, up to three buttons; a button may ask for a value first:
`"input": "date"`), `multi` (check several of up to eight, then send) and `input` (one value —
text, date, time, datetime or number — with suggestion chips). Every card also has a one-line
note field sent with the tap, and **✏️ Another answer**. A tap sends what was chosen (`choice`
in the reply body); the relay writes the answer from the stored card (label, effect, value,
note) and tells the agent it is the whole instruction, so it does not ask again.

**When a card goes away** (#1438). A request is stored in `decision_requests`, one open request
per thread and `key`; a newer one with the same key replaces it. A request closes when the person
answers it on its card, when its agent closes it (`DELETE /api/threads/{id}/decisions/{key}`,
`_` for the card sent without a key, `?reason=` optional) because the matter was settled in the
chat, or when its thread is marked 🏁/✅. A reply typed in the thread and a bare marker do not directly close
cards, because a thread may ask several things at once. A card shows while its request is open,
until the thread is finished. It keeps showing while the thread is running: answering one of
several cards starts a turn, and the questions not yet answered still stand (#1503).

Each card also has **Dismiss** (消す), in both the situation panel and secretary home. It closes
only that request, preserves its history, sends no answer and does not complete the thread.
`DELETE /console/api/items/{item_id}/decisions/{request_id}` provides the same authenticated action.

When automatic triage is enabled, its existing backend also checks cards after new conversation
activity, in the background after the thread stops running. A card closes automatically only when
the model identifies a specific later human answer, withdrawal or completion report and supplies
an exact quote found in that later message. Old messages, agent drafts, unrelated chat and elapsed
deadlines alone do not close cards. An uncertain or failed check leaves the card for the person or
agent to dismiss. Checks are cached until the conversation or open requests change; board polling
does not make model calls.

**Trial metrics.** To compare the modes over a week, the Console records which threads you
open (in either mode) and which answers came from a card, with how long the question had
waited. It records metadata only, never text. The table is `console_secretary_events`,
and rows older than 180 days are dropped. `GET /console/api/secretary/stats?days=7` returns
per-day threads opened, opened per mode, card answers and the median wait before a card
answer.

## Canvas mode (retired)

A third display mode, canvas mode (画面秘書), let one resident secretary agent lay out the
screen with widgets (ADR-0025). It was tried and rejected on 2026-11-23 and has been removed:
its screen, widgets, focus session, screen AI bar, change watcher and `/api/canvas/*`,
`/api/secretary/{digest,notes,deliver}` and `/console/api/canvas/*` routes are gone. A browser
that still has it saved opens on the goals dashboard. Its tables (`canvas_widgets`, `canvas_notes`,
`canvas_changes`, `canvas_turns`) are left in the database untouched and unread; the night
settings and the night shift keep their values in `canvas_state` (see
`docs/night-and-morning.md`). The secretary's old conversation stays an ordinary Console
conversation.

## Automatic triage

Nobody fills in priority and due date for every thread, so the console asks a fast model
to: the cheapest model of the backend chosen with `/backend` — Haiku on Claude, the cheapest
"fast and affordable" model in Codex's own catalog on Codex (falling back to whichever CLI is
installed). The choice is made per call, so switching the backend switches triage too. A background pass every minute picks up to six open items with new
activity, gives the model the title and the latest human and agent messages, and stores its
answer: a priority (P0–P3), a deadline if the conversation names one, the reason, your next
step, whether you can take that step now or must wait (and for what, and until when), and
whether it can only be done in one place or on one device, and how many minutes your part of
the next step takes before you can hand the turn back to the agent. The model is shown the place labels
already in use so it reuses them. Each call is one-shot and tool-less: `claude -p` with tools, hooks
and settings off, or `codex exec` ephemeral and read-only without the user's config or rules,
both in a scratch directory and without relay or console credentials in their environment.

A guess never overrides a person:

- A priority, due date or place you set wins. Setting one from the console pins it, so later
  guesses leave it alone (clearing a place means "anywhere", not "guess again"). A priority other than P2 that existed before triage counts as yours.
- A filled-in value is drawn outlined (priority) or in italics (due date), and the detail
  drawer shows the model's full guess under "🤖 AI guess", including fields you overrode.
- Whether you can act now is yours to correct too. The **⏳ Waiting / ▶ Can do now** button in
  the detail header shows what Focus believes (dashed while it is the model's guess) and flips
  it with one click; a row under "⏳ Waiting" has its own **▶ Can do now**, and the drawer has
  **🤖 Back to the AI's call**. Unlike a priority, readiness belongs to the moment: on a thread
  your call holds until the conversation moves again (a reply, a finished turn), then the
  model's fresh guess takes over, so a stale "can do now" never hides a wait that came later.
  Written-down work keeps it until you clear it. API: `PATCH /console/api/items/{id}` with
  `readiness: "now" | "waiting" | null`; the board reports `readiness`, `readiness_by: "you"`
  and the resulting `actionable`.

The estimate is shown on Focus rows as ⚡ quick (up to 3 minutes: a yes/no, a choice), ⏱ short
(up to 20: read a draft, check a result) or 🧘 deep (testing on a machine, a long review, a task
outside the chat). The "Your time" bar above the Focus list narrows the list to one of them —
"only the quick ones now" — and its 🔁 Work through button runs that bucket as a queue (see
[Focus modes](#focus-modes-one-thread-or-one-after-another)). The board reports the minutes as
`ai.minutes` and the bucket as `effort` (`quick` / `short` / `deep`, absent until triaged).

| Variable | Default | Meaning |
|---|---|---|
| `CCDB_CONSOLE_TRIAGE` | `1` | `0` turns automatic triage off |
| `CCDB_CONSOLE_TRIAGE_MODEL` | `haiku` | Model for Claude triage, passed to `claude --model` |
| `CCDB_CONSOLE_TRIAGE_CODEX_MODEL` | *(cheapest in the catalog)* | Model for Codex triage, passed to `codex exec -m` |
| `CCDB_CONSOLE_TRIAGE_COMMAND` | `claude` | The Claude CLI |
| `CCDB_CODEX_COMMAND` | `codex` | The Codex CLI. Triage stays off only when neither CLI is on `PATH` |

Each triage is one model call, billed like any other `claude -p` call on that machine.
On Windows a Claude CLI installed by npm (`claude.cmd`) is started as `node` + its script, or as
the program its wrapper names, never through `cmd.exe`; a wrapper that cannot be resolved that
way leaves triage idle and logs why.

### Video ideas

The same call also answers one more question: would this conversation make a video for the
person's own tech channel? Yes means a change, retirement or outage of a product viewers use, a
fact newly found by testing, or an operation worth demonstrating. The prompt rules out anything
whose substance is confidential (a specific employer's or customer's work, internal systems,
prices, anything personal, family or health) and says "when in doubt, no". With a yes the model
writes a working title and two to four talking points taken from the conversation; a yes without
a title counts as no. There is no extra model call; the prompt change re-triages each open item
once, a few per minute, as any prompt change does.

A yes shows as the `video-idea` tag, which the menu lists under ＃ Tags as **🎬 動画撮影ネタ**
(🎬 Video ideas in English). Opening it lists each idea with its working title and numbered
points under the row, so the list reads as a shot list; tapping a row opens the source thread.
The detail drawer shows the same notes under "🎬 Recording notes" from any list.

The tag follows the same rule as every other guess:

- A tag you add yourself (`video-idea` in the drawer's tags) always shows; the model's notes
  come with it when it has any.
- The model's tag is dashed on the row. Remove it in the drawer and it is pinned off: the model
  never puts it back on that item, even after new activity.
- Like the rest of triage it runs on open items with new activity, so a thread finished before
  it was ever triaged carries no guess.

The board reports the tag in `tags`, `tags_by_ai: ["video-idea"]` when the model set it, and
`video_idea: {title, points, tag_by: "ai" | "you"}` when there are notes.

## Reading a thread

Messages are rendered as Markdown (Discord flavour: headings, lists, tables, code blocks, quotes,
links, spoilers). The renderer builds DOM nodes and never parses HTML, so a message can format
itself but cannot inject markup.

A link to a Console conversation (`/#focus/t1234`, or this Console's full URL) becomes a chip: the
status icon, the conversation's current title and its status, repainted on every board refresh.
The title replaces the link text, which stays as the tooltip and comes back if the conversation
leaves the board. A conversation the board does not list stays a plain link, and code spans and
code blocks never turn into links.

Each message carries a `kind`:

| Kind | What it is | Shown |
|---|---|---|
| `human` | What a person wrote in the chat (console replies are posted by the bot, so they show as `agent` with their footer) | Always |
| `agent` | Answers, questions, errors and files from the agent | Always |
| `activity` | The relay's own bookkeeping: tool calls, thinking, session start/finish embeds, `-#` status notes, the usage footer, completion pings, rename notices and automatic continuation prompts. A console conversation records one `-#` line per finished tool call | Only with the "⚙ Activity" button in the detail header |

Scheduled reminders and API notifications using the standard notification color appear in the
normal conversation view, including cards delivered before the console was updated. A scheduled
notification posts a reminder; it does not by itself start an agent turn.

### Attaching files

Paste a file, drop it on the reply box, or pick it with 📎 next to Send — up to 10 per reply.
Each uploads at once (`POST /console/api/uploads`, the raw body, `X-Filename` the
percent-encoded name) and waits above the box: images as thumbnails, other files as a named chip.
Past four files the row folds to the first three and a **+N** button that shows the rest; the
row scrolls past a fixed height either way, so Send stays on screen.
Images (PNG, JPEG, GIF, WebP) are checked by their bytes and capped at 10 MB; any other file is
kept as it came under a bare, sanitised version of its name, up to 50 MB. The reply names the
uploads (`files`), and the agent receives each one by local path. Uploads are served back only
as downloads (`application/octet-stream`, `Content-Disposition: attachment`).

The box for writing down new work takes attachments the same way; they travel in the item's
note (`POST /console/api/items` with `files`), so an agent started from it gets the paths.

Replies and new work longer than 4,000 characters automatically upload the full text as
`message.txt`. The agent receives a short instruction to read that file, and the conversation
keeps a downloadable link. Text is never truncated. This happens before sending JSON, so large
pastes also avoid the JSON request size limit. The generated file uses one attachment slot and
the same 50 MB file limit; a failed upload keeps the text in the input box for retry.

### Previewing files

Files an agent delivers and files attached in chat threads open in place with 👁 Preview
instead of downloading, when they are text: Markdown is rendered (by the console's DOM-building
renderer, never as HTML), HTML is rendered in an iframe with an empty `sandbox` (no scripts,
forms, popups or same-origin access), CSV/TSV shows as a table, JSON pretty-printed, and other
text (logs, code, YAML, …) as wrapped monospace. Source and Download are always one click away;
a file over 2 MB shows its first 2 MB. Chat attachments are read from Discord's CDN, which the
CSP allows for `connect-src` (read-only, CORS `*`).

The open thread reloads with the board while a turn is running. Background refreshes keep
the list anchored to the row you are reading; they do not scroll back to the selected thread.

In Recent, "activity" means the thread's last message (or, for work you wrote down, its last
edit). Changing priority or snooze does not move an item. Recent uses the items the board
already loaded, including open threads and the newest 50 archived threads per channel.

On screens 900 pixels wide or narrower, Recent initially shows up to 40 items. Tap **Show more**
to reveal the next 40. The button shows how many items remain. Filtering searches the full
loaded list, and keyboard navigation reveals more items as you move past the last visible row.
The [Kanban layout](#kanban-layout-development-preview) shows every matching item at once.

Within the other views items sort by priority (P0 first), then overdue, then due date, then whoever has
waited longest.

Status is derived from what ccdb already knows: the outcome marker on the thread title, running
turns, the slot queue and the spawn lineage. Agents do not have to do anything new. What the
console stores itself (`work_items` in the session database) is only what nothing else knows:
priority, due date, snooze, project, a parent override, a title override, and captures.

### Buttons

A bot cannot click a Discord button, so the console does not read Discord's components. Flows
that wait on a button also register the same answer in an in-process registry
(`claude_discord/message_actions.py`), and the console shows those as buttons under the message:

- restart / upgrade approval (`✅ Approve`, also offered on every "still waiting" reminder)
- choice prompts: tool permission, plan approval and other single-choice questions
- AskUserQuestion with a single answer

Multi-select questions and "Other" free text are still answered by replying. Whichever side
answers first wins; the buttons disappear on both. Registrations live in memory, so after a
restart there is nothing to press — exactly as nothing is waiting any more.

## Backend usage strip

A strip across the top of every screen shows how much each backend has left: per rate-limit
window (5-hour, weekly, …) a bar, the percentage used and the time until it resets. A backend
that is nearly used up (a window at 80% or more) turns yellow with a ⚠️; red is kept for a backend
that cannot take work now (a window at 100%, or refused until a set time). A backend that is at its
limit shows **⛔ back HH:MM** with the time remaining.

On a phone the strip folds to the default backend (the one new conversations start with): a
**+N ▾** button on the same row shows the others, **▴** folds them again. A wide screen always shows
every backend; the thread view's AI details line does not fold the strip (#1938). Sign-in chips stay
visible while folded, and so does any other backend that is nearly used up (a window at
80% or more) or at its limit: it stays out, outlined in yellow or red, until it recovers, and the
**+N** counts only the backends still folded away. Every page load starts folded.

With the [compact phone header](#compact-phone-header-development-preview) on, a phone hides the
whole strip, sign-in chips included, behind the list header's **📊** icon instead.

- **Claude**: the windows the CLI reports after every turn. A window whose reset time has passed
  reads as reset until the next turn refreshes it.
- **Codex**: read through the read-only `codex app-server` probe, cached for two minutes. After
  that the last answer, if at most 30 minutes old, is shown while a new one is fetched. Shown
  when `CCDB_CODEX_COMMAND` is set. Available rate-limit reset credits are shown too.
- **Antigravity**: weekly subscription usage read from `agy usage --json`, cached like Codex.
  Shown when the CLI is signed in on the host (`~/.gemini/antigravity-cli/antigravity-oauth-token`).
  `CCDB_AGY_COMMAND` selects the executable (default `agy`); `CCDB_CONSOLE_AGY_USAGE=0` hides the row.
- **Account pools** (`CCDB_ACCOUNT_POOLS_FILE`): one entry per profile, using the router's own
  view of whether the profile is blocked.

### Signing the CLIs in

A relay in a container has no terminal, so a new conversation there fails with
`Not logged in`. When Claude Code or Codex is not signed in, the strip shows a red
**Claude — not signed in · 🔑 Sign in** chip. The button runs the CLI's own sign-in on the relay
host and shows what you need in a dialog:

- **Codex**: `codex login --device-auth`. Open the link, enter the one-time code shown in the
  dialog; the dialog turns to ✅ by itself once the CLI reports success.
- **Claude Code**: `claude auth login --claudeai` (the subscription, not API billing). Open the
  link, sign in, and paste the code the page shows into the dialog.

The relay never reads, stores or forwards the credential: the CLI writes its own home exactly as
it does in a terminal, in the same environment the agent runs with (`CCDB_CLI_ENV_FILE` is
applied, so a moved `CLAUDE_CONFIG_DIR` is honoured). Only links on the vendors' sign-in hosts are
shown. One sign-in per CLI runs at a time and is stopped after 15 minutes, when the code expires.
Sign-in state comes from `claude auth status` / `codex login status`, cached for a minute. In a
container, keep that home on persistent storage or the sign-in is lost on restart. Account pool
profiles have their own homes and are not covered. `CCDB_CONSOLE_CLI_LOGIN=0` turns it off.


### Backend, model and effort

The "🤖 backend · model · effort" line above the reply box opens a picker for that conversation:
backend (Claude, Codex, local, AG-UI, pi, Antigravity), the models of the chosen backend (or a
typed one) and effort levels. The line, the manager / this thread AI button and the folded summary
always show the same setting, whether a picker or a slash command changed it. Each choice applies
from the next turn; picking a backend redraws its own models and levels. The nav's "🤖 Default: …" opens the same picker for the setting new conversations start
with (`GET /console/api/defaults`, `POST /console/api/defaults` with
`{name: backend|model|effort|connection, arg}`), validated like `/backend`, `/model` and `/effort`. A conversation's own choice wins over
the default.

#### Connection: where it runs, and who pays

"Claude" or "Codex" alone does not say what a turn costs, so the picker has a **connection** row
and every summary line names it — `Codex · ☁️ Foundry · gpt-5.4-mini · medium`,
`Claude · 💳 Subscription · opus`. The transcript names it under each answer too.

Connections are discovered, nothing to configure:

| Backend | 💳 Subscription | Other routes |
|---|---|---|
| Claude | always offered (the `claude auth login` sign-in) | the provider the CLI's environment selects — `CLAUDE_CODE_USE_FOUNDRY`, Bedrock, Vertex, `ANTHROPIC_BASE_URL` or an API key (`CCDB_CLI_ENV_FILE` included) |
| Codex | always offered (ChatGPT sign-in, the built-in `openai` provider) | every `[model_providers.<id>]` in `$CODEX_HOME/config.toml`; an Azure host is shown as ☁️ Foundry |

Until something is chosen, the deployment's own route is used (the environment for Claude,
`model_provider` for Codex), so nothing changes for a relay that never picks one. Choosing the
subscription drops the provider variables from Claude's environment; choosing another Codex route
overrides `model_provider` for that run. No credential is read or moved. A subscription that is not
signed in shows **🔑 not signed in** on its chip and opens the sign-in dialog when picked. For a
Codex provider route the model list is the model its `config.toml` names (the discovered catalog is
the ChatGPT one). The usage strip's 💳 marks subscription windows: Foundry and API usage is not
counted there. The choice applies in Discord, Teams and scheduled tasks too; `/connection <id>`
sets it from the reply box.

### Running work

**Settings** in the menu shows "Running 2 / limit 4 · 1 queued". − / + change the limit (1–32) at once: raising
it starts waiting runs, lowering it lets running ones finish first. A limit changed here is kept
across restarts (`POST /console/api/slots` with `max`; stored in the settings table and applied
on start).

Each thread carries one-click controls for its state, on its row and in the detail header:

| State | Controls |
|---|---|
| Running | ⏸ Pause — stop this turn and mark the thread paused; ■ Stop — stop this turn |
| Paused | ▶ Resume — ask the agent to carry on from where it stopped, and clear the mark |
| Waiting for a slot | ⏫ First — start before the others waiting; ⏬ Later — let them go first |

When a merged change needs a restart, a "🔄 Update waiting" box appears under the running count.
It says when the restart will happen (once nobody has used the bot for a while; see
[session-queue.md](session-queue.md#reserved-restart)) and offers two buttons: **Restart now**
(as soon as the running turns finish) and **In 1 hour** (postpone). `GET /console/api/restart`
returns the reservation with its recent events (reserved, joined, held, released because someone
was using the bot, postponed, restarting); `POST /console/api/restart/now` and
`POST /console/api/restart/later` (`minutes`, default 60) answer it. Pressing them does not count
as using the bot. The board carries the same state as `restart`.

Stop and Pause work for chat threads and console conversations alike: every run registers an
interrupt with the slot it holds (`POST /console/api/items/{id}/stop`, `/pause`, `/resume`,
`/queue` with `action: first|later`). The pause mark is stored on the item (`paused_at`).

When a Console reply takes its turn, the live view shows what it is preparing. You can
press **Stop** or send an interrupting relay even before the agent responds. If the backend
has sent no event after five minutes of startup, the conversation records the stage that
timed out and lets the next reply run. Time queued behind an earlier reply, for a free session
slot or for a reserved restart does not count.

📌 in the detail header (or `p`) pins a thread as what you are working on now. Pinned threads
open every list but Done and Recent under a highlighted "📌 Working on now" strip, and
bring their family with them rather than duplicating it in the tree. In Focus, the "Next move"
guide stays above the pinned strip, so the recommended next action is always first. The pin is stored with the item
(`PATCH /console/api/items/{id}` with `pinned: true|false`), so every device sees it.
Use ↑ / ↓ to move a pin one place, or ⇈ / ⇊ to move straight to the top / bottom of the
visible pinned list (touch and keyboard work too).
Order is saved on the server and survives reloads, polling and switching devices. A family
moves together. Filtered moves use the visible neighbor without removing hidden pins; a new
or re-pinned item appears first. Moving a pin does not change its activity time or priority.
`POST /console/api/items/{id}/pin-order` accepts `target_id` and `placement: before|after`;
both items must still be pinned. The move is atomic and uses the current server order.
Recent ignores pin positions and family regrouping: matching items appear strictly by
activity time, with day headings. Pins keep their visual mark but have no reorder controls there.
Ticking "📌 Pin" next to the capture box pins the request you are writing as it is added
(`POST /console/api/items` with `pinned: true`); the tick applies to that one request only, and the
pin stays when the request is handed to an agent.

Press `h` or use the list header toggle to hide finished items, including in Recent and
the tree. The browser remembers your choice. The Done list and searches or saved views
that explicitly request finished items (for example, `is:done` or `status:done`) temporarily
override it. The toggle reads **✅ Showing done** and both the toggle and `h` are disabled
until you leave that list or clear the explicit filter.

`j`/`k` move, `Enter` opens, `Esc` closes, `e` done, `1`–`4` priority P0–P3, `s` snooze until
tomorrow 09:00, `c` write down work (the first line is the title, further lines become a note; `Ctrl+Enter` adds it — in every text box `Enter` is a newline and `Ctrl+Enter` sends), `r` reply, `/` filter, `h` hide/show done, `p` pin, `g` then `f`/`i`/`c`/`a`/`u`/`t`/`w`/`d` switches
view, `?` help. Clearing **Single-key shortcuts** under **Settings** in the menu turns off the letter, number, `/`
and `?` keys (see [Views](#views)). URLs carry the view and the open item (`/#me/t1234`), so a
link can point at a single item.

## Schedules

**🗓 Schedules** lists what runs by itself: what is next, every schedule, and the results of all of
them with a link to each conversation. Create, edit, pause, resume, run once or delete work for the
AI there. Your own commands ([private jobs](private-jobs.md)) are in the same list. A number in the menu
counts failures nobody has checked. See [Schedules](schedules.md), and
[Keep schedules running](always-on.md) for what happens while the computer is off.

## Automation AI

Open **🗓 Schedules → ⚙️ AI for external jobs, and check details**. Under **Built-in schedules**, try **Goal consistency check**
once, inspect **Run history** and optionally enable the daily schedule. See
[registering trusted jobs](routines.md) and [optional Workspace delivery](workspace-delivery.md).

The separate AI settings list jobs from an external scheduler and let you choose,
per job, the AI it runs on — separately from the default you chat with (ADR-0027):

- **Use the default** — the row "Jobs without their own choice" decides.
- **Follow the master** — whatever the global default is when the job runs.
- **Codex / Claude**, with an optional model (empty: that backend's default) and effort.

Each row also shows the AI the job's last spawn actually ran on. **Save** replaces the whole
policy; an invalid row refuses the save and is named in the error. Until the first save the
dialog says so: the scheduler then keeps using its own fallback file.

The job list comes from `CCDB_AUTOMATION_JOBS_URL` — a JSON array (or `{"jobs": [...]}`) of
`{id|job_id, name, group, enabled, schedules|active_schedules, ai_routes, last_ai,
last_run_at}`, and optionally
[the next run and results](schedules.md#show-the-jobs-of-your-own-scheduler). `last_ai` is shown when the relay has no record of the job's last spawn. A job whose
`ai_routes` are all `direct` is flagged: its script calls an AI itself, so the choice has no
effect yet. Without it, or
when the scheduler is down, the dialog shows only the jobs already named in the policy. See
[backends](backends.md#automation-ai-policy) for the API.

## Enable it

The console is off unless `CCDB_CONSOLE_PORT` is set. It **never runs unauthenticated**: by
default you sign in with a passkey, and nothing else has to be configured.

```dotenv
CCDB_CONSOLE_PORT=8100
# CCDB_CONSOLE_HOST=127.0.0.1           # default; keep it on loopback behind a tunnel
```

Install the extra and restart ccdb. In a clone, run `uv sync --extra console`. In your own project, run:

```bash
uv add "claude-code-discord-bridge[console] @ git+https://github.com/ebibibi/ebi-agent-chat-relay.git"
```

### Sign in with a passkey (default)

A passkey is the device you hold plus your fingerprint, face or PIN, checked in one gesture.
It cannot be phished, and it needs no account with anyone.

1. Start ccdb. While no passkey is registered, the log shows a line like
   `Ebi AI Console setup code: K7QPM-3XW9D` (single use, valid 15 minutes).
2. Open the console and enter the code. The browser creates a passkey and you are signed in.
3. To add a phone or another computer, open **🔑 Passkeys → Add a device** on a signed-in
   device. Enter the code it shows on the new device.

Code expired? Press **Write a new setup code to the log** on the sign-in screen. Lost every
passkey? Start ccdb with `CCDB_CONSOLE_ENROLL=1` once and use the code it logs.

Passkeys need a secure origin: `https://…`, or `http://localhost`. Browsers refuse IP addresses,
so open `http://localhost:8100`, not `http://127.0.0.1:8100`. A passkey belongs to one host name.

| Setting | Default | Meaning |
|---|---|---|
| `CCDB_CONSOLE_PASSKEYS` | `1` | `0` turns passkeys off (then Access or a token is required) |
| `CCDB_CONSOLE_ORIGIN` | *(from the request)* | Comma-separated origins the console may be used from, e.g. `https://console.example.com`. Set it when a proxy rewrites `Host` |
| `CCDB_CONSOLE_SESSION_DAYS` | `30` | How long a sign-in lasts |
| `CCDB_CONSOLE_ENROLL` | — | `1` logs a new setup code on start, even when passkeys exist |
| `CCDB_CONSOLE_OIDC_ADDS_PASSKEYS` | — | `1` lets an OIDC session invite new passkey devices (not remove them) |

Sessions are `HttpOnly`, `SameSite=Strict` cookies, and only their hash is stored. Removing a
passkey signs out every session it opened. Only a passkey session (or the token) can add, list or remove
passkeys. Someone let in by Cloudflare Access or an identity provider cannot give themselves a
passkey that would outlive their place on the allowlist.

### Reach it from your phone

The console listens on loopback. Put something that terminates HTTPS in front of it:

**Tailscale** (private to your tailnet):

```bash
tailscale serve --bg --https=8443 http://127.0.0.1:8100
# open https://<machine>.<tailnet>.ts.net:8443
```

**Cloudflare Tunnel** (on the internet):

```bash
cloudflared tunnel create relay-console
cloudflared tunnel route dns relay-console console.example.com
# config.yml
#   ingress:
#     - hostname: console.example.com
#       service: http://127.0.0.1:8100
#     - service: http_status:404
```

Passkeys alone are enough to put the console on the internet. You can add Cloudflare Access in
front as well (below).

### Optional: push notifications to your phone (Web Push)

With the Console closed, a phone hears nothing from the in-page chime. Web Push fills that gap
for the moments that need you, and only those:

- a new decision request (a card);
- a thread entering ❓ waiting, 👀 review, 📋 action or ⚠️ error;
- an agent's explicit alert (`POST /api/threads/{id}/push`, below);
- a failed [built-in routine](routines.md);
- a failed [private job](private-jobs.md#when-a-job-fails), each success too of one with
  `notify_on = "all"`, and `ccdb jobs serve` going silent.

An ordinary finished turn is **not** pushed. Inside your quiet hours
([night-and-morning.md](night-and-morning.md)) only your urgent conditions and alerts sent with
`"urgent": true` are pushed. A message carries the thread's title and its state; tapping it opens
the thread. One about a private job has the job's name and status, and opens **🗓 Schedules**.
Push is off unless the deployment has a VAPID key, and then still opt-in per device.
Which frontends you run (`CCDB_FRONTENDS`) and Discord's own mentions are unaffected.

**1. Give the relay a VAPID key** (once per deployment; keep the file out of any repository):

```bash
uv run python -m claude_discord.console.push keygen ~/.config/ccdb/vapid.pem
# .env
CCDB_VAPID_PRIVATE_KEY_FILE=~/.config/ccdb/vapid.pem
CCDB_VAPID_SUBJECT=https://console.example.com   # or mailto:you@example.com
```

Restart the relay. The log says `Ebi AI Console: Web Push on`. Apple rejects a subject it
cannot read as a real contact (`mailto:…@localhost`), so set `CCDB_VAPID_SUBJECT` to the
Console's own HTTPS address or a real mailbox. Replacing the key invalidates every subscribed
device; each turns push on again.

**2. Turn it on, on each device.** Open the Console over HTTPS (see above) and tap
**📱 Push to this device** under **Settings** in the menu. The browser asks for permission once; a test
notification arrives at once. Tap it again to stop.

- **Android (Chrome, Edge, Firefox):** works from the browser tab. For the most reliable delivery,
  also *Add to Home screen* and allow notifications for the app in Android's settings.
- **iPhone / iPad (iOS 16.4 or later):** Safari only delivers Web Push to a home-screen app.
  Open the Console in Safari → Share → **Add to Home Screen**, open it from the new icon, then tap
  **📱 Push to this device**. The switch in a plain Safari tab explains this instead of
  subscribing. Allow notifications for the app under Settings → Notifications.
- **Desktop browsers** work too; while the Console is open, the in-page toast and the push
  replace each other (same tag) rather than doubling up.

Next to it, **✔️ Also on finished turns** chooses whether an ordinary finished turn still chimes
in an open Console (on by default, as before). What needs you always chimes.

**An agent's alert.** Board changes are pushed by themselves; this is for the rare moment an agent
knows something matters more than its status shows:

```bash
curl -s -X POST "$CCDB_API_URL/api/threads/$THREAD_ID/push" -H "Content-Type: application/json" \
  -d '{"text": "Production deploy failed", "urgent": true}'
```

`text` is at most 120 characters (it is shown on the lock screen: no secrets). `urgent: true`
rings through quiet hours. One alert per thread per 30 seconds. Without Web Push configured the
call answers 503.

### Optional: sign in with Google, Entra ID or any OpenID Connect provider

The console can send you to your identity provider and back, with no Cloudflare in front.
Register a **web** client with the provider and use this redirect URI:
`<your origin>/console/api/auth/oidc/callback`.

When `CCDB_CONSOLE_ORIGIN` lists several origins (say a tailnet name and a public proxy), the
browser comes back to the origin it started the sign-in from, so register the callback of
**every** listed origin. A request whose `Host` is not listed (a proxy that rewrites it) uses the
first origin, as before.

```dotenv
CCDB_CONSOLE_ORIGIN=https://console.example.com      # required: the redirect URI is built from it
CCDB_CONSOLE_OIDC_ISSUER=https://accounts.google.com
CCDB_CONSOLE_OIDC_CLIENT_ID=1234-abc.apps.googleusercontent.com
CCDB_CONSOLE_OIDC_CLIENT_SECRET=...
CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com           # required: who may come in
# CCDB_CONSOLE_OIDC_NAME=Google                       # button label (guessed for Google/Microsoft)
```

| Provider | Issuer | Where to create the client |
|---|---|---|
| Google | `https://accounts.google.com` | Google Cloud console → APIs & Services → Credentials → OAuth client ID → *Web application* |
| Microsoft Entra ID | `https://login.microsoftonline.com/<tenant-id>/v2.0` | Entra admin center → App registrations → *Web* platform, plus a client secret. Add the optional ID-token claim `email` |
| Okta, Auth0, Keycloak, … | the issuer shown in the provider's discovery document (copy it exactly, including any trailing `/`) | the provider's admin console |

The sign-in screen then shows **Sign in with Google** (or your label) next to the passkey
button. Set `CCDB_CONSOLE_PASSKEYS=0` if you want the provider to be the only way in.
To turn token sign-in off, leave `CCDB_CONSOLE_TOKEN` unset: the token form disappears and
every `Authorization: Bearer` request is refused, including any token a browser kept. OIDC
then counts as the other way in, so the last passkey can be removed.

What is checked: the authorization code flow with PKCE; `state` bound to the browser by a
short-lived cookie (a sign-in started elsewhere cannot be completed in your browser); the ID
token's signature against the issuer's published keys, its issuer, audience (and `azp` when
there are several), expiry and `nonce`; and the email against the allowlist. The provider must
also say `email_verified: true`. An email claim alone proves nothing, because on some providers
a user can set it to any address. Entra ID does not send that claim. For a **single-tenant**
Entra ID, where your admins control every address, you can waive it with
`CCDB_CONSOLE_OIDC_TRUST_UNVERIFIED_EMAIL=1`. Never waive it for a provider where users choose
their own email.

Taking an email off the allowlist, or switching to another issuer, ends its sessions at once.
A Google or Entra ID session cannot add or remove passkeys; sign in with a passkey for that.
If your provider will not admit a device (for example, Entra ID Conditional Access requires a
device enrolled in Intune) and you have no passkey session at hand, set
`CCDB_CONSOLE_OIDC_ADDS_PASSKEYS=1`: an OIDC session can then **add** a device under
**🔑 Passkeys → Add a device** and list passkeys, but still not remove them. A passkey added
this way keeps working after its email leaves the allowlist, so remove it from a passkey session
when that person's access ends. Whether you are asked for a second
factor is the provider's policy: turn on 2-step verification or passkeys for the accounts on the
allowlist.

### Optional: Cloudflare Access (Google, GitHub, Entra ID, one-time PIN, …)

Access signs in at Cloudflare's edge before a request reaches your machine. Any identity
provider Access supports works, Google included. Add a self-hosted Access application for
`console.example.com` with a policy for your email, then:

```dotenv
CCDB_CONSOLE_ACCESS_TEAM_DOMAIN=myteam.cloudflareaccess.com
CCDB_CONSOLE_ACCESS_AUD=<the Access application's AUD tag>
CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com
```

The Access JWT's signature is checked against the team's published keys, along with its
audience, issuer, expiry and the email allowlist. The allowlist is required even though the
Access policy already restricts who gets in: if someone edits the policy by mistake, the console
still stays closed. Multi-factor sign-in then depends on the identity provider (turn on 2-step
verification or passkeys on that account).

### Behind a proxy on a public origin: require its assertion

If the origin admits the proxy's IP ranges, remember that those ranges are shared with the proxy's
other customers. `CCDB_FRONT_DOOR` makes the Console verify the proxy's signed assertion
(Cloudflare Access, Google Cloud IAP or any JWKS-signed JWT) on every request before anything else,
in addition to the sign-in above. See [front-door.md](front-door.md).

### Every press answers at once

A press shows its reaction locally, before anything reaches the server (`static/press.js`):

- a ring appears where the press landed;
- while a request the press started is open, a line at the top names the button. It says so when
  the answer takes more than 6 seconds. A failure names what did not go through and why, and stays
  for 15 seconds or until dismissed;
- title, priority, due date, project, tags, snooze, readiness, place and pin show the new value at
  once and return to the server's value if it is refused (`static/localchange.js`).

A browser fires no click when the pressed button was replaced before the release. Answers to GET
requests therefore wait until the press is over (5 seconds at most), so a poll can no longer
swallow a click. Module code gets the request line and the held answers by using `api()`; pass
`quiet: true` for a write the person did not ask for, and call `ConsolePress.released()` before a
timer redraws buttons. Showing a changed field at once is not part of `api()`: change an item's
fields through `patch()` in `static/app.js` to get that and the return to the server's value.

### Behind an authenticating reverse proxy: expired sign-ins recover by themselves

An identity-aware reverse proxy in front of the Console (Cloudflare Access, Entra application
proxy with pre-authentication, oauth2-proxy, …) keeps its own session cookie, and that cookie
expires on the proxy's schedule — for Entra application proxy when the access token expires,
about an hour by default. From then on the proxy answers every request with a redirect to the
identity provider on another origin. `fetch()` follows it, the provider sends no CORS headers,
and the request fails in the browser as `TypeError: Failed to fetch` before it reaches ccdb.
Only a full page load can follow the redirect (the provider's own session usually signs the
browser back in without a prompt), which is why pressing F5 used to fix it.

The Console now tells that apart from a lost network (`static/net.js`, which every request
goes through): after a failed request it sends one same-origin probe with
`redirect: "manual"`. A proxy redirects the probe again (`opaqueredirect`); a dead network
fails it again. A followed redirect that ends in HTML for an API call counts as a sign-in too,
for proxies whose sign-in page is on the same origin. Nothing here is specific to one proxy.

The web app manifest is linked with `crossorigin="use-credentials"`: browsers otherwise request
it without cookies, and the proxy would redirect it even while the person is signed in.

When the proxy wants a new sign-in:

- A one-line banner says so, with a **Reconnect** button.
- As soon as nobody has typed for 10 seconds, the page reloads by itself. Before it does, it
  saves what was typed (every text box that was edited, and the unsent reply of every item)
  and the open view (`#…`) to `sessionStorage`, and puts them back after the page loads again,
  even when the provider asked for an interactive sign-in in between.
- While a module holds unsaved work a reload would lose (an open note with unsaved changes),
  it never reloads by itself. **Reconnect** signs in again in a small window instead; the
  proxy sends that window back to `static/reauth.html`, which tells the Console tab and
  closes. The page stays exactly as it was. If popups are blocked, Reconnect saves and reloads.
- At most 3 automatic reloads in 10 minutes, at least 30 seconds apart. After that the banner
  says automatic reconnect stopped and only the button remains, so a sign-in that keeps
  failing cannot loop.

A real network failure shows "Can't reach the Console — check the network connection" (in
Japanese when the Console is) instead of `Failed to fetch`, and the next poll retries by itself.
The Console has no WebSocket or EventSource connection; everything is polled through the same
path. Module code calls `window.ConsoleNet.fetch` instead of `fetch`; state outside a text box
is kept across the reload with `ConsoleNet.keep(key, save, restore)`, and unsaved work that
must block an automatic reload is reported with `ConsoleNet.busy(check)`.

### Optional: a bearer token for scripts

```dotenv
CCDB_CONSOLE_TOKEN=...   # 32+ characters
```

For a terminal UI or a script: `Authorization: Bearer <token>`. It is one shared secret, not
multi-factor, so leave it unset unless something needs it. With a token set, the sign-in screen
also offers **Use a token instead**.

The relay removes this variable from the environment of the agents it starts, so a command an
agent runs cannot read the token from there. Run scripts that need it outside a conversation.

### Test menu navigation with local data

Run `node --test tests/console_menu.browser.cjs` with Node 22+, Playwright and Chromium.
By default it uses one fictional conversation. On a trusted checkout you can set
`CONSOLE_MENU_LIVE` for this command only to exercise the same UI with local data.

- `shared` uses a single list approved in the signed-in Console. In the thread's
  details choose **Share list with AI once**, check the destination and confirm.
  Ask that thread to run `CONSOLE_MENU_LIVE=shared node --test tests/console_menu.browser.cjs`
  within five minutes. It reports the visible row count and synchronous Recent render
  time in Chromium, not network latency or the speed of your phone.
  The relay shares the whole board scope (including other threads, even if a filter
  hides them), limited to titles, IDs, parent links, timestamps, status, priority
  and pin positions. Messages, notes, attachments and credentials are excluded.
  Sharing does not send a prompt. A new grant replaces the previous snapshot.
  The in-memory copy expires on restart, timeout or first retrieval, even if the
  test fails. Retrieval cannot erase copies already made by the recipient.
  Only a signed-in user can grant access, not a static bearer token. A local runner
  needs its thread-specific key and any configured control-plane secret. Keep these
  private. This assumes trusted local processes, not isolation between hostile
  processes that can read one another's environment. SSH runners are unsupported.
- `sessions` reads up to 100 recent sessions (plus live ones) from the loopback
  `CCDB_API_URL`. It approximates the Running / waiting and Idle lists from session state.
- `board` reads the actual board once using the existing `CCDB_CONSOLE_PORT` and
  `CCDB_CONSOLE_TOKEN` on loopback. Run it from your own shell: agents do not receive
  the token. The token has full Console privileges. Keep it out of command lines and logs.
  Leave token login off if you do not already use it.

The test serves this checkout's assets and the in-memory snapshot to an offline
browser. No listener is opened, no browser requests go to the relay, and the test
saves no screenshots or traces. It tests navigation, not sign-in or server writes.

## Run without Discord

Choose Console-only operation explicitly:

```sh
ccdb start --mode console
```

This needs no Discord account, bot token, channel ID or `.env` file. It defaults to
control-plane port `8099` and Console port `8100`; configured ports take precedence.
Open `http://localhost:8100` and use the normal passkey setup. The choice overrides
`CCDB_FRONTENDS` in the environment or `.env` for this invocation. It never logs in
to Discord, creates Discord threads or mirrors lounge messages to Discord, even
when old Discord credentials and channel settings remain in the environment.

For a service, persist the choice in its environment (and keep the port settings):

```dotenv
CCDB_FRONTENDS=console          # or console,teams to also enable Teams
API_PORT=8099
CCDB_CONSOLE_PORT=8100
```

The scheduler, waits and the control-plane API keep running. `/api/spawn` and
`/api/ingest` create native Console conversations; `channel_id` is unnecessary and
ignored. Ingest still requires its dedicated bearer token. Spawned children inherit
the saved child AI preferences, and their parent link is stored before the first
turn starts. Attachments and seed messages remain in the conversation even with
`auto_start=false`. The first reply to such a conversation starts the agent with the
reply and, marked as background, what was posted before it (up to 80,000 characters);
later replies go alone. Native history is available through
`GET /api/threads/{thread_id}/messages`, and relays use the native session host.
Pending Console turns resume after restart without waiting for a Discord ready event.
This includes turns cut off by a clean shutdown or a crash; see
[Turns cut off by a crash](runtime-reliability.md#turns-cut-off-by-a-crash) for the limits.

Merges still reach the deployment: an auto-upgrade from a git checkout checks
`origin/main` itself every `CCDB_UPGRADE_POLL_SECONDS` (default 300) and reports in a
Console conversation, and triggers such as docs-sync run from `POST /api/events` or on
each merge. See [Core events](core-events.md).

Conversations that started on Discord are carried over (#1877). At startup the
Console *adopts* every Discord thread someone may still need — one with a session,
a work item, a parent or child link, an active wait, a pending resume or a decision
card — as a Console conversation under the **same key**. The board lists it, its
history shows, replies and `/api/threads/{id}/message` continue its session
(`--resume`), markers, cards and the situation panel work, waits and pending resumes
are delivered to it, and children keep their parent link. Threads known only to
the old ledger (long archived) are left alone and still fail without a Discord fetch.

While `DISCORD_BOT_TOKEN` is still set, the relay reads each adopted thread's name
and its latest `CCDB_DISCORD_ADOPT_HISTORY` messages (default 100, at most 100, `0`
copies none) through Discord's REST API in the background: read-only, no gateway
login, open work first, a few requests a second. Status embeds and system notices
are not copied. Without a token a conversation is adopted under its work item title
(or `Discord thread <id>`) with no earlier messages. Progress is kept in the
`discord_adoption` table, so a restart continues where the copy stopped, and a name
the Console changed meanwhile (a marker) is not overwritten.

Switch back with `ccdb start --mode discord` and valid Discord credentials; leaving
both the flag and `CCDB_FRONTENDS` unset preserves the original Discord default.
Starting with Discord again hands the adopted conversations back to Discord. What
was written in the Console meanwhile stays stored (and reappears if Discord is
switched off again) but is not posted to the Discord thread.
Startup refuses a configuration without Discord that nobody could reach (no Console
ports and no Teams). Authentication and loopback binding remain unchanged.

If the Console page does not open, check the log for `Ebi AI Console NOT started`. When another
process already uses the Console port, that line names the port and the relay keeps running without
the Console: stop the other process or set `CCDB_CONSOLE_PORT` to a free port, then restart ccdb.
When the control-plane port (`API_PORT`) is taken, ccdb exits with the same kind of message.

## API

Endpoints need authentication unless marked *(no sign-in)*. Every method except `GET` also needs
`X-Console-Request: 1`. The routes that check a setup code share one rate limit (120 a minute).

| Method | Path | Does |
|---|---|---|
| GET | `/console/api/me` | Who you are authenticated as |
| GET | `/console/api/auth/status` | *(no sign-in)* Which methods are on, whether setup is pending, whether you are signed in |
| POST | `/console/api/auth/passkey/register/options` | *(no sign-in)* `{code?}` — start registering a passkey; a code is needed unless signed in |
| POST | `/console/api/auth/passkey/register/verify` | *(no sign-in)* `{ticket, credential, name}` — finish registering; signs in |
| POST | `/console/api/auth/passkey/login/options` | *(no sign-in)* Start a passkey sign-in |
| POST | `/console/api/auth/passkey/login/verify` | *(no sign-in)* `{ticket, credential}` — finish signing in |
| GET | `/console/api/auth/oidc/start` | *(no sign-in)* Redirect to the OIDC provider (only when configured) |
| GET | `/console/api/auth/oidc/callback` | *(no sign-in)* Where the provider sends you back; signs in and redirects to `/` |
| POST | `/console/api/auth/setup-code` | *(no sign-in)* Log a new setup code; only while no passkey exists |
| POST | `/console/api/auth/logout` | End this session |
| GET | `/console/api/passkeys` | Registered passkeys (names and dates, never key material) |
| POST | `/console/api/passkeys/invite` | A single-use code for adding another device |
| DELETE | `/console/api/passkeys/{id}` | Remove a passkey and its sessions |
| POST | `/console/api/board/share/{thread}` | A signed-in user grants one local thread [one-time access](#test-menu-navigation-with-local-data) to selected fields from the whole board for five minutes. View filters do not limit the rows. Add `?done=all` to include older finished items. |
| GET | `/console/api/board?done=all&since=<sig>&delta=1&pages=<pages_sig>` | Items sorted for triage, plus slot usage, the Focus `guide` and the [secretary](#secretary-mode) summary. Finished items untouched for 7 days are left out unless `done=all` (`done_scope` says which); the response carries a content signature `sig`, and when `since` equals it only `{unchanged: true, sig, generated_at, pages, pages_sig}` is returned. With `delta=1` and a `since` the server still remembers, `items` is replaced by `delta: {changed: [{after, item}], removed: [id]}`: take the changed and removed items out of the list you hold, then put each changed one back after the item `after` names (`null`: first). Otherwise the full list comes. `pages` is there because a page that computes itself (Goals) moves its `board_version` on a clock, which does not count as new content. With `pages=<pages_sig>` from the last answer, and nothing in `pages` changed, each page that has `targets` and `placements` comes without them and marked `kept: true`: keep the ones you hold for that `slug`. The board is rebuilt only when the database, a running or queued turn, or a Workspace file changed, and at least every 30 seconds, and then only the items whose inputs changed are computed again ([ADR-0053](adr/0053-compute-only-what-changed-on-the-console-board.md)). A poll comes with the last placements of the pages that compute themselves and starts their next run, which a later poll brings. After a change made in the Console, or right after a start, the board waits for that run, at most half a second |
| GET | `/console/api/usage` | Per backend (or pool profile): `available`, `unavailable_until`, and `windows[]` of `{type, utilization, resets_at, status, reset}` |
| GET | `/console/api/cli-login` | Per CLI: `logged_in` (`null` when unknown), `method`, and the sign-in in progress (`flow`: `state`, `url`, `user_code`, `needs_code`, `message`, `expires_at`) — never a credential |
| POST | `/console/api/cli-login/{backend}` | `{action: "start" \| "cancel"}` or `{action: "code", code}` (Claude's pasted code) for `claude` / `codex`; 409 when the attempt cannot take it |
| GET | `/console/api/items/{id}/messages?limit=50` | The conversation's recent messages (max 100), each with `kind`, `embeds` and `attachments` |
| POST | `/console/api/items` | Write down work: `{title, note?, priority?, due_at?, parent_id?, project?, start?, ai?, anonymize?, auto_title?}`. `auto_title: true` marks `title` as provisional, so [automatic titles](guide/reference.md#automatic-conversation-titles) may replace it; it is ignored while they are off. `anonymize` (`true` or `false`) is the person's own choice for this conversation; leave it out to follow [its context](anonymize-contexts.md). With `start: true` it is handed to an agent in the same request, on `ai` (`{backend, model?, effort?}`) when given; if that fails the item is kept and the response carries `start_error` |
| PATCH | `/console/api/items/{id}` | Change `title`, `note`, `priority` (0–3), `due_at`, `snoozed_until`, `project`, `parent_id`, `state`, `readiness` (`now`, `waiting`, `null` = the AI's guess), `later` (`true` moves its [secretary](#secretary-mode) card to the end of its list until new activity, `false` puts it back) |
| POST | `/console/api/items/{id}/decisions/{request_id}/later` | Move a decision card to the end of its list — see [Later and Hold](#putting-a-decision-off-later-and-hold) |
| POST | `/console/api/items/{id}/decisions/{request_id}/defer` | `{deferred: true \| false}` — put a decision card on hold, or restore it |
| POST | `/console/api/items/{id}/reply` | `{text}` — continues the session, queued behind a running turn |
| POST | `/console/api/items/{id}/done` | Mark done (also sets the ✅ marker on the thread) |
| POST | `/console/api/items/{id}/reopen` | Clear the done/someday verdict |
| POST | `/console/api/secretary/events` | `{kind: "open" \| "answer", item_id, mode?: "classic" \| "secretary", waited_seconds?}` — a [secretary-mode](#secretary-mode) trial record (204) |
| GET | `/console/api/timing` | [Load times](#how-long-the-console-takes): `page_loads` (percentiles, `daily`, `recent`), `api.routes` and `event_loop`, in milliseconds |
| POST | `/console/api/timing` | The browser's record of one page load (204) |
| GET | `/console/api/secretary/stats?days=7` | Per local day: `opened_threads`, `by_mode`, `card_answers`, `answer_wait_seconds_median` |
| GET / POST | `/console/api/defaults/social` | The saved [social destinations](#post-to-social-networks); `{networks}` replaces them, `null` means never saved |
| GET / POST | `/console/api/views` | The saved views (also in every board as `views`); save one with `{name, query}` — see [Saved views](#saved-views-and-the-filter-language) |
| PATCH / DELETE | `/console/api/views/{id}` | Change (`name`, `query`, `position`) or delete a saved view |
| POST | `/console/api/pages/{slug}` | Define a [page](console-pages.md) (also in every board as `pages`) |
| GET / POST | `/console/api/pages/{slug}/items` | One page's items in one state (`?state=open`); register an item |
| GET | `/console/api/pages/{slug}/cards` | One page's [cards](console-pages.md#one-card-per-piece-of-content) on one tab (`?state=open`) |
| GET | `/console/api/pages/{slug}/board` | What a [board page](console-pages.md#board-pages-development-preview) shows (`?since=<sig>`); 404 while the preview is off |
| GET / POST | `/console/api/preview/boards` | Whether board pages are shown; `{"enabled": true}` turns them on |
| GET / POST | `/console/api/preview/kanban` | Whether the Kanban layout is offered; `{"enabled": true}` turns it on |
| GET / PATCH | `/console/api/anonymize` | [Anonymization](anonymize-contexts.md): `default`, `unplaced`, `scopes`, the `threads` that are on and `relay` (whether it can run; `code`, `reason`, `fix`). `PATCH` takes `{"path", "value": "on"\|"off"\|"inherit"}`, `{"default": bool}` or `{"unplaced": "protect"\|"default"}` |
| GET | `/console/api/anonymize/preview?path=<entry>` | What a conversation started now would be: `on`, `source`, `path`, `late`, `relay` |
| GET / POST | `/console/api/anonymize/items/{id}` | The same for one item; `{"value": "on"\|"off"}` is the person's own choice |
| GET | `/console/api/anonymize/sent/t<thread_id>` | [The latest request body](anonymize-contexts.md#check-the-outgoing-text-and-add-a-name) the model endpoint accepted, as `body`; `null` without a recent record, 404 when anonymization is off for the conversation. Only on the computer running the Console: a remote or forwarded request gets 403 |
| POST | `/console/api/anonymize/dictionary` | Add a name to the dictionary of one entry: `{"path", "name", "category": "person"\|"org"}`. Names have up to 160 characters; a duplicate is a 400. The same local-only rule applies |
| GET / POST | `/console/api/preview/quick-ask` | Whether [Ask AI](#ask-ai-a-short-question-without-a-thread-development-preview) is offered; `{"enabled": true}` turns it on |
| GET / POST | `/console/api/preview/drawio` | Whether [draw.io diagrams](drawio.md) are offered; `{"enabled": true}` turns them on. Exists only with a valid `CONSOLE_DRAWIO_ORIGIN` |
| GET / POST | `/console/api/drawio` | Read a diagram with `?path=` (`since=<revision>` returns only the revision when unchanged), or save `{path, xml, revision}`; 409 when the file changed since that revision, 404 while the preview is off |
| POST | `/console/api/quick-ask` | One answer to `{question, ai?, history?}` (`ai`: `{backend, model?, effort?}`, `history`: up to 4 `{question, answer}`); 404 while the preview is off |
| GET | `/console/api/quick-ask/ai` | What the picker offers for `?backend=`; 404 while the preview is off |
| GET / POST | `/console/api/preview/fluent` | Toggle the [Fluent 2 appearance](#fluent-2-appearance-development-preview) with `{"enabled": true}` or `{"enabled": false}` |
| GET / POST | `/console/api/preview/compact-phone` | Whether the [compact phone header](#compact-phone-header-development-preview) is used; `{"enabled": true}` turns it on |
| PATCH | `/console/api/pages/{slug}/items/{key}` | A person moves an item to `open`, `done` or `skipped`, optionally with the `result_url` of the post |
| GET | `/console/api/pages/{slug}/files/{token}/{name}` | A file uploaded to a page, inline (`?download=1` to save) |
| GET | `/console/api/switches` | Every [switch group](console-switches.md) with each switch's effective value |
| PATCH | `/console/api/switches/{slug}/{id}` | A person turns a switch on or off: `{value}`; the sign-in is recorded as `changed_by` |
| GET | `/console/api/reviews/{deck_id}` | A [review deck](review-decks.md) (open decks come with every board as `reviews`) |
| POST | `/console/api/reviews/{deck_id}/submit` | A person sends the deck's answers; they reach the thread as a reply |
| POST | `/console/api/reviews/{deck_id}/withdraw` | A person drops an open deck without answering; the thread is not told (409 when it is no longer open) |
| GET | `/console/api/reviews/files/{token}/{name}` | An image uploaded for a review card, inline |
| GET / POST / PATCH / DELETE | `/console/api/places` | The managed list of places with open-item counts; add `{name}`, rename `{from, name}` (every item follows), delete `{name}` (items become doable anywhere) |
| GET | `/console/api/items/{id}/live` | A console conversation's running turn: status, tool activity, the answer so far, whether it can be stopped |
| POST | `/console/api/items/{id}/messages/{message_id}/actions/{action_id}` | Press a button listed in a message's `actions` (404 once it is answered) |
| GET | `/console/api/items/{id}/situation` | What the thread's parent wrote for [the family panel](#where-things-stand) (`situation`, or `null`), and every active wait (`waits`) |
| GET | `/console/api/items/{id}/deliverables` | What the item's whole family produced, newest first: collected files and declared entries (`deliverables`), the family's threads (`threads`) and those that could not be read (`unread`) |
| POST | `/console/api/items/{id}/stop` | Stop the running turn of a console conversation (409 when nothing runs) |
| GET | `/console/api/files/{key}/{token}/{name}` | A file an agent delivered in a console conversation |
| POST | `/console/api/items/{id}/start` | Hand a written-down item to an agent in a console conversation (no chat thread) |

Item ids are `t<thread_id>` for threads and conversations and `c<hex>` for written-down work.

## Conversations the console owns

Work started from the console does not open a chat thread. It runs in a conversation the console
owns, through the same session runner, backends, slots and resume logic as Discord and Teams
([ADR-0011](adr/0011-let-the-console-own-its-conversations.md)). The transcript is stored in the
session database (`console_conversations`, `console_messages`).

- A reply continues the same session. If a turn is running, the reply waits for it.
- The agent marks the outcome with the usual `/api/threads/$DISCORD_THREAD_ID/candidate` (and
  `waiting`, `review`, `action`); the board shows it like a thread's marker. A candidate is only
  a proposal: the item reaches Done when you mark it done.
- You can press Done while a turn is still finishing. If that turn ends successfully, the item
  stays in Done even though the turn's last messages arrive after your click. It leaves Done if
  the turn fails or ends needing you (❓, 👀, 📋), or if a later turn adds messages.
- When the agent asks a question (AskUserQuestion), the question appears in the conversation and
  the item moves to the Inbox. Answer it with a reply.
- While a turn runs, the detail view shows it live: the tool calls, the answer as it is written,
  and a **Stop** button. None of that is stored; when the turn ends the transcript has the answer.
  Only answers, questions, warnings, errors and file links are kept.
- Files the agent delivers (the usual `.ccdb-attachments-<id>` marker) are copied next to the
  session database (`console_files/`) and linked in the conversation. Downloading needs the same
  authentication as the API.

Threads that live in a chat platform still appear and can be replied to as before. Timestamps are ISO
8601 and are stored in UTC.

## How long the Console takes

**ℹ️ About this Console → ⏱ Load times** shows the median, 90th percentile and maximum of the last
7 days: until the page arrived, the scripts were ready, the first list answer came and the first
screen was up, with one line per day. Below are the slowest API routes since the server started.
`GET /console/api/timing` returns the same numbers as JSON, with the latest 20 openings and the
slowest API calls of each.

- **In the browser**, `static/timing.js` sends one record per page load, about 10 seconds after the
  first screen came up. A page closed before that is reported too, without the missing times. A page
  that first asks for a sign-in is not. Times count from the start of the navigation.
- **On the server**, every API answer carries `Server-Timing: app;desc="GET /board";dur=…,
  loop;dur=…`, which the browser's developer tools show. `app` includes compressing the answer and
  ends when its headers are sent. `loop` is the longest time the event loop was blocked meanwhile,
  by this request or by anything else in the process. An answer over 1 second is logged as a
  warning, at most once a minute per route.
- **What is recorded:** numbers, the route pattern (`GET /items/{item_id}/messages`), the name of a
  built-in view and how the page was opened (`navigate`, `reload` or `back_forward`). No titles, ids,
  addresses, query strings or content; a name that is not on the list becomes `other`.
- **Where:** the last 500 page loads are in `console_page_loads.jsonl` beside the session database (a
  row inside it would make the Console rebuild its board). It never holds more than 1,000 lines and
  can be deleted while the relay is stopped. The server keeps the last 200 answers per route in
  memory only, so they start again with it. Refused requests (4xx) are not counted.

## Limits of this version

- Chat threads (work not started from the console) still live in the chat platform; the console
  reads and posts there.
- A console reply is posted by the bot, so it does not yet count in attention metering.
- The board polls every 8 seconds; there is no push channel yet.
- Archived threads come from the last 50 per watched channel, refreshed every two minutes.

### Parent conversations and delegated work

Clicking either a parent or child in a list opens the root parent conversation.
Grouped lists include ancestors for context. With **✅ Done hidden**, finished ancestors
are omitted, so an active child stays visible even if its finished parent was folded.
Each family stays at its first matching position; filters still limit which children appear.
Families have a shared rounded border and a **Group** heading with the child-thread count.
Parent/child labels and connecting lines distinguish the roles; deeper descendants also name
their immediate parent. When filtering or folding hides children, the heading shows how many
are visible out of the total. Standalone threads remain outside these group cards.
The detail view shows a collapsible **Delegated work** panel above the conversation. Child
and grandchild cards show status and a short latest agent report, including finished tasks.
The totals distinguish running work, work needing the parent's attention, and completed work.
AI-suggested next steps are labelled as suggestions when no recent report is available.

Click a child card to inspect its conversation. **Back to parent** returns to its immediate
parent; **Main conversation** opens the root. Child replies are hidden by default: use
**Reply directly to this child** when direct intervention is intended. Normal requests and
decisions belong in the parent conversation, which coordinates its children. Direct child reply
mode is clearly labelled and resets when leaving that child; its draft remains intact.

Finishing a parent from the Console completes its descendants first, including grandchildren.
The button shows the full completion count. A failed descendant leaves its ancestors open.
The immediate Undo reopens only the items completed by that action. This is the web client's
family action; the individual `/items/{id}/done` API still changes only that item.

### Where things stand

**Any thread with an open decision request shows it here** (#1396), whether or not it has a
parent or children. A thread on its own with nothing written shows only **🙋 Needed from you**
with the cards, no empty sections and no second reply box; on a phone the panel is the
**📍 Where things stand (n)** tab beside the conversation.

A thread family's conversation has a **📍 Where things stand** panel beside it, so a child's report cannot
push what you are being asked out of view. It does not scroll with the conversation, and it follows
the parent while you stay on a child.

| Heading | Measured, no agent needed | Written by the parent |
|---|---|---|
| 🙋 Needed from you | Every family member marked ❓ 👀 📋 ⚠️, with its latest report and **↩ Reply** | `asks`, each with **↩ Answer** |
| ⚙️ Running | Active waits | `doing` |
| 📦 Deliverables | Every file the relay attached in any family thread | `deliverables` |
| 👥 Each thread | Every other open member: status, how long ago, its latest report, **↩ Reply** | — |
| ✅ Decided and done | 🏁 completion candidates, finished children (folded) | `decided` |

The panel can be read and answered on its own. At its bottom is a reply box with a **To** selector
listing the parent and every open child. **↩ Answer** quotes the parent's question into that box
addressed to the parent; **↩ Reply** on a thread addresses the box to that thread. Sending posts the
same way as the conversation's own reply box, so you never have to open a child to answer it.

The panel replaces the parent's list of child threads, and a bound Workspace entry (with its
`status.md`) moves into it, which gives the conversation back the height. A child keeps its family
block (the way back to the parent and **Reply directly to this child**) in the conversation column.

**›** folds the panel to a rail that shows how many things are asked of you; the rail opens it again.
The choice is remembered in the browser. Folded, the parent's list of child threads returns above the
conversation. Below 640 px of pane width, a phone included, the panel is a tab next to the conversation
that counts what is asked of you; on that tab the panel's reply box is the only one shown, and folded,
a single button brings the tab back.

The panel names how old the parent's record is, and flags one more than 15 minutes older than the family's
latest activity. A thread with no children shows no panel unless its agent wrote a record, has an open
decision request, or produced something.

#### 📦 Deliverables

Everything the family produced, in one list, newest first, each labelled with the thread it came from
(the label opens that thread). A parent and each of its children show the same list.

- **Collected:** every file the relay's own bot attached in a family thread (what an agent hands over with
  the attachment marker file), and every file a Console conversation delivered (`📎 Files:`). Nothing
  else: a person's upload, a webhook post or an outside address in a message is not listed.
- **Declared:** what the family's agents list in `deliverables` (below): PRs, releases, published or
  outside URLs, notes in the vault (`/#note/...`), each with **↗ Open**.

An image shows a thumbnail (click to enlarge), a video plays in place on **▶ Play** (fetched only then,
so opening the panel on a phone downloads no clips), a text document opens in the preview, and every
file has **⬇ Download**. The list is grouped by kind — 🎬 videos, 🖼️ images, 📄 documents and notes —
each newest first with three shown and the rest under **n more**; 🔗 PRs, releases and links form their own
group, folded until opened. Entries marked superseded fold under **Replaced (n)**, struck through. Playing a video survives the panel's periodic
redraw. Chat threads are read through the Discord API (the last 300 messages of each, at most 30
threads per family) and cached until the thread gets a new message or ten minutes pass; a thread that
could not be read is counted under the list.

**🗂️ Files (n)** shows the attached files alone: every collected file of the family, newest first in one
flat list (superseded ones included), with the same thumbnails, preview, playback and download, and no PRs,
links or notes. Folded, it is the **🗂️** button under **📍** on the rail; open, it is one of the
buttons beside the panel's title, one per other view. On a phone, where the panel is a tab, the bar reads
**💬 Conversation | 📍 Where things stand | 🗂️ Files | 📄 HTML**. **📄 HTML (n)** lists the attached HTML
documents alone. A view whose list would be empty shows no button and no tab.

The parent keeps its part with the control-plane API. Agents are told how in their run context:

```bash
curl -s -X PUT "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/situation" \
  -H "Content-Type: application/json" \
  -d '{"doing": ["Payments and E2E tests in two children"],
       "decided": ["Payments stay on one provider"]}'
```

Each field is an array of up to 40 strings of up to 600 characters. A field you send replaces that
field and one you leave out stays.

`deliverables` is an array of up to 40 objects, written by a parent or a child alike (the panel merges
the family's records):

```bash
curl -s -X PUT "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/situation" \
  -H "Content-Type: application/json" \
  -d '{"deliverables": [
        {"title": "PR #12 Payment retries", "url": "https://github.com/o/r/pull/12", "kind": "pr"},
        {"title": "Design note", "url": "/#note/02_Contexts/x/design.md", "kind": "note", "note": "v2"},
        {"title": "Prototype v1", "file": "short_v1.mp4", "superseded": true}]}'
```

| Key | |
|---|---|
| `title` | Required, up to 200 characters |
| `url` | `https://`, `http://` or a Console link starting with `/#`; anything else is refused |
| `file` | Instead of (or with) `url`: the name of a file the thread attached. The newest file of that name (own thread first, then the family) takes the title, note and flag; a name that matches nothing is listed as not found |
| `kind` | Optional icon: `pr`, `release`, `note`, `doc`, `video`, `image`, `link`, `file` |
| `note` | Optional, one line, up to 300 characters |
| `superseded` | `true` folds the entry (or the named file) under **Replaced** |

Like the other fields, the array is replaced as a whole: read the record, keep the earlier entries, send
the full list. The server stamps each entry with `at`, the time it was first declared, and keeps that time
when the same entry (same `url`, else `file`, else `title`) is sent again; the panel sorts by it. An `at`
in the request is accepted, so a record read back can be resent as is, and ignored. Agents are told to list what they produce here as a matter of course.

**🙋 Needed from you** is not written by the parent any more. It shows the family's open
[decision requests](#secretary-mode) as the same cards as the secretary home (same buttons, an answer
goes to the thread that asked), then the threads that wait on the person without a request, and any
text an older turn left in `asks`; those two are tagged **no request**. Agents are told not to write
questions into `asks`; plain strings are still accepted for compatibility, and an object entry is
refused with a pointer to the markers. `doing` and `decided` keep their role. An unknown field is refused. `GET` on the same URL returns the record,
and the Console reads it from `GET /console/api/items/{id}/situation` along with the active waits. The record is
stored per thread (`thread_situation`), not in `status.md`:
one project can have several families at once and a family can exist with no project, see
[ADR-0017](adr/0017-keep-a-family-situation-beside-the-conversation.md).

In the conversation itself, prompts the relay started a turn with (relays from other sessions, finished waits,
restart resumes) are activity, shown only with **⚙ Activity**. The agent's answers in such a turn stay visible,
slightly dimmed, under "↪ Handling a report or a finished wait".

### Selecting and completing multiple threads

Use a row's checkbox (or Ctrl/Cmd-click) to toggle an individual selection. Click a row and
Shift-click another to select the inclusive range in the current displayed order; Shift-click
also works on checkboxes. The toolbar shows selected and total completion counts, including
all descendants of selected parents. Click **Complete selected** to finish that snapshot.
If the [Workspace handoff review](#optional-ebi-workspace) appears, **Go back** cancels
the batch and keeps your selection.

Selections use thread IDs, so polling and reordering do not substitute other targets. A changed
row order resets the range anchor. Filtering away selected rows clears those selections with
a notice. **Clear selection** starts over. Failures remain listed by thread with a retry
button; successful threads are removed from the selection. Failed targets remain explicit in
the error list even if a filter hides their rows. Completion runs once per ID, descendants
before parents, and does not affect unrelated families.

### Confirming completion candidates one by one

**🃏 Confirm one by one** sits beside **🏁 Complete all candidates**: in the **Done?** view, on
the candidates header in Focus and in Secretary mode. It fills the screen with one candidate at
a time, newest first, scrolled to the end of the agent's last answer, with your last request
above it. Nothing is summarised.

| Action | Button | Key | Phone |
|---|---|---|---|
| Finish it and show the next one | **Complete** | `→` or `e` | swipe right |
| Leave it for later in this run | **Later** | `↓` or `n` | swipe left |
| Send it back to the agent, with a note if you like | **Keep going** | `←` or `r` | |
| Take back the last completion or "later" | **Undo** | `z` | |
| Read the whole thread (Back returns here) | **Open thread** | `o` | |

- A card points out a closing question or request (a text rule, so only a hint) and linked
  [Workspace](#optional-ebi-workspace) TODOs still open. The handoff dialog is not shown again.
- A parent and the candidate children that finish with it are one card; open a child on the card
  to read its last message. A parent with a child still working or waiting is not shown, only
  counted at the end.
- Completing moves on at once and is saved in the background, one after another. A failure puts
  the card back at the end of the queue with its error.
- A thread that starts working again leaves the queue. An undone completion is open again but no
  longer marked 🏁, so it moves to **Idle** when you close the screen.

### Letting the AI check and complete

**🤖 Let the AI check and complete** is on the **Idle** list, on the stopped threads of the
Secretary home, and beside **🏁 Complete all candidates** and **🃏 Confirm one by one**. After you
confirm, an AI reads how each of those threads ended:

| Result | What happens |
|---|---|
| ✅ Completed | Nothing was left. The thread is done, with a note why; **Reopen** takes one or all of them back |
| 👀 Something may be left | It stays open. The result says what is left and the next step, with **Let the agent continue** and **Complete** |
| ❔ Could not tell | It stays open |
| ⏳ Cannot be completed yet | It stays open, and the reason is shown |

- The AI's answer alone never completes a thread. A running turn, a registered wait, an open
  decision or review, an unfinished child, note changes not yet in the notes folder, a customer
  reply draft and a pin each keep it open. So does anything that happened while it was being read.
- [Goal sessions](goals.md#take-time-with-your-goals) are skipped: a pause in one is not its end.
- Children are read before their parent, so a finished family goes in one run.
- Progress shows on the button and in the dialog. Closing the dialog does not stop the run;
  **Stop here** does. A restart ends a run early; what it found so far stays available.
- Completing this way does not check off a [Workspace](#optional-ebi-workspace) task. It keeps the
  same record as other [automatic closes](auto-close.md), under the tag `auto-closed:tidy`.
- Your press is the approval, so it works whatever `CCDB_AUTO_CLOSE` says.

Each thread is one model call on the backend chosen with `/backend`; threads that cannot be
completed anyway are not sent. The button is hidden when neither the Claude nor the Codex CLI is
installed. On Claude the model is `CCDB_CONSOLE_TIDY_MODEL` (default `sonnet`); on Codex it is the
triage model. `CCDB_CONSOLE_TRIAGE=0` turns off automatic triage, not this button.

API: `POST /console/api/tidy` with `{"ids": ["t123"], "lang": "en"}` starts a run (409 while one is
going), `GET` returns `{available, run}` and `DELETE` stops it.

## Saved views and the filter language

Use `status:auto_resume` to find **⏳ Waiting to resume automatically** threads.
The Console derives this status from a board item with `status: "idle"` and
`awaiting_job: true` when the thread is neither running, queued nor paused. `resume` says
[why and when](turn-endings.md#what-resumes-by-itself).
The board API keeps the original status.

The filter box (`/`) reads rules, not only words. Terms are ANDed; a comma inside a value means OR;
a leading `-` negates a term.

| Term | Selects |
|---|---|
| `reply vendor`, `"login bug"` | every word (or the quoted phrase) in the title, project, Workspace entry, thread name or folder — the old search |
| `tag:teams-exporter` | items carrying the tag (exact) |
| `status:waiting,review` | the status (`waiting`, `review`, `action`, `error`, `candidate`, `running`, `auto_resume`, `idle`, `todo`, `someday`, `done`) |
| `list:me` | the list an item lives in (`me`, `candidate`, `ai`, `todo`, `idle`, `snoozed`, `done`) |
| `p:0`, `p:<=1`, `priority:>2` | the priority |
| `project:`, `place:`, `model:`, `dir:`, `title:` | the value contains the text |
| `backend:codex`, `origin:console` | the backend, and where the thread was started (`discord`, `console`, `cli`) |
| `start:auto`, `start:human` | who started the thread: the relay on its own (a scheduled job, a spawned child, an alert, a follow-up) or a person. Rows the relay started also wear a teal stripe and a `🤖 Auto` chip |
| `is:running` · `pinned` · `overdue` · `paused` · `child` · `thread` · `capture` · `done` · `open` | the state |
| `has:tag` · `due` · `project` · `place` · `workspace` | the field is set |

A key the language does not know is read as text, so a pasted `https://…` or `10:30` still finds
what it says. A term that cannot be read (`p:9`, `is:nope`) is listed above the list instead of
silently matching nothing.

**🔖 Save as view** (beside the filter box, while it holds something) names the rule and puts it in
the menu under "🔖 Saved views" with its count. A saved view lists what the rule selects from every
list; finished items only when the rule asks for them (`is:done`, `status:done`), even when
you normally hide finished items. The filter box still narrows it, and the status and Workspace chips
apply as everywhere. Its bar shows the rule with ✎ Edit and 🗑 Delete; deleting a view never touches a
thread. Views live on the server and come with every board, so one saved on the desktop is on the
phone at the next poll. A view's address is `/#<view id>`, like the built-in lists.

**Tags** are what a rule most often selects on. Set them in the drawer (comma-separated) or with
`PATCH /console/api/items/{id}` `{"tags": [...]}`; an integration sets them when it creates the
thread (`POST /api/ingest` with `"tags"`). Some come from the thread's origin and need nobody: a
thread started by the Teams Channel Exporter carries `teams-exporter`, including threads from before
tags existed (it is derived from the start of the first prompt). Rows show tags as `#tag`.

The sidebar automatically lists the tags of open items under **＃ Tags**, below Pages and saved
views, with their open item count. Tags the Console writes for its own bookkeeping
(`auto-closed`, `auto-closed:<reason>`, `goal:<id>`, `goal-session`) are left out of the menu, as is a tag whose
items are all finished; the filter box still selects on them. A tag an integration sets is shown
by name instead of its key (`teams-exporter` reads "Teams reply drafts", `video-idea` reads
"🎬 Video ideas", see [Video ideas](#video-ideas)). Clicking a tag opens matching items across lists, using the same filtering and
finished-item policy as saved views. No saved rule or setup is needed. These views update with
each board refresh and survive reloads via `/#tag:<URL-encoded tag>`. They cannot be renamed or
deleted as saved views; editing the items' tags updates the menu. If an active tag disappears
from the board entirely, navigation returns to Focus.

API: `GET /console/api/views` → `{"views": [{id, name, query, position}]}`; `POST` with
`{name, query}`, `PATCH /console/api/views/{id}` with any of `name`, `query`, `position`, and
`DELETE /console/api/views/{id}` each answer with the new list. Names are up to 40 characters,
rules up to 500, at most 30 views. The server stores the rule and never evaluates it.

## Finding earlier work

The instant filter searches board metadata. **Search messages** next to it also searches
all saved Console messages (including messages older than the open thread's history window)
and available local Claude transcripts. Results show a matching excerpt; selecting one opens
the original conversation, including completed work. This search uses no AI calls.

Board metadata matches titles, notes, projects, working directories and tags.
Transcript results must resolve to a Console conversation or a Discord thread under a watched
channel. An older archived thread found this way is kept in the board's temporary discovery
cache (up to 50 threads), so opening it survives the next refresh. Unrelated CLI transcripts
are not exposed. Discord messages without a local Claude transcript, such as unrecorded chat
or another backend's Discord history, are not covered; Console-owned conversations are covered
regardless of backend. Results are capped at 50; use a more specific phrase for broad searches.
Transcripts are searched in a process of their own, newest first and three searches at a time
([ADR-0054](adr/0054-search-transcripts-in-a-process-of-their-own.md)).
A timed-out transcript scan shows a partial-results notice. `GET /console/api/search?q=…`
is authenticated and accepts a literal query of 1–500 characters.

Threads deleted from Discord can still be found when they were exported first as
`<thread_id>.jsonl` (a `{"_meta": {"id", "name"}}` line followed by raw Discord message
objects). Point `CCDB_CONSOLE_THREAD_ARCHIVE` at that directory: search then also matches
export titles and messages, and a transcript or summary hit on a deleted thread falls back
to its export. Such results are marked as deleted; selecting one shows the conversation read
only inside the search dialog (`GET /console/api/archive/<thread_id>`, authenticated, last 500
messages, bookkeeping hidden). Nothing can be resumed from an export.

### Find a thread by describing it (⚡, Ctrl+K)

When you do not remember a literal phrase, press **⚡** next to **Search messages** (or
`Ctrl+K` / `⌘K`) and describe the thread in your own words: "last week's freee estimate",
"the HRD agent thing". Up to five threads come back, each with a one-line reason; selecting one
opens it, the same as `#focus/<item_id>`. Use ↑/↓ to move between results and Escape to close.

Nothing is stored and no thread or session is created, so a lookup leaves nothing to close.
Behind the dialog, one AI agent looks for the thread the way an ordinary session does when
someone asks "where was that thread?" (#1972). It is not a thread: it does not show on the
board or in Discord, and its session is not saved (`--no-session-persistence`).

- It reads a snapshot of the board (titles, projects, tags, notes, last activity), searches
  session summaries and transcripts through the relay's `/api/search?body=1`, reads a
  thread's last messages (`/api/threads/<id>/messages`), and greps the transcripts directory
  and the vault when the Console has one.
- It can only read. The Claude CLI runs with only `Read`, `Grep`, `Glob` and `Bash`, and the
  only command it may run is `claude_discord/console/finder_tool.py`, which performs exactly
  those two GET requests against the local relay; any other command is refused. User and
  project settings, hooks and MCP servers are off, and relay and Console credentials are
  removed from its environment. Its scratch directory is deleted afterwards.
- It answers with thread IDs and a one-line reason. An ID is shown only when it resolves to a
  thread the Console can open (on the board, or a watched thread found the same way **Search
  messages** finds older ones); anything else it names is dropped.
- A run takes from tens of seconds to a couple of minutes. The dialog shows the elapsed time
  and a **Stop** button; stopping, closing the dialog or starting another find kills the
  agent and everything it started. A run is stopped after 4 minutes.

The agent uses the Claude CLI on `CCDB_CONSOLE_FINDER_MODEL` (default `sonnet`;
`CCDB_CONSOLE_FINDER_COMMAND` names another CLI path). `CCDB_CONSOLE_FINDER=0` turns it off.
When it is off, the CLI is not installed, or the run fails or answers something unusable, the
dialog shows the plain **Search messages** results for the request's own words with a line
saying so. Threads that exist only as exports of deleted Discord threads are not offered
(they cannot be opened as a thread); **Search messages** still finds them.

`POST /console/api/find` with `{"q": "…"}` (1–500 characters) is authenticated and needs the
`X-Console-Request: 1` header like every other change. Each person may run 6 finds a minute and
two may run at once across the Console. The answer lists `results` (each `item`, `snippet`,
`reason`), `ai` (whether the agent answered) and `notice` (`model_unavailable`,
`model_failed` or null). `POST /console/api/find/cancel` (same checks) stops the caller's
running find, which then answers `409` with `{"cancelled": true}`.

Selected rows have a blue outline and a **Selected** marker. Unread rows use a green dot and
bold title. Pinning keeps its pin symbol while selection keeps its own outline. Background
refreshes preserve the visible row and its offset, including a thread repeated in a tree and
its pinned section; only deliberate navigation reveals the selected row.

## Reading file previews

Markdown attachment previews render standard inline and reference images. A relative image
name resolves to a uniquely named image attached in the same delivery/message, keeping the
original signed URL for Discord attachments. Otherwise it resolves relative to the document
URL. Native Console file images are fetched with the same authentication as the document;
HTTPS web images receive no Console token and send no referrer. Include referenced local
images with the Markdown file: the preview cannot read arbitrary paths on the agent's disk.
Ambiguous, blocked or missing images show their alt text and an unavailable message while
the document remains readable. Raw HTML in Markdown is displayed as text.

Use **Fullscreen** in the preview toolbar to fill the window on desktop or a phone, and
**Restore size** to return without replacing the document. Escape first restores the size;
a second Escape closes the preview. Source, copy and download remain available in either size.
External HTTPS images are permitted by the image policy; scripts, forms, API connections and
the sandbox for HTML previews retain their existing restrictions.

## Copying file contents

Text attachments have **Copy contents to clipboard** beside Preview/Download and in the
preview toolbar. Copy uses the complete original source text, including everything past the
2 MB preview cutoff; it does not copy the rendered HTML, formatted JSON or only the visible
rows of a CSV. Copy shows immediate progress and a success or error message and remains
retryable. Browser clipboard permission and a secure browser context are required. Binary
files retain their existing download actions.

Console replies relayed into Discord which exceed Discord's 2,000-character message limit
are posted as one UTF-8 `message.txt` attachment. The agent receives the original complete
prompt. A long URL is never split across two Discord messages. A long first line in a new
capture is kept in its note even when its title is shortened.

## Goals

The **🧭 Goals** view helps you check whether your daily work with agents serves what matters to
you over months, years or a lifetime. It puts those outcomes on screen in your own words, and
under each one the threads that work toward it. In **Console goals**, choose **＋ Add goal**,
write the title and outcome, add a due date if you like and save it to the shared Console database. **Plan with AI**
asks before starting a conversation. Review its results before marking the goal achieved.
You can also connect an [Ebi Workspace](#optional-ebi-workspace) goals note. The two
stores stay separate. See the [standalone guide](goals.md#start-with-console-alone).

**The goals dashboard is the Console's first screen**
([ADR-0036](adr/0036-open-the-console-on-a-goals-dashboard.md)). Opening the Console without a
view in the address shows Goals unless you have chosen another available board as home.
Use `#goals` or **g o** to return. Direct links such as `#focus` take precedence.
The [built-in board](board-providers.md) keeps `#page/goals-preview` links and browser
preferences. It appears once, above Secretary and Focus, even with Board pages off.
[Goals guide](goals.md) · [日本語](ja/goals.md) · [简体中文](zh-CN/goals.md) · [한국어](ko/goals.md) · [Español](es/goals.md) · [Português](pt-BR/goals.md) · [Français](fr/goals.md)

### With a Workspace goals note

What it counts is **your own time** ([ADR-0039](adr/0039-lead-the-goals-dashboard-with-outcomes-and-the-persons-time.md)):
a thread counts for a goal when you wrote in it within the window — on Discord, in the Console
or in Teams — taken from the attention record (`human_activity`, the data behind `/attention`).
Scheduled runs, threads an agent spawned and the relay's own prompts are not your time; threads
that moved only that way are shown apart as **🤖 AI only**. When attention metering is off, every
thread is counted as before and the screen says so.

- The summary shows the share of threads linked to goals over 7 and 30 days.
  A warning highlights recent unplaced activity. [Goal sessions](goals.md#take-time-with-your-goals)
  count neither for nor against these figures.
- The flat list shows the active count, optional limit and due dates. Goals with a
  current focus come first. Cards show progress and the first metric, when available.
- **This week** picks up to two active goals by impending dates (within seven days), then recorded focus, then past dates. A next milestone named “7 consecutive days” counts back from its deadline inclusively, assuming work has yet to start. The overview keeps note order.
- When automatic triage is available, **Discuss suggestion** opens a draft linked to
  the suggested goal. You can still send your edits after the advice refreshes if the
  discussion target stays the same. See [Review priorities](goals.md#review-priorities)
  for review frequency, data use and how to recover a draft after a conflict.
  Confirm **Check with AI** to start a separate conversation comparing logs and conversations.
- Open a goal to act on the first three tasks or expand the rest by project.
  Each page offers due date changes, completion and conversation controls. When a project matches the milestone, open its source note.
  **Review metric with AI** starts a conversation for metrics marked with `?`.
  The agent is instructed to seek approval before editing.
- **Review goals with AI** starts a conversation after confirmation, using the normal AI allowance. The agent is instructed to read evidence, suggest tradeoffs and request approval for a specific change before editing. Approval and editing take place in the conversation.
- Choose **Open** for goal details, tasks, links, milestones and editing.
  Use **＋ Task** on an active goal to start a thread from the row.
- **Related pages are links.** `- **参考リンク**: [Growth](https://dash.example.com/growth)` (also
  `ダッシュボード`, `Dashboard`, `Links`; https only, up to 4) opens in a new tab. Pages are no
  longer embedded: a framed page was too narrow to read. An old `frame:` line in the goals config
  file and `CCDB_CONSOLE_FRAME_ORIGINS` are ignored, and the Console frames only its own pages.

The lines a goal's dashboard row reads:

```markdown
### 4️⃣ Get work from what I publish
- **Done when**: one inquiry a month comes from what I publish
- **指標**: inquiries 1 / 1 a month（前回 0）
- いまの注力: one long video a month
- **Projects**: [[02_Contexts/media/status|media]]
- **参考リンク**: [Growth](https://dash.example.com/growth)
```

A metric line is `<name> <current> / <target>`; `（前回 <value>）` or `(prev <value>)` at the end is
the value before it. The Console never fetches values — update the line when the number changes.

**Your goals note is the only copy.** Choose one Markdown note in the vault — in the view's first
screen, with `CCDB_CONSOLE_GOALS_NOTE=<vault path>`, or as the first line of
`${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/console-goals.txt` (an optional `limit: 5` line sets
how many active goals the view warns above). Each `###` heading in its goals section is one goal:

```markdown
## Goals

### 1️⃣ Ship the product
- **Done when**: two customers run it from a config file alone
- **Due**: 2026-12-31
- **Projects**: [[02_Contexts/dev/relay/status|relay]]

### ⏸️ Write a book
```

- The section is `## Goals`, `## Current goals`, `## Focus`, `## 目標` or `## いま集中するもの`;
  without one, every `###` in the note counts.
- Fields are read by label, in English or Japanese: done when (`Done when`, `達成の定義`, `判定`),
  due (`Due`, `期限`, or a date or month in the done-when label such as `判定（2027-01）`) and
  projects (`Projects`, `プロジェクト`). Everything else under the heading is yours and is left alone.
- A leading ⏸️ pauses a goal and ✅ completes it; keycap numbers (1️⃣ 2️⃣ …) are kept in order.

**Projects and progress.** A goal's projects are the Workspace projects on its projects line, plus
any link in its section to a project's `status.md` or `overview.md`. Each shows a bar for its
`## マイルストーン` (or `## Milestones`) table (✅ rows over all rows) and the next milestone with
its date. Columns are recognized by their header (`マイルストーン | 目標日 | 状態`, or
`Milestone | Date | Status`) in any order; a checklist in that section counts too.

**Which thread goes where.** Strongest first:

1. **Your choice** — the 🧭 chip under every row in the view; stored as the tag `goal:<id>` on the
   item (`goal:none` = no goal; "Automatic" removes it).
2. **The thread's project** — the Workspace project it is bound to (see the binding table under
   Ebi Workspace) is linked to the goal.
3. **The parent's goal** — a child goes where its parent went.
4. **The thread's context** — a context written on the goal's projects line (see below) holds
   the threads bound to it, and to any project inside it that no goal links; the deepest linked
   context wins.

**Contexts under a goal** ([ADR-0034](adr/0034-backfill-placement-of-older-threads-and-let-goals-hold-contexts.md)).
Some work is bound to a context, not a project (a customer folder with only `single-actions.md`).
A context has no definition of done, so it never becomes a goal of its own; but an upper goal can
hold it. Write it on the goal's projects line, as a link to any of its notes or as its path:

```markdown
- **Projects**: [[02_Contexts/dev/relay/status|relay]]、[[02_Contexts/biz/clients/single-actions|clients]]、biz/consulting
```

A link anywhere in the goal's section to a context's `single-actions.md` or `AGENTS.md` counts
too. The context shows on the card as 🗃️. A project inside it that no goal links follows it
([ADR-0035](adr/0035-let-projects-in-a-goal-linked-context-follow-it.md)): its threads go under
the goal and the project appears in the goal's tree marked 🗃️ (no ✕, as it is not on the line).
A goal that links the project itself always wins over a context link.

**All threads and unlinked** groups threads by goal and outside project and includes
an unlinked branch. Expand a group to see its threads and their children.
The optional tree shows the Workspace hierarchy.

**Work outside every goal.** A warning appears when the share of unplaced starts reaches
the configured threshold (`CCDB_CONSOLE_GOALS_UNPLACED_WARN`, default 30%) or the count
grew to three or more. A context alone counts as unplaced unless a goal links it.

**Start work from a goal.** Enter a title on the first line and optional notes below it.
The new thread carries the goal tag and uses its first linked project when available.

**The agent knows the goal.** While a Console conversation serves a goal (chosen, through its
project or through its parent), every turn carries a `[GOAL CONTEXT]` block beside the Workspace
brief: the goal's title, state and due date, done-when and why, the goals note and heading to read,
an excerpt of the goal's section, the linked projects' `overview.md` / `status.md` with milestone
progress, and what the parent conversation is doing. Like the Workspace brief it is filed under
activity, not the conversation, and moving the thread to another goal (or to "No goal") changes it
from the next turn. Threads that live in Discord or Teams do not get it. A
[goal session](goals.md#take-time-with-your-goals) gets a short reminder of its own rules instead of
both briefs.

**Thread placement.** Use the header picker to select a goal, choose **No goal**
to override inherited placement, or choose **Automatic** to remove the override.
The adjacent button opens the board. Secretary still reads the Goals API for unstarted tasks.

**Editing.** Use **＋ Add goal** or **Manage** to edit the note. Reaching the configured
limit prompts for confirmation. A conflicting edit reloads the board so you can review the
latest version before retrying. Renaming a goal preserves explicit thread placement.

Pins are unchanged: they order what you touch today; goals say what it is for.

API: `GET /console/api/goals`, `POST /console/api/goals` (`revision` and `op`: `add`, `update`,
`move`, `state`, `link`, `unlink`), `PUT /console/api/goals/config` (`note`, `limit`).
`GET /console/api/goals/attention?lang=en|ja` answers the goals that need the person as a board
with the Goals board's own actions.

<a id="goal-tree-preview"></a>

### Goal tree

The tree is the default for new note-backed dashboards. Existing [layout choices](goals.md)
still apply. Choose **🔄 Reconcile all goals** in **AI review and next steps**. Confirm to start the update
across all goals, even when a filter is active. Tap again to open the existing conversation.
**Thread activity and tools** contains the whole-tree check. Each pillar, context and folder
also has its own Check and Update actions. Updating an individual scope asks for confirmation.

- **🔍 Check** ([ADR-0043](adr/0043-check-the-goal-tree-for-notes-and-threads-that-disagree.md)):
  rules find where the notes and the threads disagree (📋 lists them without AI); the agent fixes
  the obvious ones and asks about the rest.
- **🔄 Update** ([ADR-0047](adr/0047-bring-a-goal-tree-scope-up-to-date-from-its-records.md)): when
  the tree shows a milestone or next step that is long past, the agent reads the notes of that
  scope, the threads bound to them, the repositories the notes name (read only) and recent daily
  notes, and rewrites what the tree reads — the `## マイルストーン` table (a row counts as done
  only with ✅), the next actions, `最終更新:` and the current position — from evidence only, with
  one log.md entry per changed folder. It reviews context tasks in `single-actions.md` and
  project summaries too. There is no fixed limit on the number of
  folders: when the list is too long for the brief, thread titles go first, then the threads, then
  everything but the folder paths. If the paths do not fit either, the brief says how many folders
  are missing and how to find them. The agent is told to report any omission. It writes only the notes; anything that needs a decision comes as
  one decision card with at most five questions. The other questions become dated 🧑 tasks in
  the notes of their projects, at most two per day, so they come up with the day's work
  (🔍 Check asks the same way). A scope with one folder is one agent. A scope with more than one — usually a
  pillar or the whole tree, and a context with even one project, because the context's own folder
  counts — starts as a manager in 👪 parent mode: it hands each project (or two
  or three related ones, at most 8 children) to a child thread that checks it one at a time —
  notes, then the repositories it names, threads and daily notes, never trusting the update date
  alone — and reports how it fits the goal; the manager then reviews each pillar against its
  done-when (missing or no-longer-needed projects, a realistic due date) and asks one card.

A check or update of a context or folder is filed under it. One of a pillar or the whole tree
belongs to no Workspace folder, because it writes the records of many projects. Threads that an
earlier version filed under one of those projects are released when the Console starts, with the
child threads that copied the place. A folder a person chose stays.

API: `POST /console/api/goals/tree/check` and `POST /console/api/goals/tree/refresh`
(`{"node": <id> | null, "title"}`); `GET /console/api/goals/tree` answers the open ones as
`checks` and `refreshes`.

## Optional Ebi Workspace

When Ebi Workspace has been explicitly configured and contains `02_Contexts`, Console shows
an **Ebi Workspace** navigation entry and a context/project picker. No guessed default vault
or installed plugin cache enables this integration. Console looks for the folder when it
starts. If you set up the Workspace later, open **Ebi Workspace** and choose **Check
connection**: it connects without a restart, or tells you what to fix. To switch a connected
Console to another folder, restart it. Detection order:

1. `EBI_WORKSPACE_NOTES_FOLDER` or `CLAUDE_WORKSPACE_NOTES_FOLDER` environment variable.
2. `${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/notes-folder` (absolute path in the file).
3. Those same variables in `~/.claude/settings.local.json` under `env`.

**Check connection** reads the two files again. A variable in the first step comes from the
environment Console was started with, so changing it still needs a restart.

The Workspace view reads project `status.md` next actions and context `single-actions.md`,
including nested contexts. Add, rename or check a task to update its original Markdown;
Console stores only the association (`workspace_path`), never a second task list. Updates
preserve unrelated sections, check a content revision to refuse stale edits, replace files
atomically, and record the change in the project's/context's log plus a link in the daily note.
Archived, someday, hidden and symlinked directories are excluded.

Each context and project can also be set to [anonymize its conversations](anonymize-contexts.md).

**Run with AI** starts a Console conversation associated with the task's context/project.
Starting work does not mark the task complete. The agent receives the paths of the applicable
Workspace instructions, source tasks and log and is instructed to read them and record the
outcome. Replies and child work retain that association. **Start work here** chooses the
context for the next capture; an existing conversation's picker can set its association too.

In Workspace and Focus, the task text determines what the agent is asked to do.
**🧑 Prepare only** asks for steps and checks. **⏳ Check status / draft reminder**
asks for a status check and an unsent draft. If both markers appear, 🧑 takes precedence.
Finishing either conversation leaves the original task open. Check it off yourself
when the work is done.

**Review handoff before finishing.** With Workspace available, manual completion opens
one dialog covering all selected threads. Check the linked
tasks, owners and earliest open deadline. **Unverified** means the Console could not
verify a link. Open the source notes to check for missing work. Choose **Go back** to
correct omissions or **Confirm and finish** to proceed.

To ask the agent to wrap up first, choose **Insert wrap-up prompt** in the relevant
thread’s section. The dialog closes without finishing any threads. The Console opens
that thread and appends an English request to its reply box. Choosing a child leaves
the parent’s draft intact. Repeating the action skips an identical request already
in the draft.

The request asks the agent to update Obsidian, verify CI and integration, preserve
uncommitted and untracked files and safely remove the thread’s worktrees before proposing completion.
You can edit the draft before sending it. Nothing is sent automatically.

**Finishing follows into the notes.** When a human marks an associated item done (the
✅ button, `e`, or bulk complete), Console checks off the one open task whose text equals the
item's note or title — the task a **Run with AI** conversation came from — and records it in
the log and daily note. With no such task it records the finished conversation in the log and
daily note only, leaving the task file (including its `updated:` date) unchanged. A task the
agent already checked is left alone, and an ambiguous match checks nothing. Reopen (or
Undo) unchecks a task finished this way. The response's `workspace` field reports the result,
and a failed update never blocks the finish. Finishing the open conversation also returns to
the list.

**Workspace work in Focus.** With the Ebi Workspace plugin installed, the 🎯 Focus view also
shows what the Workspace says to do now, ranked by the plugin's own goodmorning scoring
(priority × due date, stale projects, recurrence, follow-up dates): the first next action of each
active project, due follow-ups, and single actions. Each row can be checked off, re-dated (the
`📅` date is written into the line, before any `🔁` rule) or run with AI, with the same
revision checks and log/daily-note records as the Workspace view. **📝 Note** opens the row's
source note in the note viewer from its beginning, with the task's line marked; **✏️ Edit** starts
at that line. Today's `## 今日のプラン`
from the daily note appears as a folded card, and waiting-for entries whose follow-up date has
not come are listed beside the waiting threads. Plain `- item` bullets under a project's next
actions count as open tasks, as they do for goodmorning; checking one off writes `- [x] item`.

**Tell the AI what should become of a task.** Every one of these rows (ranked, stalled, waiting-for)
has **🤖 Tell the AI**: a box for a line such as "this is not my job, take it off my tasks", with
files pasted, dropped or picked. `Ctrl+Enter` / ⌘Enter sends. It starts a thread pinned to the
project or context through `POST /console/api/workspace/note/ask` with `"task": true`. Beside the
`[NOTE CONTEXT]` brief the agent then gets a `[TASK CONTEXT]` one: carry the instruction out in the
notes, do not mark a task done that the person merely does not own, and answer or ask back when the
words are a question or could lose information. You stay in the list. **🤖 Told the AI** above it
shows what you said, whether the agent is working or waiting for you, its answer, and a button to the
conversation, also after the task has left the list. It keeps the last eight for the browser tab. When
the agent finishes, the list is read again past the cache (`GET /console/api/workspace/plan?fresh=1`).

Console does not copy the plugin's scoring. It runs the installed plugin's
`scripts/workspace_scanner.py` in a separate isolated Python process (`python -I`) at most once
a minute and after every Console write. The plugin is found through
`EBI_WORKSPACE_PLUGIN_DIR` or Claude Code's `~/.claude/plugins/installed_plugins.json`;
without it this part of Focus is simply absent (`GET /console/api/workspace/plan` answers
`{"available": false, "reason": "plugin"}`). Follow-ups, waiting-for and lapsed deadlines
need plugin 2.4 or later; with an older plugin Focus shows the ranking and stalled projects
only. Console looks for the plugin when it starts and when **Check connection** connects a
Workspace. If you install the plugin after that, restart Console.

**Where a thread belongs is worked out, not asked for.** Choosing a context is not a step
the human has to take: a new thread starts unresolved, the Console binds it in the background,
and a person only corrects it. Every binding records how it was decided (`workspace_source`)
and why (`workspace_reason`), and a weaker source never replaces a stronger one:

| Source | Badge | Meaning |
|---|---|---|
| `pinned` | 👤 | A person chose it — in the picker, by confirming a guess, by starting from a Workspace task, or by choosing "No Workspace" (pinned without a path, which stops all guesses). |
| `recorded` | ✍️ | The session wrote that project's records. |
| `inferred` | 🤖 | Guessed from the conversation. |
| `heuristic` | 🧭 | An unambiguous working directory inside the Workspace (`cwd`), an explicitly labelled repository in `overview.md` (`repository`), a unique matching project name (`project`), or the parent's binding (`parent`). |

List rows show the badge with its reason on hover; the detail drawer adds ❔ for unresolved
threads, **✓ Confirm** to pin a guess, and **Change** — a searchable picker with recently used
entries, "No Workspace" and "Automatic" (which clears the binding so evidence decides again).
The capture box's picker applies to the next capture only and is never remembered.

`recorded` comes from the session transcript the CLI keeps on disk (Claude Code
`projects/*/<session>.jsonl`, Codex `sessions/**/rollout-*-<session>.jsonl` in the default
home): once a minute the Console reads only what sessions used in the last 14 days appended
since the last pass, and binds a thread to the entry whose `log.md`, `status.md`, `overview.md`
or `single-actions.md` it last wrote — with a write tool, or a shell command that names the
file with a write such as `>>`, `tee` or `sed -i`. Reading a record does not count.
A session whose writes are spread over five or more entries, with less than half of them in any
one, works across projects: its records bind it to none, and an earlier `recorded` binding is
removed, along with the copies its child threads took from it.

`inferred` costs no extra model call: when the background triage looks at a thread that no
person decided and whose session recorded nothing, its prompt also lists the Workspace
entries (path and the first prose line of each `overview.md` / `AGENTS.md`) and asks which
one the conversation is about. Only an answer that names a listed entry with confidence of at
least 0.7 binds the thread; small talk and one-off questions stay unresolved.

**Older threads are asked about once, in the background** ([ADR-0034](adr/0034-backfill-placement-of-older-threads-and-let-goals-hold-contexts.md)).
Triage only asks when a thread has new activity, so threads that finished before the guess
existed, or went quiet, would stay unplaced forever. A slow background pass (3 threads every
2 minutes, one model call at a time, the triage model) asks the same question about threads that
no person decided and no session recorded: open ones, and finished ones from the last 14 days,
that are bound to nothing, or only to a context that has projects inside it. A thread bound to a
context is asked with that context's projects listed first and moves only to a project. A sure
answer (0.7) is stored as `inferred`; a person's choice (`pinned`, "No Workspace", or a goal
chosen with the 🧭 chip) is never asked about or replaced. Each thread is asked once per state:
the `workspace_backfill` table marks it, and only new activity or a changed binding asks again.
`CCDB_CONSOLE_PLACEMENT_BACKFILL=0` turns the pass off.

A labelled
repository is written in `overview.md` as `repository: /absolute/path`,
`working_dir: /absolute/path`, or `- リポジトリ: ~/path`. Overview is available alongside
tasks; task changes are immediately visible in Obsidian because both use the same files.

**The project beside the conversation.** A bound thread's detail shows a folded 🗂️ section
with the entry's 📍 current state (`## 現在地`), open next actions to check off in place,
`## 連絡待ち`, the latest `log.md` entries and the other threads bound to the same entry. It reads
the Markdown through `GET /console/api/workspace/context?path=…` and refreshes every 30 seconds,
so an agent's edit to `status.md` appears while you watch. The `[Ebi Workspace context]` block the
Console appends to a prompt is folded in the conversation under a one-line note naming the
entry, so it is visible which context each message carried, including after a re-binding.

**Filter and group by context.** With a Workspace, every list starts with 🗂️ chips for the
top-level contexts it holds (plus ❔ for unresolved threads), combined with OR and remembered per
browser. **≡ By project** lists a bucket view under one heading per bound entry, unresolved last.

Through the API, `PATCH /console/api/items/{id}` with `workspace_path` pins it; with
`workspace_path: null` it returns to automatic, unless `workspace_source: "pinned"` is sent too,
which means "No Workspace". Clients cannot set any other source.

**Notes beyond the four Workspace files.** `GET /console/api/workspace/note?path=…` returns
any Markdown note under the vault root (text, revision, modified time) and
`GET /console/api/workspace/file?path=…` an image or PDF a note embeds (served with
`nosniff` and a sandboxing CSP; SVG is never served). Paths are vault-relative; `..`,
backslashes, NUL, symbolic links and hidden folders (`.obsidian`, `.git`, `.trash` …) are refused.

The owner decides what the Console must never show in
`${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/console-exclude.txt` — editable by hand or from the
Workspace panel (**🚫 Hidden notes**, `GET`/`PUT /console/api/workspace/exclude`). One pattern per
line: `folder/` matches a folder anywhere, `02_Contexts/x/` a folder from the vault root,
`*.private.md` a file name anywhere, `01_Daily/2025-*` a path from the root. An excluded note
answers exactly like a missing one, and is never listed, searched or linked.

**Note viewer.** `#note/<vault path>` opens any visible note full screen, rendered the way
Obsidian shows it: front matter as a folded properties table, `[[wikilinks]]` (with `#heading`
and `|alias`), `![[image]]` and one level of `![[note]]` embeds, `> [!type]` callouts, task
checkboxes, tables and code. Links resolve like Obsidian — a path from the vault root, then
relative to the note, then a unique file name, then the same-name file closest to the note —
on the server (`links` in the note response); unresolved links are shown dashed. Below the note,
**🔗 Linked from** lists backlinks (`GET /console/api/workspace/backlinks`, cached per file
modification time). Browser back/forward walk the notes you followed; Escape or **Close**
returns to the list. Following a link to a conversation or a board closes the viewer and shows it;
Back returns to the note. The Workspace panel's **Overview** and **status.md** open here.

**Finding notes.** `Ctrl+O` (⌘O) searches note names and `Ctrl+Shift+F` (⌘⇧F) searches inside
notes (every term required, first matching line shown); Tab switches between the two, ↑/↓ and
Enter open the hit, and **📝 Find a note** in the navigation does the same on a phone
(`GET /console/api/workspace/notes?q=…`, `GET /console/api/workspace/search?q=…`).

**Notes named in conversations.** In every message, vault paths (recognised by the numbered
top-level folders of an Ebi Workspace vault, e.g. `…/02_Contexts/x/log.md`, also as inline
code with spaces) and `[[wikilinks]]` become links into the viewer; wikilinks resolve through
`GET /console/api/workspace/resolve?link=…`. Code blocks are left alone, and a hidden or missing
note opens as "not found".

**Editing a note.** **✏️ Edit** in the viewer widens the panel to the window and shows the
Markdown source beside a live preview (tabs on a phone). Each pane scrolls on its own and the other
follows it: preview blocks carry `data-line`, their first source line, and positions between two
blocks are interpolated; `Ctrl+S` / ⌘S or **💾 Save** writes it with `PUT /console/api/workspace/note`
(`path`, `revision`, `text`, optional `log`). The write is atomic and moves the current
`最終更新:` line and a front-matter `updated:` to today. A note may keep one `最終更新:` line per past
update: only the one with the latest date moves (the first of them when several share it), and the
older lines keep their dates. If an agent or Obsidian changed the file since the edit began,
the server answers 409 with the note as it is now and the viewer shows a line diff: load the
version on disk, overwrite on purpose, or go back to editing. **Also record in the work log** adds a
line to the enclosing Workspace entry's `log.md` and the daily note. Leaving with unsaved changes
asks first.

The editor starts as a plain textarea and is replaced by **CodeMirror 6** as soon as its
vendored bundle (`vendor-codemirror.min.js`, ~420 KB, loaded on the first edit only) arrives:
Markdown highlighting, list continuation, search (`Ctrl+F`), undo history and `[[` completion of
note names. It runs in a shadow root so the Console's `style-src 'self'` CSP still holds; if the
bundle cannot load, the textarea stays. The bundle is built from `scripts/codemirror/`.

With CodeMirror loaded the editor opens in **live preview** (Obsidian-style): headings, emphasis,
inline code, links, `[[wikilinks]]`, quotes, bullets and task boxes are drawn in place and their
markup shows only on the lines holding the cursor; a task box toggles `[ ]` ↔ `[x]` on click. It
only decorates the text, so a save sends exactly what was typed. **⇆ Source and preview** switches
to the side-by-side layout (and **👁 Live preview** back); the choice is kept in `localStorage`
(`ccdb.noteEditMode`). Images are drawn too: `![alt](path)` relative to the note's folder (as
Obsidian reads it) and `![[name.png]]` by the server's link resolution, both served by
`/workspace/file`; the reading view resolves `![alt](path)` the same way. Syntax colours are a dark
palette on the Console's variables — CodeMirror's default style is made for a white page.

**Talking to the AI about a note.** **🤖 Ask AI** in the viewer opens a conversation beside the
note: the note on the left, the messages on the right (below the note on a window up to 900 px wide).
The person writes what happened or how the note should change (`Ctrl+Enter` / ⌘Enter or **Send**;
files can be pasted, dropped or picked), and `POST /console/api/workspace/note/ask` (`path`,
`revision` — the one on screen —, `text`, optional `about` and `files`) starts a new thread:

- the person's words are the thread's first message (titled `📝 <note>: <first line>`);
- beside them, never as their words, the agent gets a `[NOTE CONTEXT]` brief: the vault-relative
  path and file of the note, the revision the person was looking at (and the current one if it has
  changed since), the line the note was opened for (`about`, quoted), and the instruction to bring
  this note up to date, to touch other notes only when the request needs it, and to read the note
  again right before writing because someone may be editing it;
- the agent is asked to write note edits to the notes folder itself, as the Console's own save does,
  instead of a separate worktree, and to leave committing to the folder's own saving. An edit
  delivered through a queue would show up a minute or more later;
- the thread is pinned to the closest Workspace entry holding the note (project, then context) with
  `workspace_source: "pinned"`, `workspace_reason: "note"`, so it also gets the usual
  `[EBI WORKSPACE CONTEXT]`. A note outside every entry starts an unbound thread.

The pane then shows that thread: its messages, what the agent is doing now, and whether it waits for
an answer. The next message continues it (`item` in the same request; only a thread this note started
is accepted). The menu at the top picks another thread of the note or **New conversation**, and
**↗ Open** (`#focus/<id>`) goes to the full thread, which is also where decision cards and message
buttons are answered. Which threads a note started is kept in the `note_threads` table (work-item
database, created on first use). With the pane closed, the viewer lists them above the note —
running first, at most five — with **↗ Open** and **Continue**.

While the note is open, the viewer polls `GET /console/api/workspace/note/threads?path=…`
(`revision`, `threads`) every 2.5 seconds while one of its threads runs or for two minutes after a
message, every 30 seconds otherwise, and not while the tab is hidden. When the revision changes —
whoever wrote the note — the viewer redraws it in place, keeping the scroll position and whatever is
being typed in the pane. The updated parts are marked in green, and **✨ Show the updated parts**
goes through them. While the person is editing the note by hand it is not redrawn: the pane says so,
with **Reload** (a toast if the pane is closed), and saving over it shows the usual 409 diff.

Sending with unsaved edits is refused with "save first": the agent reads the file, so it must see
what is on screen. An editor without changes is closed when the message is sent.

**Notes a thread changed.** Under a conversation, **📝 Notes this thread changed** (folded, read
when opened) lists the vault notes its session wrote — found in the session transcript like the
✍️ binding, widened to any note under a numbered top-level vault folder — each with a diff from
the vault's last recorded revision before the thread started to the file on disk now (so it also
includes other edits made meanwhile, which the panel says). New notes show in full; excluded,
hidden and unchanged notes are left out. `GET /console/api/items/{id}/notes`.
When a [delivery queue](workspace-delivery.md) brings notes into the folder, a note whose update has
not arrived is marked **⏳ waiting** or **⚠️ needs a look** and shows the change that is on its way.
An unsaved edit to the same file can hold an update back for hours. The Console reads the queue and
never moves anything in it. A folder without a queue shows no marks.

The renderer is markdown-it (HTML in notes disabled) with small Obsidian plugins, sanitised by
DOMPurify into a DOM fragment. Both are vendored single files (`vendor-*.min.js`, licenses in
`static/THIRD_PARTY_LICENSES.md`) and are loaded only when the first note is opened, so the
Console itself still has no build step and no runtime dependency.

Authenticated API routes:

- `GET /console/api/workspace` — availability and contexts/projects/tasks with revisions.
- `POST /console/api/workspace/connect` — look for the Workspace again if none is connected. Answers
  `{"connected": true}`, or `{"connected": false, "reason": …}` with `source` (where the folder is
  set) and `folder` when known. `reason` is `not_configured`, `unreadable`, `not_absolute`,
  `missing_folder` or `not_a_workspace` (no `02_Contexts`).
- `GET /console/api/workspace/document?path=…&name=…` — a supported Workspace document.
- `POST /console/api/workspace/tasks` — add a task (`path`, `revision`, `text`).
- `PATCH /console/api/workspace/tasks` — edit a task (`path`, `revision`, `line`, `text`/`done`).
- `POST /console/api/workspace/handoff` — read the task evidence for a batch of item IDs (`ids`). Before manual completion, the Console shows linked rows, owners, the earliest open deadline and related goals. A Workspace conversation asks the agent to include `<!-- ccdb:ITEM_ID -->` on new or explicitly handed-off task lines. The preview also recognizes a unique task launched from its original note text. Unverified means no matching evidence was found or the preview was unavailable. It does not mean there is no work left. Go back to correct omissions. Automated completion does not show this dialog.
- `POST /console/api/workspace/run` — start the current open task (`path`, `revision`, `line`).
- `POST /console/api/workspace/note/ask` — ask the AI about a vault note (`path`, `revision`,
  `text`; `item`: continue a thread the note started; `about`: the line it is about; `files`;
  `task`: `true` when said about a task in the Focus list).
- `GET /console/api/workspace/note/threads?path=…` — the note's revision and the threads it started.

Mutations use the same authentication and CSRF checks as other Console actions. Workspace
paths are relative to `02_Contexts`; arbitrary files and traversal are refused. A stale
revision returns 409 so an Obsidian edit cannot be silently overwritten.

### Customer reply drafts stay pending

A drafted customer answer is still human work: reviewing and sending it are separate from
creating the text or attachment. The agent's finishing instructions require review/action
until delivery is evidenced and prohibit autonomous completion of Teams Channel Exporter
threads, including later turns. Humans can explicitly complete them from the Console.

The inbox classifier receives the current request as well as the final reply. Recognized
Teams Channel Exporter request envelopes bypass model classification and stay waiting;
other customer drafts are classified with an explicit instruction not to infer delivery.
This preserves the exporter's final-reply-body-only format. Existing done markers are not
changed retroactively, and the request-envelope check does not persist provenance across
turns; the agent instruction covers that case.

### Discovering Workspace

When no Workspace is configured, Console offers a dismissible introduction with an official
purchase link. The menu entry remains available after dismissal. Configured installations
show their tasks instead. If you already have Ebi Workspace, set it up on the machine running
Console and choose **Check connection** in the introduction. The introduction makes no external
requests until the user opens the sales link; it does not install or buy anything automatically.

### Thread links

Use **Copy thread link** in the conversation header to copy a shareable Console URL.
The URL contains the work-item ID, without authentication parameters. Paste it into
a message, or write `[thread title](/#focus/t123)` using the actual thread ID.
In a message, a link to a conversation on the board shows as a chip with its current title and status.
Same-instance links open inside the current Console tab; browser Back/Forward work.
A child link opens that child's family view with direct replies still opt-in.
External links keep opening in a new tab. Missing or inaccessible targets show a
notice rather than silently opening a different conversation. Links do not grant
access: the recipient still needs access to this Console instance.

Agents receive the link format and the existing `/api/search?q=…&body=1` lookup
in their run context, with instructions to use verified IDs only. That search
can find stored session summaries and local Claude transcripts; it does not make
all external message histories searchable.


### When a conversation is a next-move candidate

An open or recently active conversation is not automatically work for the person. Automatic
triage separates `needs_human` (a concrete outstanding human action) from `ready` (whether it
can be done now). Acknowledgments, settled questions, background advice and optional future
follow-ups do not create tasks. Continuing conversations remain accessible in other lists.

A thread enters Focus only with a current triage result that explicitly confirms such an action
and names it, or a current human readiness override. Old results and untriaged threads stay out
until re-evaluated. Captured tasks still work without a model. Running and queued work cannot
be recommended. The guide also rechecks the latest board before displaying a candidate.
The prompt version changes once to re-evaluate older guesses; no tasks are completed or archived
as part of this change, and pin choices are preserved.


### Putting a decision off: Later and Hold

A decision card has two buttons for "not now":

- **Later** (後回し) only changes the order. The card moves to the end of its own list (Decide
  now or To review) and still counts as waiting on you. Cards put off this way stand in the
  order you pressed the button, after every other card, whatever their deadline; pressing it
  again sends a card behind the others once more. With more than three cards the end of the
  list is behind **Show n more**.
- **Hold** (保留) takes only that request out of the list and into the secretary home's
  **On hold** section at the bottom. It stays unanswered; no reply is sent and the conversation
  is not finished or snoozed as a whole. Press **Restore** (戻す) there to return it to its
  normal place. A hold has no automatic expiry. Cards put off before the two buttons were
  separated are on hold.

Both are stored on the server, so they survive reloads and are shared across devices.

Other requests in the same thread stay active. A thread whose open requests are all on hold
is not recommended as the next move or listed as waiting without an explanation. Restore
reactivates its request; the normal readiness and eligibility checks still apply. A newly
submitted request is active and in its normal place even if it replaces one with the same key
that was on hold or put off.

`POST /console/api/items/{item_id}/decisions/{request_id}/later` moves a card to the end.
`POST /console/api/items/{item_id}/decisions/{request_id}/defer` accepts
`{"deferred": true}` (hold) or `{"deferred": false}` (restore). Both return `{"changed": n}`.
The same Console authentication, CSRF protection, visible-thread scope and exact request ID
checks apply as for Dismiss. History and the request's open state are preserved.
