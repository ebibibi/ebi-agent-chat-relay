# Changelog

Last updated: 2027-01-02

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Choose the AI of your private jobs**: a job whose file says `uses_ai = true` is listed under
  🗓 Schedules → ⚙️ AI of your jobs, and check details. See
  [Jobs that use an AI](docs/private-jobs.md#jobs-that-use-an-ai) (#2884).

### Removed

- **The job list of an external scheduler** (`CCDB_AUTOMATION_JOBS_URL`): the Console shows its own
  jobs only. The setting is ignored, stored AI choices keep working, and jobs can move to
  [private job files](docs/private-jobs.md) (#2884).

### Fixed

- **Automatic conversation titles on a busy computer**: the title helper now gets 90 seconds instead
  of 30. Before, a slow start could pass the limit, and the conversation kept its first line as its
  name. Contributed by @hanaseleb (#2869).

## [6.3.0] - 2027-01-02

The main addition is scheduled work: for the AI, for your own commands, and standard jobs, all on one
🗓 Schedules screen. See the [release notes](docs/releases/v6.3.0.md) for what behaves differently,
upgrade and rollback. This version also collects the changes of the 6.2.x releases.

### Security

- **Anonymized conversations with Codex on a computer with several users**: the secret of the local
  relay is no longer in the arguments of the Codex process, which other users can read.
- **A name that reaches over the edge of a mail address** is now replaced together with the address.
  Before, words next to such an address could stay readable, with Codex and in some cases with
  Claude Code.

### Added

- **A skill for schedules comes with the relay**: `/relay-schedules` teaches an agent to register,
  change and pause scheduled work, to write a prompt that works without the earlier conversation, and
  to find out why a run failed. Claude Code and pi load it at every start without touching your own
  skill folders; other backends read it at `GET /api/skills/relay-schedules` (#2778).
- **🗓 Schedules in the Console's menu**: one screen for everything that runs by itself, with what
  runs next, every schedule, and all results with a link to their conversation. Create work for the
  AI from a template or from a conversation, edit, pause, resume, run it once or delete it. The menu
  counts failures nobody has checked, and the results can be narrowed to the AI's own, to external
  jobs or to failures. Built-in routines and an external scheduler's jobs are in the same list.
  **⚙️ Automation** moved there from the menu. See [Schedules](docs/schedules.md) (#2751).
- **Run your own commands on time.** Put a command in a private `*.toml` file and the relay runs it
  at clock times, on weekdays or days of the month, every few minutes or days, with a time limit,
  retries and one log per run. `ccdb jobs serve` runs them outside the Console, so updating it does
  not stop a long job; `ccdb jobs health` tells a monitor when nothing runs them, and
  `ccdb jobs check` prints the next runs without running anything. `ccdb jobs status --json` says
  what is running before you restart the machine, and a stopping `ccdb jobs serve` lets jobs finish
  first. A run that would start too late can be skipped. A failure also raises the core event
  `job.failed`, so an agent can investigate it. Nothing changes until you add a file
  ([private jobs](docs/private-jobs.md), ADR-0061, #2847).
- **Private jobs on 🗓 Schedules**: your own commands are listed by group, with failures, running and
  paused jobs counted in each heading. Pause, resume, run or stop one, and read the log of a run while
  it goes on. A broken job file or a stopped engine is explained at the top. What a job runs is still
  decided only by your files (#2853).
- **Standard jobs on the Schedules screen**: the jobs that come with the Console have a group of
  their own. **File notes** is listed for everybody. With a version of Ebi Workspace that supports
  it, switch it on right there, without environment variables or a restart; without one, the screen
  says what the job does and what it needs. See
  [Standard jobs](docs/schedules.md#standard-jobs) (#2848).
- **Do I need a server?** [Keep schedules running](docs/always-on.md) compares your own computer, one that
  stays on and a cloud server, with commands to start the Console by itself on Linux, macOS and
  Windows, and to stop it again. The Schedules screen says that work runs only while the computer
  is awake, and links there (#2751).
- **What happens to a permission question when nobody is there** is now explained for
  [schedules](docs/schedules.md#permissions-when-nobody-is-there), with the setting for Claude Code and
  the write access Codex needs for File notes. The guide to permission modes wrongly said that
  commands are always rejected; they are asked about first (#2751).
- **A scheduled task that keeps failing asks whether to pause it.** After three failed runs in a row
  the Console shows one card with what the task does and why each run failed. Only your tap pauses
  it, and no agent runs for the answer. See [Schedules](docs/schedules.md#a-task-that-keeps-failing).
  Suggested by @hanaseleb (#2861).
- **A link to another conversation reads as a chip in the Console.** `/#focus/t…` (or the same
  Console's full URL) in a message shows that conversation's status icon, its current title and its
  status, and follows the board as they change. Tapping it opens the conversation in place. A
  conversation that is not on the board stays a plain link; code keeps links as text.
  Contributed by @hanaseleb (#2863, #2862).
- Open the shield in a local anonymized conversation to inspect the last accepted request
  for up to ten minutes. Add names to a context dictionary in the local Workspace panel.
- Claude Code shows when the first local inspection takes time. Concurrent starts reuse
  completed checks, and the first inspection gets extra time before the turn times out.
- **No conversation is left without a next step.** When a turn ends without a card, a completion
  candidate or anything that resumes the conversation, the relay asks the agent once what is next,
  and then sends you a card. It never completes a conversation by itself, and it does not touch
  conversations that stopped before the upgrade. Works on Discord, Teams and the Console;
  `CCDB_SETTLE_TURNS=0` turns it off. See [How a turn ends](docs/turn-endings.md) (#2789).
- **⏳ Waiting to resume automatically says why, and when.** Conversations with an enabled scheduled
  task show its next run. Reserved restarts and child threads that will report count too (#2789).
- **Fluent icons and clearer messages** in the Fluent 2 appearance preview: the Console's own menu and
  status symbols are drawn as bundled one-colour icons, chat names carry a person or robot icon, and
  your own messages have a yellow bar at the left. Emoji in titles and messages stay as written.
  Contributed by @hanaseleb (#2705, #2706, #2702).
- **Settings in the Console's menu**: the entries that are set once and rarely touched fold under one
  **⚙️ Settings** entry at the bottom of the menu, so the views fit without scrolling. Inside, the
  AIs come first (the default AI, then the child AI) with the running limit (− / +), then parent
  mode and notes after Done; notifications and web push; list updates and single-key
  shortcuts; switches, development preview and social destinations; passkeys; and
  About last. The ▸ beside Settings is larger so it reads on a phone. It is closed
  by default and remembered per browser. **List updates** now says its state (**on** / **paused**),
  and a folded Settings entry shows ⏸ while the list is paused and 🧪 On while a development preview
  is on. Contributed by @hanaseleb (#2727, #2704).

### Changed

- **A job that repeats every minute no longer fills Results.** Without a filter for one schedule,
  consecutive runs of a built-in routine with the same outcome are shown once, as the latest (#2848).
- **The reply box's night-instruction template button is now 🌃, not 🌙.** The 🌙 beside the capture
  box starts the night shift and sends after a grace period; the one beside a reply box only fills in
  a template. Both looked the same; now only the one that sends is a moon. Contributed by @hanaseleb (#2812, #2813).

### Fixed

- **The relay works on Windows again.** Since 5.2.69 it ended at the start with `No module named 'pwd'`,
  and since 6.0 `git clone` and `git pull` stopped with `invalid path`, because three demo files had a
  colon in their name. Claude Code, Codex and pi installed with npm now start without extra settings;
  before, only a Claude command written with its `.cmd` extension did. A test installs the Console on
  new Linux, macOS and Windows machines for every pull request (#2872).
- **A deadline without a year, such as 12/30, is late just after New Year** instead of a year ahead,
  on the Console's task and goal lists (#2854).
- **✏️ Another answer** under a decision card's unfolded **More** opens its box right there, ready
  to type in. It used to open above the detail, out of sight.
- **Automatic conversation titles** now follow new Console captures even without Discord.
  Manual titles stay protected and retitle progress survives restarts. On Discord, only threads the
  relay opens from a person's message after this upgrade are retitled; existing titles stay as they
  are. Contributed by @hanaseleb (#2822, #2821).
- **Goals screen: a mouse click on the capture box keeps the Ebi Workspace picker open.** It
  unfolded above the box and folded right back, because the box moved under the pointer and the
  click landed outside it. Contributed by @hanaseleb (#2825, #2824).
- **A Console turn that hangs before its agent starts no longer blocks the conversation.** The live
  view shows which step it is on, **Stop** and interrupting relays work before the agent responds,
  and a start with no answer for five minutes ends as failed so the next reply runs. Waiting for a
  free session slot or a reserved restart does not count. Contributed by @ivan-magda (#2823, #2628).
- **Opening Settings no longer narrows the Console's menu** where scrollbars take room, as on
  Windows. The menu keeps a thin scrollbar gutter, and the product name stays whole beside it.
  Contributed by @hanaseleb (#2811, #2810).
- **Night shift panel**: it no longer lists every thread ever handed over. The countdown and the
  cancel button stay in view, each row shows how its thread is doing now, and tapping 🌙 again with
  an empty box shows the current shift instead of handing over more (#2802).
- **Console setting pickers close when you dismiss them right after opening.** Escape or a click
  outside was ignored for a moment, and a picker closed in that moment left Escape blocked in the
  rest of the Console (#2768).
- **A completion candidate or an open question survives turns nobody started** on the Console: a
  wait's result, another session's message and a restart no longer clear it. Your reply does (#2789).
- **A turn that broke off is shown as failed.** An agent process that went away without a result left
  the conversation looking finished, and a scheduled run was recorded as a success (#2789).
- **Upgrade notices are finished after their restart**, on every frontend, instead of staying open
  on the Console (#2789).
- **On a phone, a decision card's answer field stays in sight with the keyboard up.** The thread's
  head, family list, notes and composer filled the visible height, so the conversation and the
  card's field in it shrank to nothing. They now step aside while the field is typed in, and the
  card's own buttons keep the focus so a tap lands. Contributed by @hanaseleb (#2731, #2730).
- **On a phone, the note field under a decision card's opened detail no longer touches the buttons.**
  Contributed by @hanaseleb (#2723).
- **A note typed on a decision card is the value a choice asks for.** Typing in the note field and
  then tapping a choice that asks for text or a number opened a second field for the same text.
  One tap now sends the note as that value; date and time choices, and a number choice whose note
  is not a number, still open their field. Contributed by @hanaseleb (#2733, #2732).
- **A decision card's own buttons work while its note field has the focus.** In Safari, tapping
  **✏️ Another answer**, a choice marked ✎ or **More ▾** after typing in (or just tapping) the
  card's note field showed nothing: the card was kept as it was to protect the field being typed in.
  The tap now releases that field first, and the note's text stays.
  Contributed by @hanaseleb (#2755, #2754).

## [6.2.0] - 2026-12-30

The main addition is anonymized conversations with Codex. See the
[release notes](docs/releases/v6.2.0.md) for limits, upgrade and rollback. This version also collects
the changes of the 6.1.x releases.

### Added

- **Anonymized conversations with Codex**: anonymization now covers Codex as well as Claude Code. It
  uses your ordinary ChatGPT sign-in; no API key is needed. Files, command output and program calls
  are covered, and real names are put back in the answer. Images, subagents, plugins and other
  connections are off in these conversations. See [Codex](docs/anonymization.md#codex) (#2597).
- **Results of scheduled AI tasks**: every run is recorded with its status, duration and
  conversation, and `GET /api/tasks/{id}/runs` lists them. `/api/tasks` also accepts `weekdays` and
  `run_at` (once, at a date and time), and `channel_id` is optional. Agents are now told how to
  register a schedule when you ask for one. An external scheduler can report its jobs' next run and
  results. See [Schedules](docs/schedules.md) (#2751).
- **Pause list updates**, at the top of the Console's menu, keeps the list from reordering while you
  read it. A notice says when changes are waiting, and the open conversation still receives messages.
  It is off by default and applies to one tab until it is reloaded.
  Contributed by @hanaseleb (#2681, #2659).
- **Fluent 2 appearance** (development preview) gives the Console a neutral dark palette, consistent
  corners and clearer selection. It is off by default and applies to everyone on the server.
  Contributed by @hanaseleb (#2705, #2701).
- **Tell the AI what to do with a Workspace task, from its row**: each task under **From Ebi
  Workspace** in Focus has **🤖 Tell the AI**. Write a line such as "this is not my job, take it off
  my list", attach files if needed, and the AI updates the notes or asks back. You stay in the list,
  where its progress and answer show (#2652).
- **The thread beside draw.io**: sending a change request from the draw.io editor opens its thread
  on the right (over the whole width on a phone), and a **Thread** button folds it away and back.
  It is the Console's own thread pane, so you can read the AI's answer and reply without closing
  the diagram. The request box now sends with Ctrl/Cmd+Enter; Enter is a newline.
  Contributed by @hanaseleb (#2578, #2613).

### Changed

- **The Console language is switched at the top of the menu.** A **JA | EN** toggle beside the name
  shows the current language and replaces the selector at the bottom, which was out of sight on a
  phone. Contributed by @hanaseleb (#2711, #2708).
- **The reply buttons on a phone sit together on the right**: 📎 🌙 📄 and **Send** form a 2×2 block
  beside the text box, and 📄 is now available there. The box is wider (210 to 258 px on a 390 px
  phone), and **Send** keeps its size while sending. A phone in landscape keeps the single row.
  Contributed by @hanaseleb (#2688, #2669).
- **Ask AI is no longer repeated in an open thread's header** (development preview): the
  thread already has its own reply box, so the second button only took room beside the title.
  **Ask AI** stays in the list header and on **Alt+Q**. Contributed by @hanaseleb (#2668, #2671).

### Fixed

- **A one-time task no longer runs again after a failure.** When its run failed or its conversation
  could not be opened, it stayed on and repeated a day later. It is now used up when it starts,
  also when a restart cuts it off (#2764).
- `POST /api/tasks` refuses an interval of zero or less, which could stall the scheduler, and
  times that are out of range (#2764).
- **An anonymized conversation counts a known person once in an approval line.** When the detector
  reported `決裁は` together with a name the table already had, the whole phrase got an alias of its
  own, so the model saw one more person. The name now keeps its alias and `決裁は` stays readable.
  Contributed by @ivan-magda (#2734, #2598).
- **The Console bearer token no longer reaches the agents.** A relay with `CCDB_CONSOLE_TOKEN` set
  passed it on in the environment of every CLI it started, so an agent could act in the Console as
  a signed-in person. It is now removed like the relay's other credentials.
- **Console text, control borders and keyboard focus rings are easier to see** on the dark
  background: text now has a contrast of at least 7:1 and control borders at least 3:1 in the
  checked screens. CI checks the text contrast in a browser. Contributed by @hanaseleb (#2678, #2675).
- The Claude Code hooks in this repository work in any checkout. They contained the path of one
  machine, and the formatter never received the edited file (#2371).
- **A thread keeps its project when one shell line holds several commands**: a line such as
  `git add 02_Contexts/A/B; sed -n 3p 02_Contexts/A/B/log.md` was read as one long folder name, so
  the thread was filed under the parent context `A` instead of the project `A/B`.
- **The Console's list works with the keyboard and a screen reader**: each thread title, checkbox
  and fold arrow is its own control, and thread status, **Stop** and the pane dividers have names
  and values. `j`, `k` and Enter work as before; **Single-key shortcuts** in the menu turns the
  one-letter keys off. Contributed by @hanaseleb (#2679, #2676).
- **Check connection** on the Ebi Workspace page connects a Workspace you set up after the Console
  started, without a restart. When it cannot connect, it says why and which setting to fix. It
  used to do nothing until the next restart (#2368).
- **The Console no longer slows down while several conversations run.** Deciding whether a
  conversation is anonymized read every Workspace note again each time; it now reuses what was
  read until a note changes (#2634).
- **The Console stays quick when many conversations are related.** Deciding whether one is anonymized
  looked at its relatives again for every path that leads to them, thousands of times when several
  conversations share a session; each is now looked at once (#2648).
- **Buttons, checkboxes and fields in the Console are easier to hit**: at least 24 px on a computer
  and 44 px on a phone. Mostly the space around them grew, so list rows are a little taller.
  Contributed by @hanaseleb (#2680, #2677).
- `ccdb start` without a `.env` file now also shows how to start only the Console
  (`ccdb start --mode console`), which needs no `.env`. A missing `--env` file is reported as a
  wrong path (#2369).
- **The menu on a phone can be closed**: it has a ✕ button, and a tap on the dimmed area beside it
  closes it instead of opening the thread underneath. Contributed by @hanaseleb (#2690, #2689).
- **The capture row on a phone**: the 🛡️ anonymize button under the capture box is now an icon
  (its name stays in the tooltip and for screen readers), and the options beside the buttons
  never get narrower than their widest label. On a 390 px phone the 📎 button used to cover
  "Pin"; buttons that do not fit now move to the next row instead. 📎, 🌙 and 🛡️ are one size
  now; 📎 used to be the largest. Contributed by @hanaseleb (#2629, #2630).
- **The close button of an open conversation points right** in the Console while the conversation
  sits beside the list, so it reads as "close this pane". Full screen on a phone it is still **←**
  (back). Contributed by @hanaseleb (#2562, #2561).
- A review card with nothing attached can be answered inside its own thread. It used to show only
  **Open the thread to check**, which reopened the thread already on screen, so a tap did nothing.
  Contributed by @hanaseleb (#2563, #2566).
- When a port is already in use, `ccdb start` names the port, what needs it and the setting that
  changes it, instead of ending in a traceback (#2370).
- `ccdb anonymize install` prepares its Python environment before it downloads about 3 GB of models,
  so a missing system package (`python3-venv` on Debian and Ubuntu) shows at once. Running it again
  after installing the package now repairs the half-made environment. The guide lists the package.
  Contributed by @ivan-magda (#2623, #2617).
- `ccdb anonymize status` and the Console no longer call a half-finished detector installation
  ready. They say that it is incomplete and to run `ccdb anonymize install` again.
  Contributed by @ivan-magda (#2638, #2624).
- **Anonymization keeps a Japanese name's number when only its spacing changes**: `諸星 あかり` after
  `諸星あかり` is now written `person-001-alt2` instead of getting new numbers, and the spaced form is
  hidden even if the detector misses it. Names with a family or given name of one character
  (`林 太郎`) still get separate numbers. Contributed by @ivan-magda (#2658, #2616).
- **Anonymization hides the whole name in `林　太郎`**: with a full-width space, a family or given name
  of one character stayed readable next to the alias. It is now hidden, also when the detector
  reports words around the name. Contributed by @ivan-magda (#2667, #2662).

## [6.1.0] - 2026-12-27

The main addition is anonymized conversations. See the [release notes](docs/releases/v6.1.0.md) for
limits, upgrade and rollback. This version also collects the changes of the 6.0.x releases.

### Added

- **Anonymize a whole Claude Code conversation** (optional, off by default): a relay on your computer
  replaces names in everything that goes to the model, including files, command output and tool
  arguments, and puts them back in the answer. A CPU-only detector finds the names; install it with
  `ccdb anonymize install`. When it cannot protect a conversation it refuses to run it. Limits and
  setup: [docs/anonymization.md](docs/anonymization.md) (#2592).
- **🛡️ Anonymize by context**: turn anonymization on for a context or project once, and every
  conversation started there is anonymized. The capture box says on or off, and why, before you
  send; each conversation shows the same and can be switched, also with `/anonymize`. A conversation
  keeps it when it moves, its children, forks and resumed sessions get it too, and the relay's own
  model calls (titles, triage and more) follow it. If it cannot run, nothing is sent. Off by default
  ([guide](docs/anonymize-contexts.md), #2593).
- **📝 Open the note** on the Secretary's goal tasks shows the task's note with the AI beside it.
  Write what happened ("this is already submitted") and the note is redrawn within seconds of the
  AI's edit, with the updated parts marked, or edit it yourself. **✓ Complete** is now on every goal
  task, also those waiting for someone else. **🤖 Ask AI** in the note viewer opens the same
  conversation instead of a one-off request box (#2528).
- **⏱ Load times** under **ℹ️ About this Console** shows how long opening the Console takes, day by
  day, and which API routes are slow. Every Console API answer carries a `Server-Timing` header and
  slow ones are logged with the time the event loop was blocked. Only numbers and route patterns are
  recorded, never titles, ids or content (#2532).
- **🧭 Take time with your goals** on the Goals screen opens a quiet conversation about the goals
  themselves. Only that conversation is on screen. The AI asks one question at a time, changes only
  the goals note and only wording you agreed to, and sets everything else aside instead of starting
  it. The relay refuses child threads from it (#2517).
- **🤖 Let the AI check and complete** on stopped threads and completion candidates: an AI reads how
  each thread ended, completes the ones with nothing left and lists what is left in the others,
  with the next step. Running, waiting or undecided work always stays open, and **Reopen** takes
  one or all of the completed threads back (#2515).
- **🧭 Goals that need you now** leads the Goals screen and appears on the Secretary home: up to
  three goals that stopped, passed a date, finished their work or miss something, each with the
  reason and one step to take. It works by fixed rules without AI, with or without a goals note.
  **Later** puts a goal off until its facts change. Goals kept by the Console alone get an
  optional due date and follow their conversations (#2449).
- **Note updates still on their way** are visible: **📝 Notes this thread changed** marks a note as
  waiting or stopped for a look and shows the change, and Goals says how many updates have not
  reached the notes and since when. Folders without a delivery queue look the same (#2450).
- **🃏 Confirm one by one** beside **Complete all candidates**: go through completion candidates
  full screen, one at a time. Each shows your last request and the end of the agent's answer, with
  a hint when it still asks something, linked TODOs still open and the children that finish with
  it. **Complete** (`→` or swipe right) brings up the next one at once; **Later**, **Keep going**
  and **Undo** are one tap each (#2350).
- A **Kanban** layout for the work lists, under **🧪 Development preview** and off by default.
  Columns follow status, project or goal; a card opens the same conversation and moving it changes
  nothing. Contributed by @hanaseleb (#2338, #2339).
- **Ask AI**, under **🧪 Development preview** and off by default: a window (header button,
  **Alt+Q**) for a short question to Claude, Codex, pi or agy, picked with the usual AI picker.
  It shows the AI asked and the seconds waited until the answer arrives, and the next question can
  be typed meanwhile. Nothing is stored; **Continue in a thread** starts a conversation with that
  AI. Contributed by @hanaseleb (#2512, #2511).
- A **compact phone header**, under **🧪 Development preview** and off by default. AI usage, search
  and the filter become icons on one row and the capture box shows one line until tapped, so at
  390×844 the list starts at 118px instead of about 440px. The 📊 icon turns red while a backend is
  at its limit or a CLI needs signing in, and yellow while one is nearly used up.
  Contributed by @hanaseleb (#2397, #2398).
- In the Kanban preview, **✅ Done** and **💤 Tomorrow** on the card, **Section** columns that put the
  sidebar's work lists side by side, and **Select all** on a column. A long due date no longer
  squeezes the title. Contributed by @hanaseleb (#2453, #2466).
- **draw.io diagrams**, under **🧪 Development preview**, off by default and only with
  `CONSOLE_DRAWIO_ORIGIN` set to an editor you host. Open a delivered or vault `.drawio` file, save
  it after a revision check, ask the thread's AI to change one shape and watch the update move.
  Contributed by @hanaseleb (#2508, #2505).
- **Hold** on decision cards and on stopped-thread cards, for taking a card out of the list. A
  decision stays under **⏸ On hold** until you restore it; a stopped thread returns at 9:00
  tomorrow. Cards you had already put off are under **On hold** (#2407).

### Changed

- **⚡ The Console opens and refreshes faster with a long history.** The board computes again only
  the items that changed, the home view shows recent items before it asks for the finished ones,
  the goal placements are sent only when they changed, and a slow page no longer holds up the
  board (#2531). A refresh no longer waits for new goal placements, nor the AI usage strip for its
  probes: the last ones are shown while new ones are fetched (#2579).
- **The Goals screen and the Secretary home open faster** on a large board. Goals, the goal tree and
  its check are computed again only when the board items, the notes or the date they are made from
  change, and requests that overlap share one run (#2533). Where each thread is placed is kept the
  same way, and listing the notes for links takes a fraction of the time (#2555).
  Thanks to @ivan-magda, who independently proposed the same approach first (#2549).
- **🔄 Update** and **🔍 Check** on the goal tree ask at most five questions in their decision card.
  The others become dated 🧑 tasks in the notes of their projects, at most two per day, so they
  come up with the daily work instead of all at once (#2457).
- **Social destinations** are kept by the server instead of one browser, so the networks,
  languages and instructions you saved last are ready on every device. Choices already saved in a
  browser carry over (#2414).
- In the **AI usage strip**, red now means only that a backend cannot take work: a window at 100%, or
  refused until a set time. One that is nearly used up (80% or more) is yellow with a ⚠️ and still
  usable. Contributed by @hanaseleb (#2502, #2501).
- **Later** on a secretary card now only moves it to the end of its list. It used to take the card
  out of the list, where it was easily forgotten (#2407).

### Fixed

- The anonymization inspector reads all of a long message, not only its first 12,000 characters, and
  a reply it cannot use counts as "not inspected" instead of "nothing found". With the default
  policy such a message is not sent (#2585).
- **Searching past conversations no longer stalls the Console.** Transcripts are read in a process
  of their own, newest first and three searches at a time. With a dozen searches at once on a large
  history, the slowest list refresh went from 15.7 to 0.4 seconds (#2586).
- **A press always answers at once** in the Console: a ring where it landed, a line naming the
  button while its request is open, and a failure that stays readable. Pin, priority and similar
  changes show immediately and are put back if refused. A list refresh that arrived between press
  and release used to swallow the click; it now waits until the press is over (#2441).
- A thread that only waits for CI or another job no longer puts an empty question card in front of
  you. A question the agent really asks still becomes a card (#2427).
- Marking a thread done also closes its unanswered [review decks](docs/review-decks.md), which used
  to stay in the menu for good. A deck you do not want to answer has a **Withdraw** button; nothing
  is sent to the agent. A thread with an open deck is no longer completed automatically.
  Contributed by @hanaseleb (#2493, #2496).
- A Console conversation whose turn was cut off by a restart, a crash or running out of memory
  continues by itself when the relay is back, as Discord threads already did. After three crashes in
  a row, or a long outage, it says it stopped instead (#2386).
- When a turn keeps crashing the bot, the message that it was not restarted counts every crash: 3
  with the default limit. It used to leave out the last one and say 2.
  Contributed by @pranavborude575 (#2492, #2433).
- Goals is no longer listed under **🧪 Development preview**. It has been a released feature, on
  for everyone, since 6.0. Switch its layout on the Goals page (#2342).
- **Antigravity (agy) says why it denied a tool.** When agy cannot honour the permission mode
  (agy 1.6 drops `--mode auto` to auto-deny where AppArmor blocks its sandbox), its `warning:` line
  from stderr now leads the denial notice and the relay log, instead of only advice to skip
  permissions. Contributed by @hanaseleb (#2494, #2497).
- **↗ Open** in the note viewer, and any link to a conversation or board inside a note, closes the
  note and shows what was opened. It used to open behind the note (#2332).
- **📝 Note** under "From Ebi Workspace" opens the note from its beginning instead of scrolling to
  the task list. The task's line stays marked and **✏️ Edit** still starts there (#2332).
- A decision card that arrives while you are at the end of a conversation stays in view with its
  buttons. On a wide screen the opening side panel used to push it below the fold (#2299).
- In the Kanban preview on a desktop, the horizontal scrollbar stays at the bottom of the visible
  list. It used to sit below the last card of the tallest column. Contributed by @hanaseleb
  (#2354, #2352).
- The Kanban's **Project** and **Goal** columns no longer put almost every card under "No project"
  / "No goal". A card without a typed project goes under its Workspace project, the tree view
  groups the same way, and an untagged card follows the Goals page's placement.
  Contributed by @hanaseleb (#2413, #2425).
- The AI line above the reply box, the **Manager / this thread AI** button and the folded **🤖 Auto**
  summary always show the same backend, model and effort. Changing one used to leave the others on
  the old setting until the conversation was reopened. Contributed by @hanaseleb (#2489, #2488).
- Replying in a Console conversation opened with `auto_start: false` gives the agent what was
  posted there, as it does in a Discord thread. It used to get the reply alone. Both now label
  the post as background, apart from your own message (#2388).
- The first reply to a Teams conversation opened with `auto_start: false` also reaches the agent with
  the post it answers. The relay keeps that post until the first session is saved, so a failed
  start can retry. Opening a new Teams conversation from `/api/spawn` or a scheduled task now
  works in the standard runtime. Contributed by @ivan-magda (#2543, #2389).

## [6.0.0] - 2026-12-21

See the [upgrade guide](docs/releases/v6.0.0.md) for storage, defaults and rollback.

### Added

- Goals for what you want over months, years or a lifetime, so you can check whether daily
  work with agents moves toward it. The Console alone saves goals with completion criteria, plans
  with AI, links conversations, and marks goals achieved or reopens them. The Workspace goal
  tree graduates from preview.
- **📝 Note** on every task row under "From Ebi Workspace" opens its source note at the task,
  ready to read or edit (#2293).
- **Social destinations** can put two languages in one post in a chosen order, such as
  English then Japanese for LinkedIn, and take free-text instructions for each network.
  Saved choices carry over (#2294).
- Scheduled local routines with history, manual runs, cancellation, bounded retries and
  failure notifications. Includes a daily consistency check and optional Workspace delivery.

- **💬 Talk to AI** on every goal starts a conversation about it in your own words. The
  conversation is linked to the goal (#2298).
- A conversation opened before its first message was stored now fills in by itself, even when
  the whole turn was very short; tags that only link a conversation to a goal stay out
  of the menu and the list (#2298).
- A conversation started from a goal opens at once instead of with the next refresh, up to 8 seconds
  later, and a late answer from the server no longer closes it (#2298).
- Editing a long note opened from a task now always starts at that task (#2293).
- The word "null" no longer appears in Automation and four other panels, nor "Nothing here" under the
  Workspace tasks in Focus (#2297).
- **ℹ️ About** in the menu shows the running version and links to the repository, release notes,
  guide and issue form. It also introduces Ebi Workspace and the author (#2296).
- Major and minor releases now require a [clean-machine test](docs/clean-install-test.md):
  install from the README, use, restart, upgrade and rollback (#2297).

### Fixed

- Stopping or restarting the relay closes its web servers and routines in order. A
  Console-only instance no longer logs a traceback on every stop, and stops the same way when
  asked to while it is still starting (#2295).
- A quick answer to a conversation started from a goal in a connected note now appears by itself:
  the relay's own note about the goal was taken for the answer (#2298).
- Goal reviews on the board show when they were written in local time instead of a raw UTC
  timestamp (#2298).
- Going to another view through its address is no longer undone when the Console redraws at that
  very moment (#2297).

### Changed

- New note-backed dashboards default to the tree and manual AI review. Existing choices
  still apply. Reconciling all goals asks for confirmation.
- Posting to many networks at once no longer fails on the 200-character title limit: the
  conditions for each network now travel in the request body (#2294).
- Conversations no longer show "Vault review required" or "Vault delivery pending". When a
  turn leaves new Workspace notes unsaved or undelivered, the same agent gets one automatic
  continuation to finish saving them. Notes whose text already reached the notes checkout under
  another commit no longer count as missing. Completion and cleanup stay blocked as before (#2292).

## [5.4.x] - Earlier maintenance releases

### Added

- Board preview pages can show live threads and decision cards, start work, filter nested
  trees and collect form submissions. Actions check target revisions and accept a fixed
  set of effects. Thread placements and briefs are reserved for trusted integrations
  (#1987, ADR-0048 step 2). See `docs/console-pages.md`.

- Board pages, as a development preview (#1982, ADR-0048 step 1). A Console page can have the kind
  `board`: a session, script or job writes JSON to `PUT /api/pages/{slug}/board` and the Console
  draws it from its own parts — numbers, trees, text and links, with filters, details and links to
  one entry. Turn it on in **🧪 Development preview → 🧩 Board pages**. List pages do not change.
  See `docs/console-pages.md`.

- Decision cards are never refused and a tap is a complete answer (#1946, ADR-0046). The relay
  accepts every card request: it normalizes, repairs, fills and cuts what it must (or builds a
  free-answer card from the thread for broken JSON and bare question markers) and says what it
  changed in `warnings`. Cards gain types — a button that asks for a value (date, number…),
  multi-select, and a single value field with suggestion chips — and a one-line note sent with
  the tap. A tap sends the choice; the relay writes the answer from the stored card and tells
  the agent not to ask again. Agents send cards with `ccdb-ask` instead of hand-written JSON.
  Fixes `detail.choices` sent as an array (#1920). See `docs/decision-cards.md`.

- Decision requests are easier to send (#1909): about a quarter were refused, most by a few
  characters. The relay now repairs small slips (a line a little over its limit, a card a little
  over 300 characters, line breaks, detail parts that copy the card) and returns them in
  `warnings`; a review may point at a file queued in the attachment marker. Refusals say per
  field how much to cut and carry `reasons` codes, which are also logged (never the text). The
  agent guide asks for proposals and checks as ❓ cards, and `/candidate` returns a `check`
  reminding the agent to card work left for the person instead of leaving it under 🏁.

- Review deck images open full screen (#1903): a card image was squeezed to the card width and the
  swipe gesture blocked pinch zoom, so small text in a screenshot could not be read. A tap now opens
  the image fitted to the screen; a second tap shows it at twice the fitted size (at least actual
  size), −/+ and Ctrl+wheel step the scale, the view scrolls both ways, and ✕ or Escape returns to the
  same card without answering it.
- Notes after Done (ADR-0044): when a thread is marked done (Done button, `/api/threads/{id}/complete`,
  evidence-based auto-completion), a follow-up conversation filed under it brings the Workspace notes
  in line with what happened — status.md next actions and `最終更新:`, a log.md entry, the overview or
  goal note where now wrong, the daily note — then closes itself. It forks the finished session on the
  same backend, model and effort when it can (Claude Code), and otherwise starts fresh with the summary,
  the notes the thread wrote and its last messages. Never loops, runs once per stretch of activity, and
  replaces the string-matching Done mirror while it runs. Off by default: "📝 Notes after Done" in the
  Console menu (with an optional pinned AI) or `CCDB_COMPLETION_FOLLOWUP=1`.
- Console layout for FullHD (#1884): below 2400px the list keeps a bounded width (440–540px) and the
  open thread gets the rest, so at 1920 / 1536 CSS px (FullHD at 100% / 125%) the conversation beside
  the situation panel grows from 442 / 353px to 674 / 508px. The menu folds away with « and comes back
  with ☰ (remembered per browser), the situation panel takes 42% instead of half and turns into a tab
  below 720px, and the idle "select several" hint is hidden on windows up to 960px tall. 4K and widths
  dragged with the column handles are unchanged.
- The line being read in a child thread no longer shifts by a pixel when a sibling's report above it
  grows or shrinks (#1884): the family list's lines are whole pixels tall, so scrolling can undo the change exactly.
- One command registry for every frontend (#1845, ADR-0040): `claude_discord/commands` defines each
  command once (name, arguments, who may run it, handler). The Console's `/` list and the Teams text
  commands come from it, so `/clear`, `/rewind`, `/goal`, `/sandbox`, `/ask`, `/attention`,
  `/engine-status`, `/backend`, `/effort`, `/connection` and more now work outside Discord, and
  Teams answers the `help`, `model`, `sessions` and `stop` its manifest advertises. A command with no
  Discord Cog is generated as a slash command (`/connection`). Privileged Teams commands follow
  `CCDB_TEAMS_ALLOWED_USER_IDS`, or Discord's allowlist when it is unset.
- Operator commands in the registry (#1845): `/tools`, `/worktrees`, `/queue`, `/search` (Teams)
  and `/ollama list|ps|show|pull|rm|use` work on the Console and Teams. They are privileged there,
  including `/tools` and `/worktrees`, whose Discord versions never checked `allowed_user_ids`.
- `/fork`, `/resume`, `/resume-info`, `/sync-sessions` and `/sync-settings` on the Console and Teams
  (#1870, ADR-0040). Their session hosts gain `open_session`, which opens a conversation that resumes
  an existing session (branching it for `/fork`); on Teams it opens in the channel the command was
  typed in. `/resume` takes a session id, a prefix or words instead of Discord's select menu.
  `/resume`, `/sync-sessions` and `/sync-settings` are privileged there.
- Conversations that started on Discord carry over to the Console when Discord is switched off
  (#1877): at startup each one still in use is adopted as a Console conversation under the same key,
  so the board, history, replies, relays, markers, cards, waits, resumes and child links keep
  working. While `DISCORD_BOT_TOKEN` is set, its name and latest messages
  (`CCDB_DISCORD_ADOPT_HISTORY`, default 100) are copied over Discord's REST API in the background.
  Starting with Discord again hands them back.

### Changed

- The Console board is rebuilt only when something it shows changed, and the polled board no
  longer reads finished items it would leave out. A poll that finds nothing new stays small
  even while the Goals page is in the menu (#2006).

- The secretary home and the morning brief rank decision cards by urgency and leverage
  (#1852, ADR-0041): sign-in waits first, then overdue or due within 24 hours, then answers that
  unblock at least an hour of agent work, then the previous order. Decision requests accept
  optional `due_at` and `unblocks` (`{"kind": "auth"|"other", "ai_minutes": n}`), and each card
  says why it ranks where it does. Requests without them rank as before.

### Fixed

- The Console's web app manifest loads behind a reverse proxy that authenticates with a cookie
  (#2022). The browser asked for it without cookies, so the proxy redirected it to the identity
  provider and the Content Security Policy blocked it on every page load.

- The goal tree no longer greys out projects opened from a "+ show" line (#1977). Under the state
  filter a line names the states it hides, with one button that shows them all.
- Tagging a finished thread as a parent no longer knocks its ✅ off the front of its title.
- `/effort`, the Console and per-turn AI settings accept `xhigh` for the Claude backend
  (#1779): low/medium/high/xhigh/max. The default is unchanged.
- The system prompt stays the same on every turn of a conversation (#1778). Claude Code records
  it on the first request and replays it on resume, so the lounge posts, the list of other
  active sessions and the post-compact guardrail that used to live there were frozen at the
  first turn (and the guardrail stayed until the next compaction); Codex and pi re-send it and
  lost the prompt cache whenever it changed. Those parts now travel as a short
  `<relay-context>` delta in front of the turn's message: new lounge posts, the session list
  when it changed, and the guardrail on the rerun turn only.

### Changed

- Console goals dashboard leads with outcomes and counts only your own time (#1799,
  [ADR-0039](docs/adr/0039-lead-the-goals-dashboard-with-outcomes-and-the-persons-time.md)).
  A goal's `- **指標**: <name> <current> / <target>` line is shown first on its row, the current
  value large, with the change when `（前回 <value>）` is written; goals without one say
  "指標未設定". The level, the counts and the share of work serving a goal count only threads a
  person wrote in (the attention record); threads that moved without the person are shown apart
  as "🤖 AI only". A `- いまの注力: …` line stars the goal, lists it first and is shown with the
  first open next action of its first linked project.

### Removed

- Console goals dashboard no longer embeds external pages (#1799): the iframes, the CSP
  `frame-src` additions, the `frame:` lines of the goals config file and
  `CCDB_CONSOLE_FRAME_ORIGINS` are gone (an old setting is ignored). `ダッシュボード` and the new
  `参考リンク` lines are shown as plain links.

### Added

- Frontend parity matrix and harness (#1841, ADR-0040). `claude_discord/parity/matrix.toml` records
  for every capability whether it works on Discord, the Ebi AI Console and Teams, and
  [docs/parity.md](docs/parity.md) is generated from it. CI fails when a slash command, Console or
  Teams command or Cog has no row, and runs four scenarios (reply → resume, wait → resume, scheduled
  task, `/api/notify`) on a test double of each frontend, failing when a result disagrees with the
  matrix. Today's gaps are recorded, not closed: 19 capabilities work on Discord only.

- Console: decision defaults can be switched on the secretary home (#1759). The folded
  "⏱️ When nobody answers a card in time" block turns the safe scopes (drafts, read-only
  checks) on and off with no file and no restart; it stays off for new installations. The
  scope file still works: a Console switch wins for its own key, file-only scopes are shown
  read-only, and a broken file still turns everything off. Publishing, sending, payment,
  deletion and production changes cannot be switched on from the screen.

- Console switches (#1767, ADR-0038): scripts register groups of on/off settings over
  `PUT /api/switches/{slug}`, a person flips them with one tap under ⚙️ Switches in the
  menu, and the script reads the effective value from `GET /api/switches/{slug}`.
  Re-registering keeps what a person set. See `docs/console-switches.md`.
- Console: 🏁 Complete all candidates (N) finishes every completion candidate in one press,
  after one confirmation that lists the count and the first titles. It sits beside Focus's
  🏁 Completion candidates header and, in the candidate view or with the status chip narrowed
  to 🏁 alone, in the bulk bar. Running or queued threads are left out, children finish before
  their parents, and a candidate with a child still working or waiting is skipped with that
  child left open. Progress, failures and retry are the same as Complete selected.

## [5.4.0] - 2026-12-04 — 軽量化バーン！

### Performance

The Console and the bot behind it had been getting slower as history piled up. This release
measures where the time went in production and removes it:

- The board polled every few seconds now leaves out finished items untouched for a week (the
  Done and Goals views and finished-item searches still get all of them), and answers
  `unchanged` when the client already holds the same content: about 346 KB → about 100 KB
  per poll (#1710).
- Workspace parsing is cached by file fingerprint: an unchanged `status.md` or `overview.md`
  is not parsed again on every poll (#1710, #1724).
- Shell assets are referenced with a content version and cached as immutable: reopening the
  Console no longer downloads about seventy scripts and stylesheets (over 1.2 MB) (#1726).
- SQLite connections are pooled instead of opened per query (`CCDB_SQLITE_POOL=0` restores
  the old behaviour); the Goals view reads thread situations in one query. New opens of
  `sessions.db` went from about 8 per second to none (#1732).
- `/live`, `/messages` and `/goals` polling is lighter (unchanged answers, fewer and smaller
  requests), and the Vault index rereads only the folders that changed (#1730, #1740).

### Fixed

- Console Goals view: text typed into a goal form, the "start work" box or a picker's search no
  longer disappears when the board or the goals refresh; the field keeps its focus and caret,
  and an unchanged goals reload no longer redraws the view (#1697).

### Added

- The Console opens on a goals dashboard (ADR-0036): each goal with its done-when, why and due
  date, threads started / finished / running / waiting, a "worked on / little / not at all" reading,
  embedded https dashboards from the goals note (framed only from origins listed with `frame:` in
  the goals config file or `CCDB_CONSOLE_FRAME_ORIGINS`), and the share of the last 7 / 30 days'
  work that serves a goal. The classic / secretary display-mode switch is removed: the menu leads
  with Goals, Focus and the secretary, and the language picker sits at the bottom of the menu.
- `POST /api/threads/{id}/auto-close` accepts `from_job` (a job name) from a caller that is not a
  thread, so a scheduled watcher can close the notification threads it opened once the event behind
  them is resolved; every other auto-close rule is unchanged (#1745).
- Console Goals view places older threads by itself: a slow background pass asks the triage model,
  once per thread state, which Workspace entry a thread nobody placed belongs to (unbound, or bound
  only to a context that has projects), and binds sure answers as `inferred`; a person's choices
  are never touched (`CCDB_CONSOLE_PLACEMENT_BACKFILL=0` turns it off). An upper goal can now hold
  a context written on its projects line, so context work lands under a goal (ADR-0034, #1703).
- Console Goals view shows each goal as a tree: its threads hang under it (children under
  their parent), the goal's line says what is running or waiting on you even when folded, each
  goal folds to one line, finished threads wait behind a per-goal toggle, and threads without a
  goal form a "No goal" branch (#1699). Each Workspace project is a goal of its own (ADR-0033):
  its definition of done is read from its `overview.md`, a project without one is marked, and a
  header line counts the threads started in the last week that no goal holds, warning when their
  share grows (`CCDB_CONSOLE_GOALS_UNPLACED_WARN`).
- Console pages list cards newest first, with a one-tap toggle to oldest first kept per page on
  the device; `GET /api/pages/{slug}/cards` takes `order=newest|oldest` (#1686).

## [5.3.0] - 2026-12-02

### Highlights

About 140 changes since v5.2.0. The detailed entries follow below; this is the short tour.

- **Console built around decisions.** A secretary mode whose home shows at most three decision
  requests written by the asking agent, each with choices, a recommendation and a deadline
  (#1353, #1357). Cards stay until answered, replaced, closed or finished (#1439, #1504), can be
  deferred and restored (#1464), and may proceed unanswered only inside scopes the operator
  approved in advance (#1480).
- **Parent and child threads.** The 📍 *Where things stand* panel keeps a family's state beside the
  conversation and can be read and answered on its own (#1273, #1285); it lists the family's
  deliverables (#1540) and its attached files and HTML documents (#1660). Lists fold children under
  their parent (#1298), parent mode lets a thread manage children by default (#1492), an opted-in
  parent is told when a child finishes (#1479, #1485), and one card can answer the same question
  from several children (#1494).
- **Finishing threads with less hand work (opt-in).** Evidence-based auto-completion (#1482),
  auto-close for routine threads (#1491), a rescue record for every automatic close (#1508), and an
  agent may close a thread when the person explicitly asks (#1344).
- **More Console views.** Saved views selected by a rule (#1234), tags as sidebar views (#1444), a
  Goals view fed by a Markdown note (#1571, #1580, #1586), every unfinished item listed in Focus
  (#1582), Console pages as a posting queue for any network (#1519, #1564, #1590), swipe review decks
  for visual checks (experimental, #1610), HTML previews with their own CSS and no script (#1658),
  phone swipes for rows, back and menu (#1246), and Console-only operation without Discord threads
  (#1318).
- **Night work.** A night-instruction preset, morning brief and optional quiet hours (#1481), and a
  night shift that hands the agents' own next moves over for the night with one tap (#1512).
- **Security (all opt-in).** A front door that verifies a proxy's signed assertion on every Console
  request (#1633), secret isolation that runs agent CLIs as a separate OS user (#1618), relay-side
  git push so agents never hold git credentials (#1621), and OIDC sessions that may invite passkey
  devices (#1435). Patched JWT/crypto dependency floors (#1320) and cryptography 51.0.0 (#1681).
- **Reliability.** Turns cut off by SIGKILL or the OOM killer resume after restart (#1371); the bot
  restarts only when idle and when a change needs it (#1389, #1419, #1645); `/compact` fixes
  (#1329, #1625).
- **Automation and backends.** An automation AI policy stored in the relay with a Console dialog to
  choose each job's AI (#1409, #1412), and `POST /api/spawn` can pin the new thread's AI (#1407).
- **Teams extension.** Stop a reply still being written (#1629), close reply threads after the user
  answered (#1570), report whether the latest reply draft is out of date (#1262), and stop tracking
  an attachment gap (#1268).
- **Removed:** the experimental Console canvas mode, rejected after trial (#1553).
- **Contributing:** external pull requests are welcome; the path from fork to release is documented
  (#1617).

### Added

- Console: the reply-side **📄** opens a small panel before anything goes into the box (#1675). Each
  blank that lists its options (`［A／B］`, or `[A / B]` in English) becomes a row of buttons, the
  first option picked; **Insert** puts the text with the picks into the reply box and sends
  nothing. A deployment template (`CCDB_HTML_BRIEF_TEMPLATE_FILE`) follows the same convention; a
  template without such blanks goes in straight away as before. Esc, Cancel or a click outside
  closes the panel.

### Removed

- Canvas mode (画面秘書, ADR-0025) was rejected after trial and is removed (#1552): its screen,
  widgets, focus session, screen AI bar, resident secretary wakes and the `/api/canvas/*`,
  `/api/secretary/{digest,notes,deliver}` and `/console/api/canvas/*` routes. A saved canvas mode
  opens in secretary mode. The night settings, night shift and morning brief are unchanged; no
  table or stored row is deleted.

### Added

- Console: an HTML file previews with its own CSS. The preview used a `srcdoc` frame, which
  inherits the Console's `style-src 'self'` and dropped every style; it now loads
  `static/html-frame.html`, served with its own policy (inline styles and `data:` images and fonts;
  no script from the page, no network, no form, no Console access; a clicked link opens a new tab).

- Console: a **🗂️** button under **📍** on the folded situation panel opens it on the family's attached
  files alone, newest first in one list, without PRs or notes; **📄 HTML** lists the HTML documents
  alone. With the panel open they are buttons beside its title; on a phone they are tabs beside
  💬 and 📍.
- Console front door (#1632): with `CCDB_FRONT_DOOR` (`cloudflare-access`, `gcp-iap` or `jwt`), every
  Console request must carry the proxy's signed assertion for the configured audience, verified
  before any other middleware and in addition to the Console's own sign-in. Off by default; a bad
  configuration stops the Console from starting. See `docs/front-door.md` and ADR-0032.
- Secret isolation (#1613): with `CCDB_AGENT_USER` set, every CLI backend runs as a separate OS
  user with an allowlisted environment, so the relay's start-up environment, git credentials and
  tokens are unreadable from the agent and its children. Off by default; fails closed. Proven by
  an end-to-end test that runs as root in CI. See `docs/secret-isolation.md` and ADR-0031.
- Relay-side git push (#1614): with secret isolation on and `CCDB_GIT_PUSH_REMOTES` set, an agent
  asks `POST /api/git/push` to push a branch. The relay reads the branch as the agent into a bundle,
  fetches it into a mirror it owns and pushes from there with its own credential: never forced,
  never to a protected branch, only to an allowed remote, and never running the agent
  repository's configuration or hooks.
- Review decks (experimental, #1609): an agent registers a deck of small visual checks with
  `POST /api/threads/{id}/reviews`; the person swipes through them in the Console (right approve,
  left send back with a reason, or an instruction) and the answers return to the thread as one
  message with a JSON result. See `docs/review-decks.md` and ADR-0030.
- Evidence-based auto-completion (#1477): `/candidate` accepts an `evidence` body; with
  `CCDB_AUTO_COMPLETE=on` a thread whose waits, decision requests and child threads are all settled
  completes itself after the turn ends. Off by default; `dry-run` reports the verdict only. See
  `docs/auto-complete.md`.
- Auto-close for routine threads (#1490): with `CCDB_AUTO_CLOSE=on`, a finished auto-upgrade thread
  closes itself, and a housekeeping job can close threads it reviewed via
  `POST /api/threads/{id}/auto-close` (`CCDB_AUTO_CLOSE_KINDS=upgrade,sweep`). Every automatic close is
  tagged `auto-closed` with its reason, last state and where any human next step went, and is listed
  by `GET /api/auto-closures` for reopening. Off by default. See `docs/auto-close.md`.
- Evidence-based auto-completion now leaves the same rescue record (`auto-closed:evidence`), so it is
  listed by `GET /api/auto-closures` and can be reopened from the Console (#1507).

- Console: 📄 beside a reply box fills it with a request to summarize the thread as one HTML page
  and attach it; like 🌙 it sends nothing (hidden below 640px, so a phone keeps the reply box wide). `GET /console/api/html-brief` serves the text;
  `CCDB_HTML_BRIEF_TEMPLATE_FILE` replaces the built-in one (at most 4000 characters), and
  `{{project}}` becomes the thread's Ebi Workspace project.

### Fixed

- Attaching many files to a Console reply no longer pushes Send off the screen: past four, the
  tray folds to three and a **+N** button that shows the rest, and its height is capped.
- Console: the folded situation panel's rail no longer reads "📍 null" when nothing is asked of you.
- Decision cards no longer disappear when the person writes anything in their thread or the agent
  marks it without a request (#1438). A card closes when answered on the card, replaced by the same
  key, closed by its agent (`DELETE /api/threads/{id}/decisions/{key}`) or when the thread is
  finished, and shows while open.
- Escape during IME composition (cancelling a Japanese conversion) no longer blurs the text box
  being typed in; the canvas reply box to the secretary is at least six lines and its column wider
  (#1430).

### Added

- `CCDB_CONSOLE_OIDC_ADDS_PASSKEYS=1` lets a Google / Entra ID session invite a new passkey
  device (**🔑 Passkeys → Add a device**) for devices the identity provider will not admit;
  removing passkeys still needs a passkey session. Off by default (#1434).

- Focus session shows the **whole decision request** (all seven parts with headings, open) and a
  large **↗ Open the source thread to work on it** button, primary for tasks (#1417).
- Canvas mode **⚡ this screen's AI** (#1401): pick backend, connection, model and effort for
  what is sent from the canvas and the focus session; it rides on each send as `ai` and runs
  that turn only (Console conversations and chat threads), plus the secretary's wakes while the
  screen is open. Nothing is stored; settings, scheduled tasks, waits and child threads are
  untouched.
- The situation panel shows a thread's open **decision request beside its conversation for
  every thread** (#1396), not only for families: cards only (no empty sections) when the thread
  stands alone; a tab on a phone. Agents are told where their cards appear.
- **Turns cut off by a crash are resumed** (#1368): a turn now records itself in
  `inflight_turns` when it starts and removes the row when it ends. A row left by an earlier
  process means it died mid-turn (SIGKILL, the OOM killer) without the clean shutdown that writes
  `pending_resumes`. On the first `on_ready` such a turn is queued as a `crash_recovery` resume,
  quoting the message it was handling, through the same startup loop and 5-minute window as a
  clean restart. A turn silent for longer than that window, or one that crashed the bot three
  times in a row (after two automatic resumes by default), is not run again: the thread is told
  instead. See `docs/runtime-reliability.md`.

- Console **canvas mode** (#1358, ADR-0025): a third display mode in which one resident
  secretary agent lays out the whole screen. Widgets on the left (`decision`, `diff`, `table`,
  `markdown`, `timeline`, `agents`, `metric`) are placed over `PUT /api/canvas/widgets/{key}` as
  structured data and drawn by fixed renderers; its conversation is on the right. The secretary
  keeps a note per thread in the relay, reads only what changed (`GET /api/secretary/digest`),
  and is woken by board changes, never by a timer: at least ten minutes apart, at most 24 times
  a day by default, pausable, with usage on screen. Decision cards answer the asking thread;
  other widget buttons and `POST /api/secretary/deliver` reach threads through the secretary.
  Classic and secretary modes are unchanged.
- Canvas secretary **fresh turns** (#1387): every turn starts a new agent session with a compact
  brief in an empty directory (`--setting-sources ""`), so the context no longer grows with the
  day; measured about 31k tokens per call instead of 58k. The default cap is 8 wakes a day and the
  cap and interval change live from the canvas (⚙), without a restart.
- Canvas mode **flows** (#1374): everything from a thread links to it and the opened thread
  offers **← Back to the secretary** (a focus session is suspended and resumed); review cards
  show the files their thread delivered, text inline; a card with nothing to look at sends the
  person to the thread; a 👀 request whose materials only point at an attachment is refused;
  widget buttons and session ends say what was sent. Widgets take `thread_id`, tables
  `row_threads`.
- Canvas mode **focus session** and **today's timetable** (#1360): the secretary prepares a
  session (`PUT /api/canvas/session`) that shows the open decisions one at a time, full screen,
  with their material, answered with one key (1-3, C, S, →) and reported back to the secretary at
  the end; a `schedule` widget draws you / AI / waiting-on-others on one time axis; any widget
  opens full screen.
- Console **secretary mode** (#1352, ADR-0024): a second display mode next to Classic. It is
  switched in the menu and remembered per browser. Its home shows at most three decisions
  (🔴 *Decide now*). Each one says what is asked, why, and the recommended answer, and an answer
  is one click or a few words through the usual reply endpoint. Below that the home shows what
  to review, what agents are doing, and what finished today. Triage words the decisions inside
  its existing per-item call, without extra calls or a re-triage of every item. The screen is
  built without a model. Opened threads and card answers are recorded as metadata for the
  trial (`GET /console/api/secretary/stats`). Classic mode is unchanged.
- Console **secretary mode v2** (ADR-0024 revised): the cards are now **decision requests** written
  by the agent that asks, not triage summaries. An agent sends one as the JSON body of
  `/waiting`, `/review` or `/action`; that store is the only copy. The card has at most six lines (what to decide, what it is
  about, up to three choices with one recommended, the deadline), one button per choice, and the
  seven-part full request folded under **More**. The format is checked deterministically and a
  bad request is refused with 400 and every problem listed. Requests close on an answer, on a new
  mark or on 🏁/✅. Threads waiting without a request are listed apart, by title only. A family's
  situation panel shows the same cards under **🙋 Needed from you** instead of text the parent
  wrote; agents no longer write questions into `asks` (strings are still accepted and shown as
  "no request"). Bare marker calls keep working. The v1 triage
  fields (`ask`, `suggest`, `options`) are no longer requested, which saves their output tokens.

### Changed

- Console lists other than the tree show a thread family as its parent and a dim **▸ N child threads**
  line instead of every child; clicking it unfolds the children (remembered per family). People talk
  to the parent, so the children no longer crowd 🎯 Focus. A family whose child is open stays unfolded.

### Changed

- Console, 📍 *Where things stand*: the panel can be read and answered on its own. Each open thread
  shows its status and latest report, a reply box at the bottom sends to the parent or any open child
  (**↩ Answer** and **↩ Reply** address it without leaving the panel), and **›** folds the panel to a
  rail that remembers the choice. The panel replaces the parent's list of child threads while open.

### Fixed

- Console OIDC sign-in returns to the origin it started from (#1420): with several origins in
  `CCDB_CONSOLE_ORIGIN`, the redirect URI was always the first one, so signing in through a public
  proxy landed on an address that may be unreachable. The URI is sealed into the flow cookie and
  used for the token exchange; an unlisted `Host` keeps the first origin.
- Console: a parent's child threads can be checked from the conversation again. Beside the 📍 panel
  the family list is one steady line (**▸ Child threads**, with counts) that unfolds on click, and the
  choice is remembered; phones keep it in the panel's tab. #1296 had hidden it for good.
- Console: in a parent thread with the 📍 panel open, the family list no longer flips on and off
  above the conversation as children's reports arrive. Each flip moved the text by the list's height
  (230 px, dozens of times a minute, in a family with many children).
- Console: the line being read now stays put whenever the conversation changes size, not only
  when messages re-render. The usual cause was a child's report reloading, which made the family list
  above the conversation shrink and grow; the header, the live panel and late images did the same.
  The family list also keeps the last report while a newer one loads.
- Console: reading further up a conversation no longer jumps while a turn runs. Each poll rebuilt
  every message, so delivered-file thumbnails vanished until they loaded again: the text moved and
  came back on phones, and drifted on desktops. Unchanged messages now keep their nodes, the first
  message in view is put back where it was, and a phone's viewport events no longer rewind a scroll.
- Console: opening a child thread keeps *Reply directly to this child* and the way back to the parent
  in the conversation column. On a wide pane they had moved under the parent's record in the side
  panel, often below its fold, so a child could not be replied to.

### Added

- Console pages: a session, script or job adds a screen to the Console's menu by registering data
  over `/api/pages`, with no code loaded into the browser. Items are worked through by a person and
  can be resolved by automation that observes the outcome. See `docs/console-pages.md`.

### Added

- **A panel beside a thread family's conversation** — 📍 *Where things stand* stays in place while
  reports arrive and shows what is needed from you, what is running and what is decided and done.
  Status, running turns, waits and finished children are measured; the parent adds its open questions,
  what it is doing and what is settled through `PUT /api/threads/{id}/situation`, and the panel says how
  old that record is. **↩ Answer** quotes a question into the reply to the parent. On a narrow pane or a
  phone it is a tab next to the conversation, with the reply box still there.

### Fixed

- **Relayed prompts no longer read as the person speaking** — in a Console conversation, relays from
  other sessions, finished waits and restart resumes were shown as your messages and read by triage as
  your words. They are `activity` now, and answers in such a turn carry a small label.

- **Ebi AI Console messages count toward attention metering** — starting an item, replying and
  picking a skill from the Console now write `human_activity` rows (metadata only). They were
  invisible before: Console replies into chat threads are bot posts, and Console conversations
  never reached the chat frontends' hook. Relay-injected turns (waits, restarts, relays, the
  Resume prompt, the Workspace brief) still do not count. `CCDB_ATTENTION_CONSOLE_AUTHOR` charges
  them to your chat id so both frontends share one timeline, and
  `ccdb attention-backfill-console` recovers past Console messages from their transcripts.

### Changed

- **Focus shows the milestone behind a project's rank** — a project ranked by a near milestone
  now shows `🎯 <milestone>` under its next action, so a high rank no longer looks unrelated to
  the task shown. Needs Ebi Workspace 2.4.0-dev.11 or later (`nearest_milestone`); older
  plugins simply show no milestone line.

## [5.2.0] - 2026-10-30

### Security

- **Entra ingest auth no longer refetches the JWKS for every forged token** (#1197) — a bearer
  whose unverified header is not RS256 with a well-formed `kid` is rejected before any I/O, keys
  are cached per tenant, the set is refetched at most once per 5 minutes (5 s timeout), and an
  unknown `kid` inside that window is rejected without a network call.

### Added

- **Saved views: a named rule that lists matching threads from every list** — the Console's filter
  box reads rules (`tag:teams-exporter status:waiting,review -is:done p:<=1 backend:codex …`), and
  🔖 Save as view puts the rule in the menu with its count, the same on every device. Items carry
  tags (drawer, `PATCH /console/api/items/{id}`, or `"tags"` on `POST /api/ingest`); Teams Channel
  Exporter threads are tagged `teams-exporter` automatically, older ones included. Board items also
  report `origin`.
- **Choose and see where a backend runs: subscription or provider** — the Console picker has a
  connection row (💳 subscription, ☁️ Foundry, Bedrock, Vertex, API) and every summary line names it
  (`Codex · ☁️ Foundry · gpt-5.4-mini`). Routes are discovered from the CLI environment and Codex's
  `config.toml`; unchosen means the deployment default, so nothing changes until one is picked.
  Applied in Discord, Console, Teams and scheduled tasks alike.
- **Sign Claude Code and Codex in from the Console** (#1224) — a relay without a terminal (a
  container) no longer dead-ends at `Not logged in`. The usage strip shows a 🔑 chip for a CLI that
  is not signed in; its dialog runs the CLI's own sign-in (`codex login --device-auth`, `claude
  auth login --claudeai`), shows the vendor link and device code, and forwards Claude's pasted code.
  The relay never reads or stores the credential. `CCDB_CONSOLE_CLI_LOGIN=0` turns it off.
- **Teams sync files new threads without a typed company** (#1217) — when neither `orgs.json` nor the
  client names a company, a new thread follows another thread of the same team, or (for chats) the one
  company its people are already filed under. Ambiguous cases stay at the root.

- **Console transcript names the model** (#1207) — each agent message in a console conversation
  shows the model that wrote it next to the author (`agent · gpt-5.5`; the backend name when no
  model is configured). Older messages keep the plain `agent` label.

- **Console focus modes and a time estimate per item** (#1209) — 🎯 Focus (`z`) shows one
  conversation full screen with the navigation, list and usage strip hidden; Esc leaves it.
  🔁 Work through runs everything that needs you one thread at a time, full screen: sending a
  reply, finishing or skipping (`n`) moves straight to the next thread, threads that start
  needing you join the end, and an emptied queue keeps watching. Triage now also estimates the
  minutes your part takes before the agent can carry on (`ai.minutes`, `effort`: ⚡ quick ≤3 /
  ⏱ short ≤20 / 🧘 deep); Focus rows show it and the Focus bar narrows the list, and the queue,
  to one bucket.

- **Entra ID access tokens on the external ingest listener** (#1195) — besides the static
  `CCDB_INGEST_TOKEN`, `/api/ingest*` and `/api/teams/sync/*` accept an Entra ID v2 access token
  for one app (`CCDB_INGEST_ENTRA_TENANT_ID`, `CCDB_INGEST_ENTRA_CLIENT_ID`), verified against the
  tenant's signing keys, the required delegated scope (`CCDB_INGEST_ENTRA_SCOPE`, default
  `access_as_user`) and an explicit allowlist of user object IDs (`CCDB_INGEST_ENTRA_ALLOWED_OIDS`,
  required). The external listener starts with either method configured.
- **Pin a request as you write it** (#1182) — the Console capture box has a one-shot "📌 Pin" tick, so
  work handed over from there lands in "📌 Working on now" straight away; `POST /console/api/items`
  accepts `pinned: true`, and the pin carries over when the request starts as a thread.
- **A demo instance for screencasts** (#1179) — `python -m claude_discord.demo reset|seed` rebuilds a
  separate, Console-only deployment from a versioned scenario (an Ebi Workspace vault plus Console
  items, dated relative to the reset day), keeping the passkey sign-in. The reset refuses folders it
  did not mark as demo data, follows a branch so new releases bring new demo items, and runs
  instance-specific clean-up hooks. Ships a Japanese one-person-IT scenario and systemd templates.
  See `docs/demo.md`.
- **Google Antigravity CLI (`agy`) as a sixth backend** (#1153) — `/backend antigravity`,
  `/model <id from agy models>` and `/effort low|medium|high|xhigh|max` work as they do for the
  other backends, from Discord, Teams and the console picker. `CCDB_AGY_COMMAND` points at the
  binary (default `agy`). The prompt goes over stdin as a stream-json message. Permissions map
  onto agy's own flags (`--dangerously-skip-permissions`, `--mode`); because agy's headless default
  auto-denies approval-gated tools, a denied tool is reported instead of rendering as a successful
  empty answer, and `CCDB_ALLOWED_TOOLS` is refused in any mode where agy approves tools on its
  own (skipped permissions, `acceptEdits`, `auto`), since agy cannot enforce it. The parser is built from
  recorded agy 1.3.5 runs; per-turn usage is rebuilt from steps because `result.usage` is the
  conversation's running total (ADR-0016).
- Console: the usage strip shows Antigravity (`agy`) quota — one window per pool (Gemini and the
  Claude/GPT partner models) with its reset time, read the same way the CLI's `/credits` panel
  does. Shown only on hosts where `agy` is signed in.

### Changed

- **A child thread opens from the sidebar** (#1193) — clicking (or pressing Enter on) a child row in a parent/child group opens that child instead of the group's parent. The child view still starts read-only, with buttons back to the parent.
- **Backend-neutral wording in agent- and user-facing text** (#1163) — the relay header is now `[MESSAGE FROM ANOTHER AI SESSION — thread …]`, and the concurrency notice, lounge invite, ask embed title, default thread name, help title and several slash-command descriptions no longer say "Claude" where every backend is meant. Claude-specific text (`/usage`, CLI session import, transcript search) is unchanged. The Console still classifies the old relay header as activity.

### Fixed

- **Console turns use the account pool** (#1207) — a conversation started from Ebi AI Console
  now runs on the profile the account router chooses, like a Discord thread: it moves to another
  profile with a notice, records quota rejections, retries once when `retry_on_exhaustion` is
  set, and refreshes Codex usage after the turn. It used to run on the relay's own login. Readers
  of a pooled session's transcript — the cross-backend handoff (console and Discord), Codex
  `/compact`, Workspace record binding and the thread's changed notes — now look in the profile's
  home instead of the relay's own.

- **Teams sync stores attachments up to 100MB** (#1184) — the per-file cap was 25MB and the default
  request body limit could not carry one larger file as base64, so diagnostic zips shared in Teams
  stayed pending on every sync. The default body limit now fits one maximum-size attachment.
- **Focus folds same-title threads into one row** (#1167) — a job that opens a fresh thread on
  every run (`🔄 ebibot-upgrade`, docs sync) no longer fills Focus with identical idle rows. The
  newest one stands for the series with a `×N` tag; older ones leave Focus and the guide but stay
  in every other list. Pinned items are never folded.

- Console: buttons on Discord messages (such as the restart approval in an upgrade thread) work
  again. Message ids are now sent to the browser as strings; as JSON numbers they exceeded 2**53,
  were rounded, and every press answered 404 (#1131).
- Console: a long chat thread no longer hides files delivered a few turns earlier. The history
  window is now counted in conversation messages instead of raw Discord messages, so hidden
  activity (tool-call logs, footers) can no longer push them out; older history is read up to
  500 messages and cached briefly so polling still costs one REST page (#1118).
- Console: the Finish/Reopen button now keeps the header's top-right corner in every thread
  (and leads the mobile tools panel) instead of moving with the thread's optional controls (#1120)
- Reserved restart no longer reports failure — and drops the queued runs and the requesting
  thread's resume — when the restart command is killed by the restart itself
  (`sudo systemctl restart` from inside the service exits with -15) (#1107).

### Added

- Messages sent while a Claude turn is running now go into that turn, the way Claude Code's own
  UI takes input mid-turn: the agent reads them at its next step and keeps working instead of
  the message waiting for the turn to end. Works from Discord threads and Ebi AI Console.
  A delivered Discord message gets 📥; the Console says "Sent into the running turn". Codex,
  pi and anonymized runs keep queueing. `/stop` now stops the process that actually runs.
  See [docs/mid-turn-messages.md](docs/mid-turn-messages.md) (#1129)
- Console: message search also finds threads deleted from Discord, from their JSONL exports
  (`CCDB_CONSOLE_THREAD_ARCHIVE`), and shows them read only inside the search dialog (#1116)
- Console: a guide card on Focus — the next move with its reasons and whether answering lets
  an agent resume, decisions in one family gathered together, an explicit "nothing needs you
  now", and (with Ebi Workspace) finished threads whose task or records were not updated.
  Deterministic, no extra model calls; works without a Workspace (#1077).

### Changed

- **Only a human finishes work.** An agent's `POST /api/threads/{id}/done` (and the new
  `/candidate`) now marks a 🏁 completion candidate instead of ✅ Done. Candidates stay listed in
  the console's new "Done?" view until a human confirms them; legacy ✅ titles without a human
  verdict are treated as candidates too (#1048).
- Console: every text box now behaves the same — `Enter` inserts a newline and `Ctrl+Enter`
  (`Cmd+Enter` on macOS) sends. The capture box gains a Send button for touch devices (#1056).

### Added

- Console status chips: narrow any list to the statuses you pick (your reply, to review, your
  task, completion candidates, …) (#1048).

### Fixed

- Console: repeated `Ctrl+Enter` or Send clicks no longer post the same reply or capture twice
  while the first send is in flight (#1056).
- Console: a new task shows "Adding task…" the moment it is sent and locks the capture box
  (including attachment preparation) until it is created, so a slow phone connection no
  longer looks unresponsive. A failed capture keeps the draft and attachments (#1045).

## [5.1.0] - 2026-10-15

**Ebi Workspace meets the Console.** Browse project context and Markdown tasks, update them,
and start AI work from the GUI. See the [5.1.0 release notes](docs/releases/v5.1.0.md).

### Added

- Detect explicitly configured Ebi Workspace installations; browse contexts/projects, read
  overviews, add/edit/complete tasks, run a task with AI and associate conversations with projects.
  Markdown remains the source of truth, with revision checks protecting concurrent edits.
- Search message bodies across available Console/chat history and local transcripts, with
  excerpts and links back to the matching thread.
- Copy supported text-file contents from both attachment rows and the preview screen.
- Copy and open Console thread links, including navigation from agent replies.
- Select multiple threads with Shift/Ctrl/checkboxes and complete them together.
- Group parent/child threads in bordered cards. Normal list navigation opens the parent;
  direct child replies require an explicit choice. Parent completion includes descendants.
- Configure manager and child backend/model/effort independently before spawning child work.
- Switch Japanese/English in place while retaining drafts and attachments.
- Discover Ebi Workspace through Japanese and English product links.

### Changed

- Mobile layouts keep the composer accessible while the conversation scrolls independently;
  secondary controls move into a menu, with compact headers and keyboard viewport handling.
- Current selection is visually distinct from unread state; polling preserves the visible
  list anchor. Stop buttons acknowledge a pending request immediately.
- Automatic completion guidance distinguishes a prepared response from confirmed delivery.
  Threads identified in the current Teams Channel Exporter prompt must not auto-complete.

### Fixed

- Long pasted messages and URLs reach the agent intact through the long-input attachment path.
- Codex compaction accepts bounded large resume responses instead of failing at 64 KiB.
- Parent/child bulk completion keeps ancestors open when descendant completion fails.

## [5.0.0] - 2026-10-13

> **Ebi AI Console — the GUI is here.** Ebi Agent Chat Relay now ships its own web GUI, the
> **Ebi AI Console**: one screen to see every agent thread — chat threads and the console's own
> conversations — decide what to do now (the Focus view, with automatic triage by the cheapest model of
> your backend), reply with files, pin what you are working on, and pause, resume or stop running
> work. It is optional: nothing starts unless `CCDB_CONSOLE_PORT` is set. See
> [docs/console.md](docs/console.md) and the
> [v5.0.0 release notes](docs/releases/v5.0.0.md).
>
> The GUI will be updated rapidly from here on. **Scheduler integration** — managing scheduled
> tasks from the console — comes next.

### Upgrade notes

- The web GUI formerly called the Relay Console is now the **Ebi AI Console**. Only the name
  changed: URLs (`/console/…`), `CCDB_CONSOLE_*` settings, the `[console]` extra and the API stay.
- With the console enabled, **automatic triage is on by default**: one short, tool-less model call
  per open thread with new activity (Haiku on Claude, the cheapest catalog model on Codex). Set
  `CCDB_CONSOLE_TRIAGE=0` to turn it off.
- The console's default view is now **Focus**.

### Added

- **Ebi AI Console: switch backend, model and effort with a picker** (#992) — click the
  "🤖 backend · model · effort" line above the reply box, or the nav's default, and choose from
  chips; `GET/POST /console/api/defaults` change the default for new conversations.
- **The Relay Console is now the Ebi AI Console** — the web GUI of Ebi Agent Chat Relay has a
  name of its own. Only the display name changed: URLs (`/console/…`), `CCDB_CONSOLE_*`
  settings, the `[console]` extra and the API stay as they were.
- **Ebi AI Console: Focus view and automatic triage** (#933) — a new default view answers "what
  do I do now?". A fast model reads each open thread with new activity and fills in what nobody
  set by hand: priority, a deadline the conversation names, why, the next step, whether that step
  can be done now or must wait (for what, until when), and whether it is bound to a place or
  device. Importance, readiness and place stay separate axes: only work you can do here and now
  ranks under "Do this first"; waiting work returns on its own once its time comes. Triage uses
  the cheapest model of the backend chosen with `/backend` (Haiku on Claude, the cheapest model in
  Codex's catalog on Codex) as a one-shot, tool-less call. A value a person sets always wins and is
  pinned. `CCDB_CONSOLE_TRIAGE=0` turns it off.
- **Ebi AI Console: several places at once** (#961) — the Focus view's "I am at" bar takes more
  than one place (home and the work PC); work bound to any of them counts as here.
- **Ebi AI Console: places** (#933) — tag work that can only be done at home, at the office or on
  the work PC with the 📍 button, say where you are, and work bound elsewhere moves out of the
  way. Places are managed (add, rename, delete — every item follows) from the screen and
  `/console/api/places`.
- **Ebi AI Console: control running work** (#984) — the nav shows running / limit with − / + to
  change the concurrent-session limit on the spot (kept across restarts); threads get one-click
  ⏸ Pause, ■ Stop, ▶ Resume, and ⏫ First / ⏬ Later while waiting for a slot.
- **Ebi AI Console: pin what you are working on** (#978) — 📌 (or `p`) pins a thread; pinned
  threads lead every list under a highlighted "Working on now" strip, on every device.
- **Ebi AI Console: hide finished items** (#972) — a header switch (or `h`) leaves done items out of
  every list but Done, remembered per browser.
- **Ebi AI Console: preview files in place** (#969) — text, Markdown, HTML (sandboxed, no
  scripts), CSV, JSON, logs and code open in a viewer instead of downloading, for delivered files
  and chat attachments alike. Files can also be attached when writing down new work.
- **Ebi AI Console: attach any file** (#950) — paste, drop or pick (📎) any file into a reply, not
  only images; up to 10 per reply, 50 MB each (images 10 MB, still checked by their bytes). The
  agent gets each file by local path; the original name is kept, sanitised.
- **Ebi AI Console: context usage per thread** (#946) — each row shows how full the thread's
  context window was after its last turn ("🧠 45%", amber from 70%, red from 90%), and the
  detail header shows used / window ("182k / 200k"), read from the session table.
- **Ebi AI Console: due dates on every row** — "Due 10/14 18:00 (in 2d)", highlighted within a day,
  "overdue" in red, "No due date" when none.
- **Ebi AI Console: everyday use** (#938) — resizable columns; the conversation keeps its room and
  scroll position; chime, toast, unread marks and desktop notifications when something comes to
  you; images from chat threads and agents preview in place, and can be pasted into a reply;
  slash commands, skills and CLI built-ins autocomplete in the reply box, with a real `/compact`
  for Codex conversations through `codex app-server`; one guarded click finishes a thread, with
  undo; tool calls of console conversations are kept as a log behind the "⚙ Activity" button
  (#930).

- **Ebi AI Console: Recent view** (#927) — every item, finished ones included, newest activity
  first and grouped by day, with each row naming the list it lives in now. In the nav and on
  `g u`. See [docs/console.md](docs/console.md).

- **Reserved restart** (#915) — `POST /api/restart` holds the session queue: running turns
  finish, every new request (chat, console, scheduler, spawn) queues instead of starting, and the
  bot restarts as soon as nothing is running. Everything that was queued then runs after the
  restart, in queue order. `GET /api/restart` shows the state, `DELETE /api/restart` cancels and
  lets the queue go. Restarts with `CCDB_RESTART_COMMAND` when set, otherwise closes the bot for
  its supervisor to start again. See [docs/session-queue.md](docs/session-queue.md).

### Fixed

- **A token sign-in can add passkeys again** — in a browser signed in with the console token,
  **🔑 Passkeys → Add a device** answered 401 because the passkey screen did not send the token (#979)

- **Windows: console triage and Codex `/compact` start npm `.cmd` CLIs** (#937) — they are
  resolved to `node` + script (current cmd-shim wrappers included) and never run through
  `cmd.exe` with untrusted arguments.
- **Ebi AI Console conversations resume after a bot restart.**

- **A turn queued at shutdown no longer loses the user's message** (#915) — it used to be resumed
  with the generic "bot restarted" prompt; it now replays the message it was waiting to send,
  in Discord threads and Ebi AI Console conversations alike.

- **Ebi AI Console: sign in with Google, Entra ID or any OIDC provider** (#894) — optional, next
  to passkeys and without Cloudflare in front. Set `CCDB_CONSOLE_OIDC_ISSUER`, `_CLIENT_ID`,
  `_CLIENT_SECRET`, `CCDB_CONSOLE_ORIGIN` and `CCDB_CONSOLE_ALLOWED_EMAILS`. Authorization code
  flow with PKCE, browser-bound `state`, `nonce`, and ID-token verification against the issuer's
  keys. The provider must assert `email_verified: true`; taking an email off the allowlist ends
  its sessions at once.

- **Passkey sign-in for the Ebi AI Console** (#893) — the console now signs you in with a passkey
  (WebAuthn, user verification required) by default, so setting `CCDB_CONSOLE_PORT` alone gives
  phishing-resistant multi-factor sign-in with no third-party account. The first passkey is
  registered with a single-use setup code that ccdb writes to its log; more devices are added
  from a signed-in one. Sessions are server-side (`HttpOnly`, `SameSite=Strict`, only a hash is
  stored). Cloudflare Access and `CCDB_CONSOLE_TOKEN` keep working unchanged. Requires the
  `[console]` extra, which now includes `webauthn`. See ADR-0012.

- **Live view, Stop and file downloads for Ebi AI Console conversations** — while a console
  conversation runs, the detail view shows the tool calls, the answer as it streams and a Stop
  button (`GET /console/api/items/{id}/live`, `POST …/stop`). Files the agent delivers are kept
  next to the session database and downloadable from the conversation
  (`GET /console/api/files/…`, authenticated, path-checked). The file-delivery guidance in the
  system prompt now names the frontend the conversation is on instead of always saying Discord.

- **Ebi AI Console: captured work starts right away** (#879) — quick capture hands the item
  to an agent by default (`POST /console/api/items` with `start: true`). A checkbox next to
  the input, remembered per browser, turns it back into "just write it down".

- **Run ccdb without Discord** (#891) — `CCDB_FRONTENDS` accepts `console`, and a list without
  `discord` (`console`, `console,teams`, `teams`) runs headless: no Discord login, no
  `DISCORD_BOT_TOKEN` or `DISCORD_CHANNEL_ID`. The scheduler and the wait watcher still run (a
  headless bot's `wait_until_ready()` returns at once), and the Ebi AI Console becomes the primary
  frontend, so scheduled tasks open console conversations. A headless configuration nobody could
  reach is refused at startup.

- **The Ebi AI Console owns the conversations it starts** (#889) — starting written-down work from
  the console used to open a Discord thread, so every console task also appeared in Discord and
  the console could not start work without a chat platform. It now runs in a conversation the
  console owns: a `ConsoleSurface` / `ConsoleFrontend` on the same frontend seam as Discord and
  Teams, driven through the same session runner. The transcript is stored in the session database,
  replies resume the same session (queued behind a running turn), and outcome markers — set by the
  agent through `/api/threads/{id}/…` or by the runner on error and AskUserQuestion — show on the
  board. Chat threads still appear and can be replied to as before. See ADR-0011.

- **A scheduled task can pin its backend and model** — `POST /api/tasks` and
  `PATCH /api/tasks/{id}` take an optional `backend` (validated against the same list `/backend`
  accepts) and an optional `model`. Until now a task ran on whatever `/backend` resolved to when
  the master loop fired it, which is the right default — switch the deployment to Codex and the
  nightly jobs follow — but it makes the agent a task runs on an ambient property of the
  deployment: a digest that belongs on a cheap model, or a task written against one agent's tool
  vocabulary, moved silently with the humans. `model` is accepted **only together with**
  `backend`, because a model id belongs to one backend; alone it would be handed to whichever
  backend happened to be active and fail there every night rather than be refused once, at
  registration. The pair is validated against the state the task ends up in, not the fields one
  request carries, so clearing the backend out from under a stored model is refused too.
  `/effort` is deliberately not pinned — it still resolves from the settings of the backend the
  task runs on, so an effort change still reaches pinned tasks. `scheduled_tasks` gains nullable
  `backend` and `model` columns (auto-migrated); an unpinned task behaves exactly as before, which
  is what every task created before this does.

- **Ebi AI Console** (#870) — an API-first triage screen on its own listener
  (`CCDB_CONSOLE_PORT`, off by default). Inbox of threads waiting on the human, running work,
  a project/parent tree, priority P0–P3, due dates, snooze, quick capture and "hand to an agent",
  reply and done from desktop or phone. Status is derived from existing markers, running turns
  and spawn lineage; only priority/due/snooze/project/parent live in the new `work_items` table.
  Always authenticated (Cloudflare Access JWT with an email allowlist, and/or a bearer token);
  refuses to start otherwise. See `docs/console.md` and ADR-0010.
- **Ebi AI Console: readable threads** — messages render as Markdown, the relay's own activity
  (tool calls, status lines, automatic prompts) is hidden unless asked for, each column scrolls on
  its own, the reply box is larger, and quick capture takes a note under the title.
- **Waits** (#854) — `POST /api/waits` lets a session end its turn (freeing its concurrency slot)
  while CI/CD runs. ccdb re-runs the registered probe (`argv`, no shell, relay credentials
  stripped) every `interval_seconds` and resumes the thread with a fixed
  `[WAIT FINISHED — automatic continuation]` prompt when the probe says done
  (`pending_exit_codes` / `done_values`), the wait times out, or the probe fails 5 times in a
  row. Waits are stored in the session database and survive restarts (a resume cut off by a
  restart or a failed delivery is retried); threads with one carry ⏰. Re-registering the same
  probe returns the live wait. Disabled when execution modes other than `host` are allowed.
  `GET` / `DELETE /api/waits` list and cancel. The system instructions and the PR completion gate
  tell agents to register a wait instead of watching pipelines in the turn (only where waits
  work), and the gate stays quiet while the thread has an active wait. On by default
  (`enable_waits=False` to turn off). See `docs/waits.md`.
- **Steerable session queue** — when every `MAX_CONCURRENT_SESSIONS` slot is busy, the waiting
  message now carries **⏫ Run this next** / **⏬ Let others go first** buttons. `/queue` shows
  running and waiting threads from any channel and can also **pause** a running thread: it is
  interrupted to free its slot and resumes automatically (same session, via `--resume`) once the
  threads it yielded to are through. Pausing is refused when nothing is waiting. The same
  controls are on the REST API: `GET /api/slots`, `POST /api/slots/{thread_id}/{prioritize|defer|pause}`.
  No configuration needed. See `docs/session-queue.md`.
- **Account pools** (#821) — `CCDB_ACCOUNT_POOLS_FILE` names a TOML file of pre-logged-in Claude
  Code / Codex profile directories per backend and a strategy (`priority`, `sticky`,
  `round_robin`, `most_headroom`). Each session or turn runs as the chosen profile; a thread that
  moves keeps its session by copying the transcript into the new profile; a quota rejection marks
  the profile exhausted and names (or, with `retry_on_exhaustion`, retries on) the next one.
  `/usage` lists every profile. Storage is additive (`usage_stats` is untouched and keeps the
  relay's own login; named profiles go to `account_usage_stats`), so reverting is safe.
  Model-scoped limits (Opus-only, per-model Codex) do not exhaust a profile unless listed in
  `windows`. Credentials in the environment (`ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`,
  `OPENAI_API_KEY`, …) override profile logins; a startup warning says so. Discord chat turns
  now record their rate-limit windows, so `/usage` has data without Teams. The relay never
  handles tokens; complying with each vendor's terms is the operator's responsibility. See `docs/account-pools.md`.
- **Execution environments** (#823) — the operator chooses where agent CLIs run (`bwrap`,
  `container` and `ssh` are preview; use a dedicated `CLAUDE_CONFIG_DIR` / `CODEX_HOME` with them):
  `host` (default, unchanged), `native` (Claude Code's sandbox via `--settings`, Codex
  `--sandbox workspace-write`; pi refuses), `bwrap` (read-only host, writable working directory and
  agent state, private `/tmp`, no `sudo`, the relay's `.env` / `~/.ssh` / Docker socket hidden),
  `container` (`docker run --rm -i` with your image; sample `deploy/agent-container/Dockerfile`) or
  `ssh` (a remote host). Under `bwrap`, `$HOME` is an empty tmpfs with only the working directory,
  the agent's state and the CLI's install bound back, so `~/.config/gh`, `~/.aws`, other repositories
  and the relay's `.env` are absent by construction. The agent's own hook/config files (`settings.json`,
  `~/.claude.json`, `~/.codex/config.toml`, plugins, skills, a plain repository's `.git`) are read-only so a
  sandboxed run cannot arm a later unsandboxed one, and the user runtime directory (systemd user
  bus), the system D-Bus socket and agent sockets are hidden. `CCDB_EXECUTION_MODE` sets the default and `CCDB_EXECUTION_ALLOWED_MODES`
  the allowlist; `/sandbox` (limited to `allowed_user_ids`, like `/skill`; `/backend`, `/model`, `/effort`,
  `/engine-status` and `/ollama pull|rm|use` now are too) picks a mode per thread
  from that list only. Preflight failures and
  misconfiguration fail the turn with one sentence and start no process; the completion notice
  shows the environment that served the turn. See `docs/execution-environments.md` and ADR-0008.

- **Bundled manager skill** (#807) — `skills/relay-thread-manager/SKILL.md` teaches an agent to
  run worker threads on top of `/api/spawn`, `/api/sessions` lineage and the relay: self-contained
  briefs, tracking children, relaying within the limits, verifying reports, escalating, and
  closing with `✅`. Plain `curl`, so Claude Code and Codex can both use it.

- **"Your move" is split by what is expected** (#801) — `❓` now means a reply is enough; `👀`
  (new, `POST /api/threads/{thread_id}/review`) means a deliverable is waiting for the human to
  look over, and `📋` (new, `POST /api/threads/{thread_id}/action`) means a task the human has to
  do outside the chat — a todo. Exclusive with `✅` / `⚠️` like the others, cleared on the next
  human reply. `CCDB_REVIEW_THREAD_MARKER` / `CCDB_ACTION_THREAD_MARKER` change or disable them.

- **Thread titles show whose move it is** (#787) — besides `✅` (done), a thread whose turn ended
  on a question only the human can answer gets `❓` (an open AskUserQuestion, or the agent calling
  the new `POST /api/threads/{thread_id}/waiting`), and one whose turn failed gets `⚠️`. These
  three are exclusive, sit in front of `⏰`, and a human reply clears them. Per-message states such
  as "running" stay on the reactions: Discord allows two renames per ten minutes per thread.
  `CCDB_WAITING_THREAD_MARKER` / `CCDB_ERROR_THREAD_MARKER` change or disable them.
- **Threads waiting on a scheduled task are marked** (#783) — while an enabled task will post into
  a thread (`POST /api/tasks` with `thread_id`, or a `ScheduleWakeup` bridged to one), the
  scheduler prefixes its title with `⏰`, and removes it when a one-shot fires or the task is
  disabled or deleted. The title is reconciled from the task table, so every way of registering a
  task is covered. `CCDB_SCHEDULED_THREAD_MARKER` changes the marker (empty disables it).
- **Threads can be marked ready to close** (#769) — when a thread's work is fully finished, the
  agent tells the user the thread can be closed and calls `POST /api/threads/{thread_id}/done`,
  which prefixes the title with `✅`. A new human reply removes the marker; a retitle never carries
  it forward. `CCDB_DONE_THREAD_MARKER` changes the marker (empty disables it and the instruction).
- **pi threads can use Claude Code plugin skills** — pi does not read Claude Code plugins, so a
  thread switched to pi lost every plugin skill. The pi runner now passes the `skills/` directory
  of each enabled, user-scope plugin as `--skill`, resolved per turn so plugin updates are picked
  up. A user's own skill still wins a name collision. `CCDB_PI_CLAUDE_PLUGIN_SKILLS=0` turns it off.

### Fixed

- **Teams sync no longer files an unchanged message as an edit** (#790) — a hash with a different
  scheme prefix (`fnv1a:` → `fnv1a2:`) re-keys the stored message without writing `_history`, an
  attachment already on disk keeps its `📎` link when a later push does not declare it (Teams
  lazy-loads images), and a duplicated attachment name renders once.
- **`/rewind` no longer wipes non-Claude sessions** — rewind only understands Claude session JSONL,
  so on a Codex/local/pi/AG-UI thread the history lookup missed and fell through to a full reset.
  It now replies that rewind is unsupported for that backend and leaves the session untouched.

## [4.2.0] - 2026-09-22

### Fixed

- **Post-merge automation no longer races a polling timeout** (#752) — owner PRs now enable
  auto-merge with `ADMIN_PAT`, making the eventual merge user-attributed. GitHub therefore emits a
  `main` push event and closes linked issues natively. A new lightweight `post-merge.yml` workflow
  reacts to that event to trigger the EbiBot upgrade, docs sync, and patch-version dispatch; the
  40-minute polling loop and its explicit issue-closing workaround are gone. PR #758 verified the
  exact auto-merge path end to end. CI and CodeQL continue to run on pull requests and schedules,
  but not again on the resulting push, avoiding duplicate work on the single-capacity runner.

- **Merging a PR closes the issue it links again** (#739, #747, #753) — `Closes #123` did nothing
  when the merge was completed by `github-actions`, and said nothing either. Measured across the
  last 25 merges: a PR merged by the repository owner closed its issue in 1-2 seconds, and not one
  merged by `github-actions` ever did; the ones that looked closed had been closed by hand, minutes
  to hours later. `auto-approve.yml` now closes the PR's `closingIssuesReferences` itself once it
  sees the merge. That loop is the fix, not a safety net for the `issues: write` it was first
  credited to — measured on the merge that shipped it, the permission was present and both linked
  issues were still open eight seconds later, until the loop closed them. Auto-merge is completed by
  GitHub afterwards and does not carry the permissions of the job that enabled it; `issues: write`
  is there so the loop can run. The README example said the reverse in both languages, which would
  have handed the same silent loss to anyone who copied it, and now carries the measurement and the
  loop.

- **Waiting for the merge no longer gives up before CI finishes** (#742) — the post-merge poll ran
  for 15 minutes and then reported success, while the required checks now queue for 20 to 40 minutes
  on the single-capacity self-hosted pool. Everything downstream of that loop — the upgrade webhook,
  the docs-sync webhook and the version-bump dispatch — was skipped in silence whenever it timed out,
  which it did twice on the day #725 was fixed. The window is 40 minutes, a PR closed without merging
  ends the wait quietly, and a genuine timeout now fails the job instead of hiding.

- **A drifted `uv.lock` no longer wedges the bump** (#731) — the bump rewrote the editable entry
  with a substitution keyed on the version that entry was expected to hold, so once a manual release
  updated `pyproject.toml` alone the substitution matched nothing and the guard stopped every bump
  that followed. The version is now matched by its position inside the entry, which repairs the
  drift instead of stalling on it, and `uv.lock` is brought back in step with `pyproject.toml`. The
  bump issue is also created only after the branch is pushed, so a failed push leaves no orphan.

- **Automatic patch bumps work again** (#725) — `auto-version-bump.yml` pushed the bump straight to
  `main` with an admin PAT, on the assumption that an admin bypasses the branch ruleset. The
  `issue-driven-main` ruleset is created with an empty bypass list on purpose, so every run since
  2026-09-17 was rejected with `GH013` and the version stayed at 4.0.27 until it was raised by hand.
  The workflow now opens an `auto/bump-vX.Y.Z` pull request instead, with an issue of its own so the
  required `require-linked-issue` check passes, and `auto-approve.yml` merges it once CI is green.
  The PAT authors the branch, issue and PR as a real user — the two earlier PR-based attempts were
  reverted because a `GITHUB_TOKEN`-authored PR fires no `pull_request` events and its required
  checks never run. Merges that land while a bump PR is open collapse into that one bump, and the
  bump PR's own merge no longer dispatches a bump for itself.
- **`/model` now suggests pi models, and a pi deployment can pin a default** (#729) — the pi
  backend shipped with no entry in the autocomplete's suggestion table, so `/model set` offered an
  empty dropdown and the model behind pi was effectively unreachable from Discord. Suggestions are
  now discovered from pi's own on-disk catalog (`~/.pi/agent/models-store.json`) merged with the
  operator's hand-declared providers (`~/.pi/agent/models.json`) — the same read-a-local-file stance
  as Codex, no extra vendor call — and are offered fully qualified (`anthropic/claude-opus-5`),
  because pi's bare `--model` is a fuzzy pattern whose resolution is not ccdb's choice to make.
  `CCDB_PI_HOME` points at a non-default pi config directory; `CCDB_MODEL_DISCOVERY=0` still opts
  out. Leaving the model unset is not neutral either: pi then picks its catalog's own first-ranked
  model, which on pi 0.85.1 is `anthropic/claude-opus-4-8` — an account without that entitlement got
  a `400` on every turn with no way to change it. `CCDB_PI_MODEL` pins a deployment default, and
  `/model set` overrides it per thread or globally.

## [4.1.0] - 2026-09-22

### Added

- **pi as a fifth backend** (#719) — [pi](https://github.com/earendil-works/pi) normalises many
  providers behind one CLI, reads `AGENTS.md` and skills on its own, and runs a subscription the
  operator already pays for, so it is a CLI-spawn backend like Claude Code and Codex rather than
  something to reach through AG-UI. `/backend pi`, `/model <provider>/<id>` and `/effort` (pi's
  thinking level, which includes `off`) work the same way they do elsewhere; `--append-system-prompt`
  is native, so the lounge and concurrency notice need no config-override workaround. **The backend
  refuses to spawn until `CCDB_PI_ALLOW_UNSANDBOXED=1` is set**: pi documents that it has no sandbox
  and no approval loop in the non-interactive modes ccdb uses, so there is no `permission_mode` to
  map, and a control ccdb cannot provide is surfaced rather than quietly dropped (ADR-0007). The
  parser is built from recorded runs of pi 0.85.1, because three behaviours differ from the
  published event list — the terminal event is `agent_settled`, usage is per assistant message, and
  a failed turn arrives as an ordinary `message_end` with `stopReason: "error"` and exit code 0,
  which a trusting parser would render as a successful empty answer. See `docs/pi-backend.md`.

- **Spawn lineage: parent and child titles now match** (#700) — the `🤖` marker said a thread was
  started by an agent but not by *which* agent, so several concurrent fan-outs read as one flat pile
  of identical titles. `POST /api/spawn` takes `parent_thread_id`; both ends then carry the same
  two-character family code (`🤖K2` on the child, `🌳K2` on the parent, `🤖K2 🌳P9` on a child that
  spawns in turn). The code is *derived* from the parent's thread ID rather than allocated, so any
  component holding the ID recomputes it — a lost database costs the lineage records, never the
  lineage display. The link is recorded in a new `thread_lineage` table and surfaced in
  `GET /api/sessions` as `parent_thread_id` / `family` / `children`, so a session managing a fan-out
  reads its own tree instead of parsing titles, and both threads get a one-line cross-link. The
  parent is renamed once, not per child: Discord allows two renames per ten minutes, and retagging
  per spawn would fail partway through a fan-out. Renaming, cross-linking and recording are each
  best-effort — none of them can fail a spawn that already succeeded. Omitting `parent_thread_id`
  keeps the previous behaviour. `CCDB_SPAWN_PARENT_MARKER` mirrors `CCDB_SPAWN_THREAD_MARKER`.

- **Agent-spawned threads are recognisable in the channel list** (#691) — a thread created through
  `POST /api/spawn` (one session starting another) was indistinguishable from a thread a person
  opened by posting in the channel, and Discord exposes no per-thread colour, badge or icon, so the
  title is the only surface available. The name the spawning agent chose is now prefixed with a
  marker (`🤖 Nightly Triage`) rather than replaced, applied where the final name is assembled
  instead of asked of the caller — an agent that has to remember a convention will eventually
  forget it, and the one thread that then looks human-authored is exactly the one worth noticing.
  Marking is idempotent and survives the 100-character limit by trimming the tail, never the head.
  `CCDB_SPAWN_THREAD_MARKER` changes the marker; an *empty* value disables it and is honoured as an
  explicit opt-out rather than folded back into the default. `/fork` and session resume are
  unmarked: they carry their own prefixes and a human asked for them.

- **GPT-6 is selectable, and the Codex model list stops going stale** — `/model`'s Codex suggestions
  were a hardcoded quartet (`gpt-5.6-sol`, `gpt-5.5`, `gpt-5.5-codex`, `o4-mini`), two of which no
  longer exist, and the newest generation was not among them: picking GPT-6 meant knowing the slug
  `gpt-6-astra` by heart and typing it blind. Codex now gets the same treatment Claude got in
  decision 11, without ccdb calling a vendor: the Codex CLI already fetches its own catalog and
  writes it to `$CODEX_HOME/models_cache.json`, so `codex_model_choices()` reads that file, drops
  the entries the CLI marks `hide` (auto-review, reserve capacity), and orders the rest by the
  catalog's own `priority` — GPT-6 leads the dropdown as soon as the Codex CLI has seen it, with no
  ccdb release. A host that has never run the Codex CLI, an unreadable catalog, or
  `CCDB_MODEL_DISCOVERY=0` all degrade to a short static list (now GPT-6-first). Relatedly,
  `/effort` accepted `minimal/low/medium/high/xhigh` only, so the two levels GPT-5.6 and GPT-6
  actually added — `max` and `ultra` — were rejected by ccdb before the CLI ever saw them, capping
  the newest models below their own ceiling; `VALID_CODEX_EFFORTS` is now the union across models
  (the CLI still rejects a level its selected model does not support, and that error reaches the
  thread).

- **The deploy-drift check now also catches a bot that simply never restarted** — it answered one
  question ("is a forgotten `make dev-on` worktree in production?") and returned `OK: main-tree
  mode` for everything else, which is a guard that reports on the case it was written for and waves
  the rest through. Main-tree mode has its own silent staleness: the checkout only pulls in
  `pre-start.sh`, so a bot that has not restarted keeps serving whatever was merged before it
  booted, while the tree says `main` and every `git pull` keeps succeeding. The check now compares
  the *running process* against `origin/main` — commits merged after the service's
  `ActiveEnterTimestamp` are the ones not running — and reports how long the oldest of them has
  been waiting. Because restarts are batched deliberately (an in-flight session does not survive
  one), it reports from day one but only exits 1 past `CCDB_STALE_DAYS` (default 3). A machine
  without systemd, or an unreadable unit, says so instead of silently passing. `CCDB_SERVICE`
  overrides the unit name.

- **`scripts/check-deploy-drift.sh` (also `make drift`)** — reports when the bot is loading code
  that is not on `origin/main`. `make dev-on` is the right tool for testing a change against real
  Discord traffic, but nothing expires it: `pre-start.sh` printed one line at boot and never
  mentioned it again, so a forgotten dev worktree can keep a side branch in production for days
  while every merged PR appears to deploy and does not. The check names the worktree and branch,
  states whether that commit is an ancestor of `origin/main`, counts how many merged commits are
  therefore not running, and reports how long dev mode has been on. `pre-start.sh` now prints the
  full report instead of the single line. Exit codes: 0 clean, 1 drift, 2 marker points nowhere.

### Fixed

- **`auto_start=false` seeds are no longer truncated to their first message** — a spawn seed longer
  than Discord's 2,000-character limit is posted as several messages by `spawn_session`, but
  `_fetch_seed_context` read only message #1. The Claude session that started on the human's reply
  therefore woke up with a seed cut off mid-sentence, invisibly, and worse the longer the seed was
  (a daily news digest lost most of its items). It now reads the leading run of bot messages,
  stopping at the first human message, bounded by `SEED_CONTEXT_MESSAGE_LIMIT`.

- **`POST /api/spawn` honours `user_id`** — the field was already being sent by callers and silently
  dropped, so a spawned thread never appeared in the requester's joined list and the miss looked
  like success. The user is now added as a thread member before the seed message is posted, matching
  what `/api/ingest` already did for the bot owner. A malformed `user_id` is a caller bug and is
  rejected with 400; a Discord-side failure to add the member is only a visibility miss and is
  suppressed, because a spawn that already created the thread and started Claude must not be
  reported as failed.

- **`.gitignore` covers `.env.*`, not just `.env`** — dated backups of the environment file
  (`.env.bak-…`) sat untracked-but-not-ignored beside the real one, each holding a live bot token,
  so a single `git add -A` staged a working credential. GitHub push protection caught one such
  commit before it left the machine; the ignore rule removes the trap rather than relying on the
  catch. `.env.example` is re-included explicitly so the template stays tracked.

### Changed

- **Thread-completion recording is opt-in, off by default** — deleting a thread is an everyday,
  destructive act, and having it silently start a Claude session is a surprise. `/thread-completion
  on|off` throws the switch and the answer is stored, so it survives a restart; the environment
  variables now decide only whether the switch exists. The state is re-checked after the debounce
  window, so turning it off during the wait drops the pending batch. Anything other than a stored
  "on" — no settings repo, no value, a failed read — is off, because the absence of an answer is
  not permission.

- **`ThreadCompletionCog`'s prompt is external** (`THREAD_COMPLETION_PROMPT_FILE`) — where a
  completion record goes is one person's note-taking convention, and this repository is public. The
  Cog keeps the generic half (batching, session/transcript resolution, the manifest) and reads the
  instance-specific instructions from a file outside the repo. An unreadable path falls back to a
  generic prompt rather than dropping the batch.

### Added

- **A test that fails when shipped source names a real person** — `examples/ebibot` is a real
  instance's configuration, so a docstring explaining why a Cog exists is exactly where personal
  detail leaks in. The check is narrow on purpose: names, not topics.

### Added

- **`find_transcript(session_id, root)`** in `claude_code_core.transcript_search` — resolves one
  session's transcript without knowing its working directory. A thread can be deleted; its
  transcript can't, so anything that wants to say something about a finished conversation after the
  thread is gone needs this. The id is validated before it reaches a filesystem glob.
- **`ThreadCompletionCog`** (EbiBot example) — treats "the user deleted the thread" as "that work is
  finished". Deletions are batched over a quiet period, resolved against the session rows and
  on-disk transcripts, written to a manifest, and handed to one Claude session that files the
  records. Threads that never held a session (notification threads) are dropped, and the Cog's own
  record threads don't re-trigger it. Disabled unless `THREAD_COMPLETION_CHANNEL_ID` is set.

### Fixed

- **EbiBot's own Cogs kept the 24-hour thread window** — `alert_responder` and `job_failure_triage`
  passed `auto_archive_duration=1440` literally. They now use the shared constant, and the
  architecture test scans `examples/ebibot/cogs` too.

- **Threads stay in the channel's thread list for a week instead of an hour** — every
  `create_thread()` call site now asks for Discord's maximum auto-archive window (7 days) via the
  shared `THREAD_AUTO_ARCHIVE_MINUTES` constant. Chat threads had been created with a 60-minute
  window, so a conversation dropped out of the sidebar an hour after the last reply and looked
  deleted; the other call sites silently inherited discord.py's 24-hour default. An architecture
  test fails when a new call site forgets the keyword.

- **Teams session cards now leave the running state when a turn ends** — teardown removes and
  unregisters the Stop action, then flushes the final card repaint so the completed or error status
  is visible immediately instead of leaving a stale working card behind.

## [4.0.0] - 2026-08-11

### Added

- **Microsoft Teams as a production frontend** — the normal launcher can run Discord and Teams in
  one process with `CCDB_FRONTENDS=discord,teams`. A public receiver verifies Bot Framework
  activities and enqueues them without holding the bot client secret; a private `ActivityPuller`
  polls outbound, invokes the same real session runner Discord uses, and posts results back to Teams.
- **A complete Teams operator guide** — documents Entra registration, Azure Bot, separate queue
  credentials, public receiver deployment, private host configuration, generated app packaging,
  tenant consent, staged validation, security boundaries, and troubleshooting.
- **A unified backend guide** — explains Claude Code, OpenAI Codex, guarded local, and AG-UI choices
  independently from Discord or Teams.
- **Curated v4 release notes** — make the product boundary and 3.x compatibility position explicit.

### Changed

- **The public product contract is frontend × backend** — any supported chat frontend can select any
  supported backend per conversation while sharing persistence and coordination.
- **Release version is 4.0.0** — the major version communicates the combined multi-frontend product
  and Teams deployment boundary. Existing package names, commands, settings, data, APIs, default
  backend, and Discord-only startup remain compatible.

## [3.4.0] - 2026-08-11

### Fixed

- **Teams rejected every genuine inbound request — the token claim is `serviceurl`, not `serviceUrl`** — found by pointing a real Teams tenant at the endpoint for the first time. The signature, issuer, audience and expiry all verified; the request then died on the last check with "token has no serviceUrl claim". Measured on a live Bot Framework token, the claim set is exactly `['aud', 'exp', 'iss', 'nbf', 'serviceurl']` — the camelCase spelling that appears throughout the activity *body* does not exist in the token. **The whole suite was green the entire time**, because the fixtures were built with the same wrong name the implementation read: a test that constructs its own input cannot catch a wrong assumption about that input. Both spellings are accepted now, and `TestTheClaimNameIsLowerCase` pins the real one along with the reason it went unseen.

### Added

- **AG-UI agents as an optional backend** — `AgUiBackend` sends standard `RunAgentInput` requests to a configured HTTP(S) endpoint and maps JSON SSE lifecycle, text, reasoning, and tool events into the relay's existing `StreamEvent` contract. Select it with `/backend agui` or `CCDB_BACKEND=agui`; Discord thread identity is preserved as the AG-UI `threadId`, and images are sent as inline base64 input. The transport is isolated behind the `agui` optional dependency and treats the endpoint as a security boundary: URL credentials and redirects are rejected, bearer tokens are stripped from child CLI environments, response details are bounded, and oversized SSE frames fail closed. Durable HITL resume, state/activity rendering, protobuf, and client tools remain explicit follow-ups. (#605, #607)

- **Teams can run without putting the session host on the internet — `claude_teams.relay`** — Discord was safe in a way that had nothing to do with the code: the transport was outbound only, so the machine running coding-agent sessions never appeared on the internet's attack surface. Teams requires inbound HTTPS, but *where* that inbound lands is a choice. A disposable receiver takes the request, verifies the token, and puts the activity on a queue; the session host **polls that queue outbound** and replies straight to the Bot Connector, also outbound. The host opens no listening port — the Discord shape, restored on a platform that does not offer it. The receiver holds the bot's *public* application id and a write credential for one queue, and **no client secret**, because it never replies: owning it yields the traffic passing through from that moment on, not the ability to speak as the bot, read past conversations, or reach the host. It verifies rather than forwarding, because forwarding would make the queue the trust boundary and put the Bot Connector's keys on the private machine; the envelope records what was checked, so the host's trust is auditable rather than assumed, and carries the **token's** `serviceurl` rather than the body's copy — the distinction that stops a replayed token redirecting the host's authenticated calls, and one that moving machines must not quietly lose.
- **The failure modes that come with a queue, handled rather than discovered** — acknowledgement is separate from delivery, so a host that dies mid-handler gets the message again instead of losing it (a user's message that vanishes because a process restarted is indistinguishable from a bot that ignored them). That makes duplicates possible, so the puller filters by activity id: running a session twice for one message is worse than the crash that caused the redelivery. A message that fails every time is dropped after a bounded number of deliveries, loudly and with its id, because the alternative blocks every message behind it. An unreadable one is dropped immediately — unreadable now is unreadable next time. And a poll that returns nothing pauses, because a queue with no long poll would otherwise turn the loop into a spin against it.
- **`python -m claude_teams relay`** — the receiver as a one-command process, plus an Azure Queue Storage client written against the REST API rather than the SDK: four calls, and smaller than the import would be. Queue Storage speaks XML alone among these APIs and is parsed with `defusedxml`, because the document arrives over a network as bytes this process did not write whoever is nominally at the other end. Pop receipts are encoded with `safe=""` — the default leaves `/` alone, and a half-encoded receipt makes the delete silently target something else, so the message comes back forever. See `docs/teams-relay.md`, which states the cost too: a card press is acknowledged before anyone knows whether the prompt is still live, so feedback precision is traded for keeping the host off the internet.
- **`python -m claude_teams serve` — an endpoint that only echoes** — bringing a Teams app up the first time means checking a chain (Entra app, service principal, Azure Bot, messaging endpoint, manifest, resource-specific consent, token validation) where any broken link produces the same symptom: silence. A process that *only* echoes turns that into one question with one answer, and while it runs, the thing reachable from the internet cannot start a session even if it is compromised. It binds to loopback by default, and its health check identifies nothing about the deployment — a health endpoint is the most-scanned URL on any host, and one that names what it fronts is free reconnaissance.
- **`TeamsFrontend` — Teams becomes reachable by everything ccdb already does** — the scheduler, the webhook trigger and the REST API all reach a conversation through this seam without knowing which platform it lives on, and it passes `check_frontend`, the same contract `DiscordFrontend` passes. The awkward part is that a Teams address is two things: the conversation id *and* the regional Bot Connector that owns it, and the `frontend_threads` ledger records only the first. So the frontend learns `serviceUrl` from inbound traffic and a deployment can configure its tenant's (`CCDB_TEAMS_SERVICE_URL`) — which is what lets a scheduled follow-up post after a restart. With neither, a conversation resolves to **`None`**: knowing a conversation exists and not where to post to it is not a surface, and inventing a host would send a session's output somewhere nobody is reading. Creating one without a host raises instead, because that is a configuration error rather than an ordinary fact like a deleted thread. A key minted by another frontend resolves to `None` too — one ledger holds every platform's conversations, and handing back a Teams surface for a Discord key would post into the wrong platform entirely. Creating a conversation starts a new reply chain in the channel, which is what keeps Thread=Session intact on a platform whose threads are a property of a message rather than objects of their own. Every surface it hands out shares one prompt registry and one file registry, because the endpoint routes an inbound press to a single place and surfaces with registries of their own would each be unanswerable from it.
- **Text commands, because Teams does not have slash commands for bots** — Discord registers `/model` with the platform and gets autocomplete, validation and a UI; Teams offers a bot none of that, and its `commandLists` only pre-fills the compose box. So a command arrives as an ordinary message starting with a slash, and `claude_teams/commands.py` is the whole command surface. Only *registered* names count: `/tmp/build.log is missing` is a sentence about a path, and a router that parsed first and dispatched later would silently swallow it — here an unrecognised name is not a command and the text reaches the session unchanged. The caller can also tell "not a command" from "the command produced no output", which are the two things that must not be confused. The manifest's menu is generated from the same registry that dispatches, so a documented command that answers to nothing cannot happen; `build_manifest(config, commands=router.menu())` advertises exactly what a custom router handles.
- **Mentions are resolved by id and stripped from the prompt** — a channel message addressed to the bot arrives as `<at>Relay</at> fix the parser` with the mention repeated in `entities`. Whether the bot was addressed is decided from the entities and matched on **id**, not display name: names are neither unique nor stable, and a tenant can hold two apps that share one. The markup then comes out of the text before the model sees it — every mention, not only the bot's, because the tags are markup rather than content. Leaving them in makes a session learn to strip `<at>…</at>` itself, badly, and puts a typed `/model opus` somewhere no parser will find it. `raw_text` keeps what Teams delivered and `clean_text` is what the model should see, which is the distinction `InboundMessage` already draws.
- **Files reach a Teams personal chat, and a channel is told they cannot** — a bot cannot attach a file to a Teams message; what it can do in a personal chat is offer one. `deliver_files` sends a consent card per file, and on accept Teams returns a one-time upload URL to PUT the bytes to. A file that cannot be read or is over the capability's size limit is named and refused rather than dropped or truncated — a truncated file looks complete and is not. In a channel the files are named and the message says the contents were **not** sent, because consent cards are personal-scope only and writing into a channel's folder is a Graph permission this deployment does not hold. The conformance contract is therefore run **twice**: a personal chat passes all 18 checks, a channel fails exactly one, and the test asserts *which* one — an assertion that breaks in both directions, so the gap cannot quietly widen or quietly close.
- **The upload URL is checked before a byte moves** — the accept invoke carries it, which makes it the one place something off the wire decides where the contents of a local file are written. The host is matched against the domains Microsoft hands upload sessions out on, on the parsed hostname rather than by substring: `https://contoso.sharepoint.com@evil.example.com/` and `https://evil.example.com/?x=.sharepoint.com` both contain the suffix and neither is SharePoint. The invoke is authenticated, so this is defence in depth — and it is the difference between a file transfer and an exfiltration primitive if anything upstream is ever wrong. No `Authorization` header is attached to the upload, because the URL Teams returns is itself the credential and sending this deployment's token to a host it did not choose is the wrong instinct. A transfer is claimed once and bound to its conversation, exactly like a prompt.
- **A card press in Teams can now answer a prompt — and mostly, it cannot** — `prompt_choice` posts an Adaptive Card (a button per choice for a short list, a dropdown for a long or multi-select one), `prompt_form` posts one input per field, and pressing a control resolves the caller waiting on it. The interesting half is the refusals. An action arrives carrying whatever `data` the client sent: the Bot Connector proves *a Teams user sent it* and proves nothing about the payload matching a card this process posted, so `claude_teams/interactions.py` treats all of it as untrusted. **The conversation must match** — without that, someone who learns a prompt id can approve a tool run in a conversation they are not part of, and the session sees an ordinary approval with nothing odd about it. **The value must have been offered**, or a crafted action returns any string as "what the user chose". **Once only**, so a replay cannot answer the next prompt and a re-pressed Stop cannot interrupt the session after this one. **Only declared keys come back from a form**, because a card submit merges every input into the payload. Every refusal looks identical to the caller — one sentence, no reason — since "wrong conversation" and "expired" are both free information to whoever is probing. Prompt ids are unguessable rather than sequential; the conversation binding is the real control, but an id nobody can enumerate removes the class of attack that starts with guessing one.
- **Fail-closed, including the case where the prompt never arrived** — a timed-out `prompt_choice` applies `default_on_timeout`, which a tool-permission request sets to the denying choice, and the *same* fallback runs when the card could not be posted at all: a prompt nobody could see must not be safer to ignore than one nobody answered. The shared contract deliberately cannot check this — from outside, denying on timeout and inventing a denial return the same value — so it is proved in `tests/test_teams_prompts.py::TestFailClosed` by withholding the answer, which is the only place it can be.
- **Stop lives on the card** — Discord re-posts its Stop button to keep it in view because messages scroll away from it; in Teams the card is already the one message being kept current, so the control goes there. Disabling it removes the control *and* stops honouring its id, so a press that lands afterwards cannot interrupt whatever ran next.

### Changed

- **An invoke is answered in the HTTP response body, not with a bare 200** — a card press does not arrive like a message: Teams reads the response body as the answer, so the endpoint's usual `{"status": "ok"}` would show the user an error even though the press worked. Invokes now return an `InvokeResponse`; messages are unchanged. Unknown invoke names (Teams sends several ccdb does not implement, and more over time) are answered successfully rather than with a failure, which would surface as a broken bot.
- **Teams gets a surface, and the shared contract is pointed at it — `TeamsSurface`** — the same `check_surface` that keeps Discord honest now runs against the Teams class that ships, with the *transport* faked rather than the surface, so what is checked is the real implementation's own decisions. It reports **17 checks passed and 1 failed**, and the failure is pinned by name rather than skipped: a bot cannot attach a file to a Teams channel message, so `deliver_files` names the files and states that their contents were **not** sent. A run that went green while the bytes went nowhere would be exactly the kind of green worth distrusting, so closing the gap is what makes `tests/test_teams_conformance.py` pass and nothing else is. Prompts follow the same rule — they post the question and return `None`, which the contract defines as "unanswered" and which callers already handle by applying their own default; returning a *choice* would leave the caller unable to distinguish "the user allowed it" from "the surface invented allow". No Stop button is rendered either, because an `Action.Execute` nothing routes shows the user an error when they press it.
- **One card instead of a column of embeds** — Discord posts an embed per tool call and edits it, which is right where editing is cheap and there is no hourly ceiling. Teams allows 1,800 operations per hour per conversation, so porting that design would spend a long session's whole budget on scrollback and then go quiet. A tool starting, the status changing and a tool finishing are three events and one operation here — repaint — and three inside one interval cost one request. The card bounds its own activity list and truncates long text, because Teams refuses a payload over 28 KB and the refusal is invisible from the sending side: the update fails, the card freezes on its last good state, and the session looks stuck.
- **`UpdatePacer` — coalescing, not throttling** — throttling drops updates and queueing delivers them all late; coalescing delivers the *current* state on the next slot, which is the only state anyone wants to see. It coalesces **per target**, because the card and a streaming reply are different messages and the budget belongs to the conversation: one key would let a card repaint silently swallow a pending stream edit, and the answer would stop growing with nothing to see. The first update is immediate (a budget nobody is competing for should not cost latency), a failed update clears the slot rather than wedging the rest of the session's display, close drops what is pending rather than repainting a card the session has moved past, and waiting targets take turns so a fast-changing card cannot starve a stream.
- **A conversation now has an address — `ConversationRef`** — Teams has no single API host; each activity names the regional Bot Connector that owns its conversation. Most of what ccdb does is not a reply, so a scheduled task, a webhook and the REST API need that address without an inbound activity to hold. `BotConnector` gained `update_activity`, which is what makes the card and the streaming reply possible at all.
- **The Teams frontend gets its skeleton — `claude_teams`** — a sibling package to `claude_discord`, not a layer under it: both implement `claude_code_core.frontend`, neither imports the other, and the conformance suite now runs Teams against the numbers the *frontend* ships rather than a copy the test owned. `claude_teams/capabilities.py` is that single column — 80,000 characters per message, no bot reactions, files as links, and 1,800 updates per hour per conversation, which is what actually governs streaming (`min_update_interval` resolves to 2.0 s, so a once-a-second live timer would exhaust a long session's budget partway through). `supports_tables` / `supports_headings` / `supports_inline_images` stay off deliberately: Teams can render all three, this surface does not emit the markup yet, and a capability is a promise about the implementation rather than the platform's brochure. `TeamsConfig` turns the ways a Teams deployment silently receives nothing into named exceptions — a `public_host` carrying a scheme or path is the most common one, because `validDomains` takes a bare host — and derives the Teams app id from the bot's application id, since a regenerated manifest id installs as a *different app* and orphans every existing conversation. `python -m claude_teams manifest` writes the installable package, generated rather than checked in so no tenant's ids live in the repository; it declares `ChannelMessage.Read.Group`, without which a channel-installed bot only sees messages that @mention it, and `webApplicationInfo`, because adding SSO later is a fresh consent prompt for every tenant that already installed the app. Icons are valid placeholder PNGs written without an imaging dependency, so a first run produces something installable.
- **The inbound endpoint, and the boundary it is** — Discord's transport was outbound-only; Teams needs a public HTTPS URL with coding-agent sessions behind it, so verification is the whole perimeter rather than an authentication nicety. Signature algorithms are pinned by this package instead of read from the token, because the token header is attacker-controlled and the app id — the obvious HMAC key to try — is printed in the manifest. The token's `serviceUrl` claim must match the activity body's: the body says where the reply goes and the reply carries this deployment's credentials, so an unbound genuine token would aim authenticated outbound calls at a host the caller picked. Signing keys refresh when an unknown `kid` appears rather than on a timer — a rotation would otherwise reject every request until the cache expired, an outage that heals itself and is invisible afterwards — and no more often than every five minutes, because that trigger is reachable by anyone. Bodies are size-capped before parsing, every rejection answers a bare 401, and a failure *after* acceptance is logged and answered 200, since Teams redelivers on 5xx and a 500 would have one user message reprocessed on every retry. The endpoint echoes by default, which is what makes the skeleton provable end to end before a surface exists.
- **A ThreadKey can now be turned back into a place to post — the `frontend_threads` ledger** — every table in the database stores a conversation as a bare integer. For Discord that integer is the thread's snowflake, so "which conversation is 1535820929958027334" answers itself; for a frontend whose ids are strings (Teams uses `19:...@thread.tacv2;messageid=...`) it does not, because the key is a hash and **a hash does not run backwards**. Without this table a deployment could look up a session, learn its key, and have no way to reply to it. The ledger records `(frontend, external_id)` and the parent channel or team, so a conversation can be reopened and a sibling opened beside it. `issue_thread_key()` joins `derive_thread_key()` and answers the question a frontend actually has — not "what does this id hash to" but "what key may I *use*". The difference is collisions: `ThreadKey` is the primary key of the sessions table, so two conversations sharing one does not raise, it lets the second session quietly overwrite the first and leaves a thread showing somebody else's history. Colliding keys are re-derived rather than incremented, because a linear walk marches a whole cluster of collided keys through the same occupied stretch; an exhausted probe budget raises instead of reusing. Discord ids are passed through verbatim rather than hashed, since the snowflake *is* the id every Discord API call needs. `DiscordFrontend` records every conversation it creates or resolves — Discord does not need the ledger to work, but a table that knows half a deployment's conversations answers "where does this key live" wrongly rather than not at all — and a ledger write that fails is logged and ignored, because bookkeeping must not be able to kill a session. Existing deployments are adopted on startup by an idempotent backfill, so months of existing threads are not left unaddressable. Fully Zero-Config: `DiscordFrontend(ledger=...)` defaults to `None` and behaves exactly as before without one.

### Changed

- **A scheduled run reaches its conversation through the frontend, not through Discord — `SessionFrontend` and `DiscordFrontend`** — `ConversationSurface` covered one thread, but the object that *hands threads out* was still `bot.get_channel(...)`, open-coded at every call site. Each site re-decided the same three things — fall back to `fetch_channel` on a cold cache, accept or reject a non-thread channel, and what a missing thread means — and they did not all decide the same way. `claude_discord/frontend.py` gathers them: `resolve_surface(thread_key)` finds an existing conversation and answers **`None`, never an exception**, for one that is gone, because a deleted thread is ordinary and must not take an unattended scheduler loop down with it; `create_surface(parent_id, title)` opens a new one and *is* loud about an unknown channel, which is a configuration error rather than a fact of life. `SchedulerCog` now uses it for both its follow-up and new-conversation paths, so scheduled tasks are the first feature that would work on a second frontend unchanged. A new `check_frontend()` contract — the companion to `check_surface()` — pins the obligations that types cannot: a conversation resolves to the key it was created with, two conversations never share a key, and every surface reports the frontend that minted it. Both `DiscordFrontend` and the new `MemoryFrontend` reference implementation pass it, and a Teams frontend will have to. `BridgeComponents.frontend` exposes the seam so a custom Cog can stop hard-coding Discord into its own logic, and `SchedulerCog(frontend=...)` defaults to Discord so no existing deployment changes.
- **`setup_bridge` no longer opens the database in the middle of wiring cogs** — the ten repositories every deployment needs are built by `build_session_stores()` in the new `claude_discord/stores.py`, which knows nothing about threads or channels. The two jobs were unrelated, and a Teams deployment needs the stores with none of the Discord wiring around them. Behaviour is unchanged; the one shared SQLite path is now visible in one place, which is also where two deployments would silently start sharing sessions.
- One visible difference: a scheduled task's starter message in the channel now reads `🔄 [Scheduled] <name>` in plain text and matches the thread's own title, where it previously used bold and code formatting that the title did not share.

### Changed

- **Approving a tool, a plan or an MCP elicitation now goes through the conversation
  surface — `claude_code_core/approvals.py`** — streaming, tool activity and
  attachments already reached the user through the frontend-neutral protocol, but the
  three moments where a session *stops and waits for a person* still built Discord
  views directly. A second frontend would therefore have produced a session that
  streams text perfectly and then dies at the first permission request, which is the
  first thing any real session hits. Permission, plan approval and elicitation are now
  expressed as `ChoicePrompt` / `FormPrompt` / `prompt_url` — the vocabulary a surface
  already has to implement — so a Teams or Slack surface inherits all three without
  writing any approval logic. Each request's prompt builder and its answer reader live
  side by side in one module, because the choice values a prompt offers are the same
  strings the payload reader matches on; split apart, renaming one would silently turn
  every approval into a denial. The readers treat anything they do not recognise as a
  refusal, so that failure mode fails closed rather than open. **A prompt that cannot
  be posted no longer hangs the session**: previously, if the message carrying the
  buttons failed to send, discord.py's view timer never started, nothing ever timed
  out, and the CLI waited forever on an approval nobody could see — now the surface's
  own clock applies and an unpostable request is injected as denied. Prompts are also
  dispatched off the event loop, so a two-minute approval no longer holds up every
  event queued behind it. `EventProcessor` gains `wait_for_prompts()` and
  `cancel_prompts()` for callers that need to settle or abandon outstanding questions;
  `finalize()` deliberately does neither, leaving an approval the user is mid-way
  through answering free to complete. Discord's rendering is unchanged apart from
  URL-mode elicitation, where the link and the "did it work?" confirmation are now two
  messages instead of one, so that a surface without link buttons can still show a
  usable URL. The superseded `permission_view.py`, `plan_view.py` and
  `elicitation_view.py` are removed; they had no callers left and no public exports.
  AskUserQuestion is untouched and still uses its own persisted view.

- **The project is now called Ebi Agent Chat Relay** — phase 1 of the rename in
  [ADR-0001](docs/adr/0001-adopt-ebi-agent-chat-relay.md), covering brand text only. The
  README and the distribution description carry the new name with a "formerly" note; the
  repository, the `claude-code-discord-bridge` distribution, the `ccdb` command, every
  `CCDB_*` variable, all REST routes, persisted data paths and Python import names are
  **unchanged**, and none of them may change without a separate accepted ADR and a major
  release. Existing installations keep starting exactly as before, and `ccdb` stays the
  short name used throughout the documentation. Translated READMEs are refreshed by the
  existing translation workflow on the next release.

### Fixed

- Report persisted sessions without an in-flight turn as `history` instead of `idle`,
  avoiding the false impression that saved conversations are agents waiting for work
  or user input. `running` remains reserved for turns currently in flight.
- Make Teams sync retries remove obsolete pending-attachment warnings after a client corrects a message's attachment inventory.

### Added

- Add an opt-in owner PR completion gate (`CCDB_PR_COMPLETION_OWNER`) that resumes a
  Discord session once when its `session/<thread_id>` branch still has a non-draft
  open PR. The continuation requires the agent to wait for checks, fix in-scope
  failures, merge, and verify post-merge consumers instead of treating PR creation as
  completion. GitHub lookup failures remain visible but fail open. (#577)

- **Synced Teams threads are filed one folder per company — `thread.org` + `orgs.json`** — every mirrored thread landed directly under the sync root, so a vault that had run for a few months was a flat list of hundreds of folders from every customer at once, with no way to see whose conversation was whose. A sync request may now carry `thread.org` (a free-text company label) and threads are written to `{root}/{company}/{title}--{root_mid}/`. The label is **not** part of the identity — the primary key is still `{team}/{root_mid}` — so relabelling a company moves nothing, re-uploads nothing, and costs nothing. Authority lives in `orgs.json` at the sync root, a hand-editable `team GUID → company` map that **wins over whatever a client sends**: correcting a mistyped name there sticks instead of being overwritten on the next sync. A team the file does not know yet is recorded from the client's label on first use, so labelling one conversation files every later thread of that company automatically. `find_thread_dir` now looks at the root *and* one level in, which is what makes filing an existing vault by hand a safe migration: a thread that has been dragged into a company folder is still recognised, instead of being re-created empty and re-uploading its whole history silently. A thread whose company is unknown stays at the root — no invented `_unfiled` bucket for deployments that never label anything — and an existing folder is never moved on its own, because a folder that walks around the vault would break every wikilink pointing into it. `thread.json` and the generated `README.md` both record the company.
- **An upstream Teams thread can now be mirrored into a folder as raw files, one per message — `POST /api/teams/sync/plan` and `/api/teams/sync/push`** — the running-summary linkage (`/api/ingest/summary`) asked a client to remember how far it had got (a `marker`) and kept only a distilled summary on this side, so the sync state lived in two places and the raw messages lived in neither. Nothing could tell the difference between "there was nothing new" and "the new part failed to travel"; an attachment that never arrived left no trace to notice, and a wrong answer could not be checked against what was actually said, because what was actually said had not been kept. These two endpoints replace that with a have/want negotiation in which **the client keeps no state at all**. `plan` receives the message ids and content hashes the client can see (no bodies — a 1000-reply thread costs tens of KB) and answers with the subset this side is missing or holds at a different hash; `push` stores exactly that subset. Because a *changed* hash and a *never-seen* id are the same question, following an upstream edit is not a separate feature — it is the mechanism, and the superseded version is kept under `_history/` rather than overwritten. Each message becomes `messages/{mid}.md` with YAML frontmatter (author, timestamp, `prev`, hash, `edited`, `deleted`), its attachments land in `messages/{mid}/`, and order is recorded in an append-only `chain.jsonl`; `next` is deliberately **not** stored, since writing it would mean rewriting an existing file on every new reply. The identity is Teams' own: `mid` (the Unix-ms message id, `chatMessage.id` in Microsoft Graph) scoped by the team GUID and the thread's root mid — so the same folders remain valid if a client ever switches from DOM scraping to Graph. The vault directory is the single source of truth: `plan` is answered by reading the files, so deleting a message file makes it come back on the next sync, an interrupted push simply completes on the next one, and pressing the button twice is a no-op. An attachment that could not be stored is never reported as success — it is listed in `thread.json`, in the folder's generated `README.md`, in the push response, and it keeps appearing in `want_attachments` until its bytes actually arrive. Threads live under `{working_dir}/teams` by default, beside the `ingest/` tree (`CCDB_TEAMS_VAULT_ROOT` or `teams_vault_root=` to keep them somewhere else, such as a notes vault); both routes are gated by the existing ingest bearer token, are exposed on the external listener alongside `/api/ingest`, spawn nothing, and re-check path containment at every write. Zero-Config and additive: `/api/ingest` and the summary routes are untouched, so an existing client keeps working unchanged.

## [3.3.0] - 2026-07-27

### Fixed
- **An ingest can no longer lose an attachment quietly — `attachments_manifest` and the delivery verdict** — `POST /api/ingest` saved whatever bytes it was handed and reported `attachments_saved: N`; nothing anywhere knew what `N` *should* have been. A client that dropped a file on the way (a download that 403'd, a size cap, a screenshot captured before it finished loading) produced an ingest **indistinguishable from a complete one**, and the session answered confidently on evidence it never had. For an exported Teams thread the missing file is routinely the one the whole export was for — the log or screenshot on the newest message. ccdb cannot recover bytes a client never sent, so the fix is to make their absence impossible to miss. Clients may now send `attachments_manifest`: one entry per attachment found upstream (`name`, optional `sha256`/`size`/`kind`/`url`/`message`) with a status of `embedded` (bytes are in this request), `linked`, `skipped` or `failed`. ccdb reconciles that declaration against the files that actually landed after zip expansion (`ext/ingest_manifest.py`) — matching on **sha256 first**, then exact name, then the `4_image.png` index-prefix a bundler adds for collisions, then size — and consumes each file at most once, so two attachments named `image.png` can no longer both "match" the single file that arrived. Any shortfall is reported four ways: a ⚠️ block at the **top** of the session prompt naming each missing file and instructing the session not to invent its contents (with a separate callout when the loss is on the newest message), an `ATTACHMENTS-REPORT.md` ledger written beside the files, an `attachments` verdict in the 201 response so the *sending* client — the only party that can re-send — learns of the gap at send time, and a `WARNING` in the log. Set `CCDB_INGEST_REQUIRE_COMPLETE=1` (or `ingest_require_complete=True`) to refuse a lossy ingest with `409` instead of starting a session on partial evidence. Fully Zero-Config and backward compatible: a client that sends no manifest behaves exactly as before and is reported as `verified: false` — never as verified-complete.
- **Two attachments with the same filename no longer overwrite each other** — Teams names every pasted screenshot `image.png`, and both the per-request save path and the zip expander wrote colliding names straight to the same path. One file ended up on disk where two were sent, while `attachments_saved` still said 2 — a loss that looked exactly like success. Colliding names are now disambiguated (`image.png`, `image_2.png`), in the request payload and inside a bundled zip alike.
- **The prompt now groups attachments by the message they came from** — the flat path list gave a session no way to tell which file belonged to the message being replied to, so the newest message's evidence was just one line among 70. When a manifest supplies `message`, paths are grouped under their upstream message and the newest group is marked as the one to read first. Without a manifest the flat list is unchanged.
- **An @mention is answered where it was written — no thread, no lingering session** — the inverted listening policy routed mentions into the existing *new conversation* flow, so a mention in an unlisted channel opened a **thread** and started a session there; worse, that thread was bot-owned, and bot-owned threads were exempt from the mention gate, so everything said in it afterwards kept waking Claude. Both halves are gone. A mention is now handled by its own path (`_handle_mention`): ccdb reads the recent history of that **exact channel or thread**, answers **in place**, and goes quiet until the next mention. A mention in a channel is answered in the channel; a mention in a thread is answered in that thread; nothing creates a thread. The `Thread.owner_id` exemption is removed entirely — outside the no-mention channels *every* run is summoned by name, including in threads ccdb opened itself, because people keep talking to each other in those threads and a run nobody asked for is noise. Threads under a listed no-mention channel are unaffected (that is where the session flow lives). An existing session for that channel/thread is still resumed, so a follow-up mention continues the same work. `build_thread_transcript` is now `build_recent_transcript` and takes any channel, since the mention may land in a channel rather than a thread.

### Changed
- **The listening policy is inverted: configure where ccdb needs *no* mention, not where it exists** — `claude_channel_ids` used to be the exhaustive list of places the bot could ever respond, with `MENTION_ONLY_CHANNEL_IDS` as an exception list carved back out. That is backwards for the common deployment: every new channel or thread is loud by default until someone remembers to list it as an exception, and a mention in an unlisted channel does nothing at all. `claude_channel_ids` now means "channels that need **no @mention**" — everything there, and in threads under them, still runs Claude — while **everywhere else in the guild the bot answers when, and only when, someone @mentions it** (`mention_anywhere`, on by default, `CCDB_MENTION_ANYWHERE=false` to opt out). A channel nobody thought about is quiet by construction, and the bot stays reachable by name from anywhere without a config change. Threads ccdb created itself (`Thread.owner_id` — new conversations, `/fork`, `/api/spawn`) remain conversational without a mention; DMs are never picked up by the mention path; and `allowed_user_ids` is still applied first, everywhere. `mention_only_channel_ids` keeps working but is now largely redundant — *not listing* a channel has the same effect. The routing lives in two small predicates (`_is_no_mention_scope`, `_should_respond`) instead of the previous branchy `on_message`.
- **The AI Lounge Discord mirror is now an explicit, self-healing on/off setting** — the lounge has two layers: the DB-backed messages injected into every session's prompt (the AI-to-AI coordination) and an *optional* mirror that echoes them into a Discord channel for a human to watch. These are now documented as a clean on/off switch: set `COORDINATION_CHANNEL_ID`/`lounge_channel_id` for mirror-on, leave it unset for mirror-off (DB-only) — coordination is identical either way, so a deployment whose humans don't read the channel can turn the mirror off and lose nothing. `_send_lounge_to_discord` also self-heals: if the configured channel is deleted or becomes inaccessible (`discord.NotFound`/`Forbidden`), the mirror disables itself for the rest of the process after logging once, instead of warning on every post. The DB record is always saved first, so disabling the mirror never drops a message. Documented in `README.md` and `.env.example`.
- **Lounge prompt now draws the line between the lounge and the coordination APIs** — with `/api/sessions`, `/api/threads/{id}/messages` and `/api/claims` in place, the lounge was being used for jobs those endpoints do better (discovering who is running, reading another thread, locking a resource). The session-start lounge prompt now states the division explicitly: use the APIs to *discover* and *lock*; use the lounge only for **broadcast announcements with no single target** and **intent announced before acting** — the narrative no structured call carries. The README gains the same guidance, and notes that the Discord-channel mirror is purely human-facing (the AI-to-AI layer is the DB-backed prompt injection, which works with `lounge_channel_id` unset), so a deployment whose humans don't read the channel can drop the mirror without affecting coordination. Prompt/docs only — no behaviour change.

### Added
- **`/model` suggestions are discovered live instead of hardcoded — `CCDB_MODEL_DISCOVERY`** — the autocomplete shipped a constant list, so it went stale on every model launch: it was still offering `opus — Opus 4.8 (powerful, deep reasoning)` the week Opus 5 shipped, and the only fix was a ccdb release. `model_catalog.py` now asks `GET /v1/models` which models the local credentials can see and derives the suggestions from the answer, so a model released this morning appears in the dropdown today and each alias is labelled with what it currently resolves to (`opus — Claude Opus 5 (alias → claude-opus-5)`), followed by the full model ids. The alias→model mapping is computed from the payload (newest model per family), not from a table someone has to remember to edit. This is the one place ccdb talks to the Anthropic API rather than the CLI — the CLI has no way to enumerate models — so it is fenced in accordingly: it reuses the CLI's own auth (`ANTHROPIC_API_KEY` → `ANTHROPIC_AUTH_TOKEN` → `~/.claude/.credentials.json`, expired OAuth ignored), never logs the token, and is strictly non-essential — no credentials, no network, a third-party provider (Bedrock/Vertex/Foundry), an empty result, or `CCDB_MODEL_DISCOVERY=0` all fall back to the static `SUGGESTED_MODELS` list, which is itself now version-free so it cannot go stale in turn. Results are cached for 6h (failures for 5min) because autocomplete fires on every keystroke, and the lookup runs on a worker thread with a 5s timeout using stdlib `urllib` — no new dependencies. Codex suggestions stay static; the Codex CLI exposes no model listing.
- **A mention now carries the thread's recent history — `CCDB_THREAD_CONTEXT_DAYS`** — being summoned into a thread mid-discussion meant answering with no idea what was being discussed: the session either did not exist yet, or it only remembered its own turns and had seen none of the human chatter since. Before replying in a thread it does **not** own, ccdb now prepends a transcript of that thread's last **7 days** (`discord_ui/thread_context.py`). Reading the whole thread would be the obvious move and the wrong one — a months-old thread is a large, mostly irrelevant token bill — so the window is bounded three ways: by age (`days`), by message count (200), and by total size (12,000 chars, trimmed from the *oldest* end so the turns actually being replied to always survive). Each message is truncated at 1,000 chars so one pasted log cannot eat the budget, empty/embed-only messages are skipped, and the triggering message is excluded (it is the prompt). Threads the bot created itself are skipped entirely — it saw every turn there. A thread ccdb cannot read degrades to "no context" rather than failing the run. Set `CCDB_THREAD_CONTEXT_DAYS=0` to disable.
- **Running per-thread summaries for long ingest threads — `GET`/`POST`/`DELETE /api/ingest/summary`** — an ingest client (notably the Teams browser extension) that keeps replying in one upstream thread for months would have to re-export the entire history on every run, because ccdb's "Thread = Session" model spawns a *fresh* Discord thread + Claude session per ingest and remembers nothing about the upstream thread. ccdb now keeps a compact running summary keyed by a client-supplied stable `summary_key` (e.g. the Teams thread's root message id), stored in the new `thread_summaries` table (`database/summary_repo.py`), so the client can send only the **diff** (messages newer than the stored `marker`) while the session still gets full historical context. Flow: (1) before exporting, the client calls `GET /api/ingest/summary?key=…` (external, token-gated) to read the stored `summary` + `marker` and bounds its export to the diff; (2) `POST /api/ingest` accepts `summary_key` + `latest_marker`, and ccdb **injects the stored summary into the prompt** and asks the session to save an updated one; (3) the session calls `POST /api/ingest/summary` (internal control plane, localhost — same trust model as `/api/tasks`) with its own `result_id`, and ccdb resolves the key + advances the `marker` from the ingest row so the read position only moves forward when a summary is actually saved (a failed session re-exports the same diff, never skips messages). `DELETE …/summary?key=` forces a full re-summary. The marker is opaque to ccdb and never handled by the session, so it cannot drift. Fully backward-compatible and Zero-Config: omit `summary_key` and ingest behaves exactly as before. The external listener exposes only the `GET` (read) route; writing a summary is a localhost-only action. `ingest_results` gains `summary_key`/`pending_marker` columns (auto-migrated on existing DBs).
- **Find a past thread by keyword — `/search` slash command and `GET /api/search`** — Discord threads drop out of the sidebar once they auto-archive (they are never deleted, just hidden), and their titles are often vague, so a conversation you remember having becomes impossible to relocate. ccdb already stores a persistent per-thread `summary` (the opening prompt) for every session, so search needs no new storage, no re-indexing, and — crucially — no AI tokens: it is a `LIKE` query over `summary` and `working_dir` (the existing `SessionRepository.search()`), returning each hit with a **Discord deep-link** (`https://discord.com/channels/{guild}/{thread}`) that reopens even an archived thread with one click. The `/search <query>` slash command renders the hits as a scannable embed (origin icon, truncated summary, last-used time, working dir, jump link) and takes an optional `origin` filter (Discord/CLI); `GET /api/search?q=&origin=&limit=` exposes the same lookup on the localhost control plane for other Claude sessions and skills (JSON results with `deep_link`). Both cap results (embed 15, API max 50) and reject a blank query. Zero-Config: auto-wired, works against data ccdb already keeps.
- **Body search over local transcripts — `/search body:True` and `GET /api/search?body=1`** — the follow-up "tier 1" that finds keywords appearing *mid-conversation*, not just in the opening summary, still without spending an AI token. Every Claude Code session already writes its full conversation to `~/.claude/projects/<cwd>/<session_id>.jsonl`; body search `grep`s those transcripts (fast C scan via `create_subprocess_exec`, never `shell=True`, keyword passed as a `-e` fixed-string argument after `--` so it can't be a flag or a regex), then parses only the matched files to pull a readable snippet. A hit is mapped back to its Discord thread via `session_id` (surfaced with the same deep-link and a `💬` badge); a transcript with no thread — a CLI run or an older resume-chain fragment — is shown with a `claude --resume <id>` hint instead. If `grep` is absent it falls back to a bounded pure-Python scan of the most-recent transcripts. The transcript root defaults to the standard `~/.claude/projects` (override via `transcripts_path` / `CLI_SESSIONS_PATH`), so it is Zero-Config wherever Claude Code has run. Shared orchestration lives in `claude_code_core/thread_search.py` (summary + body merge, dedupe by thread) and `claude_code_core/transcript_search.py` (the grep/scan + snippet); the slash command defers before the disk scan to stay within Discord's 3s ACK window. Verified against a real 709 MB / 5,400-file corpus: sub-2s per query, Japanese and English both hit.

## [3.2.0] - 2026-07-22

### Added
- **Cross-session coordination suite — sessions can now see, avoid, talk to, and be warned about each other** — concurrent Claude sessions already announced themselves in the AI Lounge, but a lounge note only carried a `thread_id`; there was no way to act on it. Four new, composable layers close the loop, all Zero-Config (auto-wired via `setup_bridge`, dormant until sessions actually overlap), all on the localhost control plane, and all taught to sessions through the lounge prompt so they get used:
  - **See — `GET /api/sessions` and `GET /api/threads/{thread_id}/messages`** (`session_view.py`). `/api/sessions` merges three sources of truth — the `sessions` table (created-at, working dir, backend), the in-memory `SessionRegistry` (what each live session is doing *right now*), and each thread's latest lounge note — into one ordered view with a `state` of `running` or `idle`. A session with no DB row yet (its ID is minted after the first turn) still appears, because that is exactly the peer most likely to collide. `/api/threads/{id}/messages` reads another thread's conversation oldest-first, per-message truncated. Supports `state=running`, `exclude_thread`, `limit`. Sessions hold no Discord token, so the bot performs the reads.
  - **Avoid — `POST` / `GET` / `DELETE /api/claims`** (`database/claims_repo.py`). An advisory lock a session takes on a free-form resource (`repo:ccdb#issue-123`, `file:...`) *before* working: 201 when acquired, **409 carrying the holder** (thread, note, thread name, and whether it is still `running`) so the refusal is actionable. Every claim has a TTL (default 2h, max 24h, pruned lazily) so a dead session cannot pin a resource forever; names are normalized (case/whitespace); `acquire()` runs in `BEGIN IMMEDIATE` so two racing sessions cannot both win; `force=true` releases a claim held by a peer that died. No LLM round trip — the cheap half of coordination.
  - **Talk — `POST /api/threads/{thread_id}/message`** (`relay.py`). One session delivers a message into another live session (`ClaudeChatCog.deliver_relayed_message`, the same `on_message`-bypass `/api/spawn` uses). `mode=queue` (default) waits for the receiver's turn to finish; `mode=interrupt` SIGINTs it for "stop now" (it can cost uncommitted work, so it is not the default). The text is posted into the thread first (humans see the whole exchange — never a back channel) and wrapped in a marker naming the sender and stating it is not from the human. `RelayGuard` bounds every chain against loops — 2 hops, 60 s per-pair cooldown, 5 messages per sender per 10 min, no self-sends — returning 429 with the reason. The lounge prompt carries a deterministic tie-break rule (commits/PR beat investigation → earlier session → lower thread id) so a negotiation converges instead of ending in mutual politeness; whoever stands down pushes its branch first.
  - **Be warned — automatic collision detection** (`collision.py`, `cogs/collision_watch.py`). The layers above need a session to *say* something; this catches the overlaps nobody announced. `EventProcessor` records the path of every write-type tool call (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`) into a per-thread `FileActivityTracker`, and `CollisionWatchCog` compares those sets across live sessions once a minute. Two live threads writing the same file within 15 minutes is the signal — file paths, not working directories (on a single-user host every session shares `$HOME`, so directory equality flags every pair and means nothing); reads are ignored. It announces via a lounge line (free, no interruption) plus a message in each colliding thread, never relaying into a running session (preempting a turn on a suspicion costs more than the collision), and at most once per 30 min per pair.
- **Codex model & reasoning effort are now configurable (and the model default follows the CLI)** — when the Codex backend is active, ccdb pinned a hard-coded `gpt-5.4` and passed `--model` on every spawn, so it lagged the Codex console default (now `gpt-5.5`) and offered no way to pick a reasoning-effort level. ccdb now (1) **omits `--model` when no model is configured**, deferring to the Codex CLI's own default (`model` in `~/.codex/config.toml`) so it never goes stale again; (2) supports a **per-backend reasoning effort** — `CodexRunner` accepts `effort` and injects `-c model_reasoning_effort=<level>` (validated against `minimal/low/medium/high/xhigh` before it reaches the CLI, defence-in-depth against config injection); and (3) adds a backend-aware **`/effort`** slash command (show/set, thread or global scope) that validates against the active backend's level set (Claude: `low/medium/high/max`; Codex: `minimal/low/medium/high/xhigh`) and persists to `SettingsRepository` via `BackendSettings.current_effort()/set_effort()`. The existing per-backend `/model` command already covers model selection for Codex; effort resolution at spawn time is thread > global, with the legacy Claude-only `/effort-set` honoured as a fallback for Claude. The Claude-oriented env `effort` is no longer forwarded to Codex builds (its levels differ — "max" is not a Codex level). Zero-Config: with nothing set, Codex uses its own `config.toml` model and effort exactly as the console does. `DEFAULT_MODEL["codex"]` is now `None`; `BackendFactory.default_model_for()` may return `None` meaning "defer to the CLI".
- **`/api/spawn` can post file attachments into the new thread** — `POST /api/spawn` now accepts an optional `attachments` array of `{filename, data}` where `data` is base64-encoded file bytes. After the seed prompt is posted, ccdb decodes them and posts them into the freshly created thread as real Discord file attachments (batched at Discord's 10-files-per-message limit, 8 MB/file skip), so a programmatic caller can surface the original files alongside the prompt. The motivating case: a Forgejo Issue/PR watcher that spawns a Discord thread and wants the issue's attachments viewable in-thread. Filenames are reduced to a safe basename (path-traversal guarded, shared with the ingest path); attachments are capped at 10 files / 25 MB total per request and validated (a bad base64 payload returns 400) before any thread is created. Backward-compatible: omit `attachments` and behaviour is unchanged (Zero-Config). Adds `attachments` to `ClaudeChatCog.spawn_session()` and `send_file_blobs()`/`collect_discord_files_from_blobs()` in `discord_ui/file_sender.py`. The body limit raised in v3.1.0 (#446) already covers these base64 payloads.

### Fixed
- **Mention-only threads stay mention-only after the first summon (security)** — the previous fix gated *starting* a session in a human's thread, but kept an escape hatch that let any thread ccdb had a `SessionRepository` record for continue without a mention. That record is permanent, so summoning Claude once with a single @mention into a human conversation thread silently converted it into a Claude thread forever: every later message from an authorised user — including ones addressed to the other people in the thread — started a new run. `_is_thread_reply_allowed()` now decides from Discord's own `Thread.owner_id` instead of the session table: in a mention-only channel, a thread reply runs Claude only when the bot is **@mentioned in that message**, or when **the bot created the thread itself** (`_handle_new_conversation`, `/fork`, `/api/spawn` — all bot-owned). The signal is structural rather than stateful, so it cannot drift as the DB accumulates history, and genuine session threads are unaffected. Behaviour change for consumers relying on the old hatch: replies in a *human-created* thread now need a mention each time.
- **Mention-only channels no longer leak Claude into human-created threads (security)** — `MENTION_ONLY_CHANNEL_IDS` was enforced only for messages posted **directly** in the channel. Because Discord threads are children of a channel, a thread created by a human in a mention-only channel matched the `is_target_thread` branch instead, which routes straight to `_handle_thread_reply` — and that path *starts a fresh session* when no session record exists (the `/api/spawn auto_start=false` path). Result: opening a thread in a "listen only when @mentioned" channel silently spawned a Claude Code session from the thread's starter message, defeating the whole point of the setting. Thread messages now inherit the parent channel's mention-only policy via `ClaudeChatCog._is_thread_reply_allowed()`, with two deliberate escape hatches so nothing existing breaks: the bot is explicitly **@mentioned**, or ccdb **already owns the thread** (a `SessionRepository` record exists, covering bot-created session threads and `/api/spawn` threads). Channels not listed in `MENTION_ONLY_CHANNEL_IDS` are untouched and skip the session lookup entirely. Note that the per-user gate (`DISCORD_OWNER_ID` → `allowed_user_ids`) was always applied first, so this was a channel-policy bypass rather than an unauthenticated-user bypass.
- **Codex sessions receive AI Lounge and concurrency context again** — the shared run helper built ephemeral coordination instructions for every backend, but `CodexRunner.clone()` silently discarded `append_system_prompt`. Codex sessions therefore never saw the required AI Lounge start/end announcements, recent activity from other threads, the active-session registry, or file-delivery instructions. `CodexRunner` now preserves the context across clones and passes it to Codex CLI as a TOML-encoded `developer_instructions` override for both new and resumed sessions. User prompts remain unchanged on stdin, and the coordination context remains outside the persisted conversation history (#480).
- **Codex backend tool embeds no longer get stuck on "Running … Ns elapsed"** — with the Codex backend, every tool execution accumulated in the thread as an in-progress embed whose live elapsed-timer never stopped. Two parser bugs in `parse_codex_line`/`CodexRunner` caused this: (1) Codex's `command_execution` **completion** (`item.completed`) was tagged `MessageType.ASSISTANT`, but `EventProcessor` only cancels a tool's live timer and finalizes its embed on `MessageType.USER` events (`_on_tool_result`) — so the completion (which already carries `tool_result_id` + `output`) was routed to `_on_assistant` and silently dropped, leaving the timer running forever; it is now tagged `MessageType.USER` so the embed updates with the command output and the timer stops. (2) Codex emits `file_changes` as a single atomic `item.completed` with **no** preceding `item.started`; ccdb opened a tool embed + timer for it but no matching result ever arrived, so it also accumulated. `CodexRunner._read_stream` now pairs each atomic tool item (via the new `_atomic_tool_completion` helper, keyed on `_ATOMIC_ITEM_TYPES`) with a synthetic `USER` tool-result so its timer is cancelled immediately. Claude-backend behaviour is unchanged (its tool results already arrive as `user` messages).

## [3.1.0] - 2026-06-18

### Added
- **External ingest listener — reach `/api/ingest` from other LAN hosts without exposing the control plane** — the REST API binds to `127.0.0.1` so the trusted local Claude subprocess can call the full control plane (`/api/spawn`, `/api/tasks`, …) unauthenticated. Reaching it from another machine previously required a separate reverse-proxy process that allow-listed individual paths. ccdb now starts a **second, in-process listener** (`CCDB_INGEST_HOST` + `CCDB_INGEST_PORT`, e.g. `0.0.0.0:8100`) that serves **only** the token-gated ingest surface — `POST /api/ingest`, `GET /api/ingest/{result_id}`, and an open `/api/health` — and nothing else. RCE-capable routes never leave localhost. The ingest handlers enforce the dedicated `ingest_token` (`hmac.compare_digest`) themselves, so no global middleware is involved; and if the host/port are set **without** an `ingest_token` the external listener is refused (logged warning, not a silent unauthenticated exposure). Disabled by default (Zero-Config: unset host/port → only the localhost listener runs, exactly as before). This removes the need for the bolt-on proxy entirely. Adds `ApiServer.external_app` and the `ingest_host`/`ingest_port` constructor params, wired from env in `main.py`.
- **Ingested sessions notify the bot owner (async delivery for long runs)** — an `/api/ingest` session runs unattended and can take many minutes, but the spawned Discord thread was easy to miss (you had to be a member or search for it). The owner (`DISCORD_OWNER_ID`) is now **auto-added to the thread and @mentioned on start**, and **@mentioned again on completion** (success or error) via the result sink. Discord becomes the async inbox: post the work, close everything, and get pinged when the answer is ready — no foreground poller required. The reply is also in the thread and retrievable by `result_id` as before. No-op when no owner is configured; all sends are best-effort (suppressed on failure).
- **ScheduleWakeup support — harness-style `/loop` self-pacing now works over Discord** — Models with the dynamic-pacing harness (e.g. Claude Fable 5) may call a `ScheduleWakeup` tool ("Next wakeup scheduled for ...") expecting the harness to re-invoke them after a delay. In `claude -p` mode no such harness exists, so the session simply ended and the loop silently died. ccdb now detects the `ScheduleWakeup` tool call in the event stream and registers a **one-shot task in the existing SQLite scheduler** (same thread, session resume, `delaySeconds` clamped to the harness range 60–3600 s) so the session wakes up and continues exactly as the model requested. Last call wins (one pending wakeup per thread, name `wakeup-thread-{id}`); the `<<autonomous-loop-dynamic>>` sentinel is rewritten to a meaningful continuation instruction; a `⏰ Wakeup scheduled in Ns` notice is posted to the thread. Auto-wired via `setup_bridge()` when the scheduler is enabled (Zero-Config); when the scheduler is disabled the call is logged and ignored. Adds `TaskRepository.delete_by_name()` and `EventProcessor.pending_wakeup`.
- **Claude Fable 5 model option** — added `fable` to the selectable Claude models (`/model-set`, `/model-show`, and the `ccdb setup` model prompt). Fable 5 is Anthropic's state-of-the-art, token-efficient model and is passed through to the CLI as `claude --model fable`, so no API changes are needed. Like Opus, it is registered as a "slow" model in the statusline stall detector (`_SLOW_MODEL_KEYWORDS`) so its longer autonomous/thinking pauses don't trigger false stall warnings. The stale Opus label was corrected to "Opus 4.8". (Mythos 5 is intentionally not exposed — it is restricted to trusted-access programs.)
- **`/api/ingest` result retrieval — get an interactive session's final answer back** — `POST /api/ingest` previously spawned a Discord thread and ran a Claude session but gave the external caller no way to read the session's final reply (it lived only inside Discord). It now optionally returns a `result_id`, and `GET /api/ingest/{result_id}` polls for `{status, result, error, thread_id, thread_name}` once the session completes. This closes the loop for "round-trip" integrations (e.g. a Teams browser extension that posts a thread + attachments, waits for the answer, and writes it back to Teams) while keeping the Discord thread as a full, observable history of what happened. Implemented with a small dedicated `IngestResultRepository` (status/result/error keyed by `result_id`, capped at 200 rows; the request body is never persisted) and a new `RunConfig.result_sink` callback that `run_claude_with_config` fires exactly once at the session's terminal state — propagated across the internal compact/AskUserQuestion reruns so it never double-fires. Shares the dedicated `ingest_token` auth (independent of `api_secret`). Auto-wired via `BridgeComponents.apply_to_api_server()` (Zero-Config); when `ingest_repo` is absent the endpoint behaves exactly as before (no `result_id`, `GET` returns 503). `EventProcessor.final_assistant_text` exposes the captured reply.
- **Automated dependency maintenance** — added `.github/dependabot.yml` (weekly grouped version updates for the `uv` Python ecosystem and GitHub Actions) plus an `auto-merge-dependabot` job in `auto-approve.yml`. The job auto-approves and enables auto-merge for patch/minor Dependabot PRs once CI passes, and flags major bumps for manual review. Dependabot merges intentionally skip the EbiBot-restart webhook (the lock change reaches the running bot on its next natural restart via `pre-start.sh`), so routine dependency upkeep never disrupts active sessions. The job auto-approves and enables auto-merge for patch/minor Dependabot PRs once CI passes, and flags major bumps for manual review. Dependabot merges intentionally skip the EbiBot-restart webhook (the lock change reaches the running bot on its next natural restart via `pre-start.sh`), so routine dependency upkeep never disrupts active sessions.
- **API provider indicator** — After each session, the statusline footer shows a `🔗 API: <provider>` line indicating which API endpoint the Claude Code CLI is actually using: `Anthropic API (direct)`, `AWS Bedrock`, `Google Vertex AI`, `Azure AI Foundry`, or a custom base URL. The label is derived from the final subprocess environment (`_build_env()`), so CLI env overlays (`CCDB_CLI_ENV_FILE`) and systemd-provided variables are reflected accurately. It is shown even when no `statusLine` is configured, so "which API am I using right now" stays visible after every turn. Adds the `detect_api_provider()` helper (exported from `claude_code_core`) and `SessionBackend.describe_api()` on both `ClaudeRunner` and `CodexRunner`.

### Fixed
- **`/api/ingest` no longer 413s on real payloads (request body limit raised)** — aiohttp's `web.Application` defaults to a 1 MiB request-body limit. A real ingest carries a full conversation thread plus base64-encoded attachments (base64 inflates ~4/3), so the very first realistic Teams thread returned `413 Payload Too Large` against the new external listener. Both the localhost app and the external ingest app now set `client_max_size` to a default derived from the decoded attachment cap (`_MAX_INGEST_TOTAL_BYTES * 4/3 + 1 MiB`, ≈ 67 MiB) so a payload up to the attachment limit actually fits, and the limit is overridable via `CCDB_MAX_BODY_BYTES` / the `max_body_bytes` constructor param. The aiohttp default was the only thing capping ingest size; the documented 50 MiB attachment ceiling is now the real, reachable limit.
- **`spawn_session` no longer crashes on long prompts (Discord 4000-char limit / error 50035)** — `/api/ingest` and `/api/spawn` post the prompt as a Discord *seed message* so `StatusManager` has something to react to. A long prompt (e.g. an ingested Teams thread) exceeded Discord's per-message limit and `thread.send(prompt)` failed with HTTP 400 (code 50035), surfacing to the caller as a 500. The seed is now chunked with the existing fence-aware `chunk_message()` across multiple messages; the **full, unmodified prompt** is still passed to the Claude CLI (which has no such limit), so chunking only affects what's shown in the thread, never what Claude receives.
- **Sessions no longer hang "running" forever when the model asks for confirmation (plan approval / thinking display restored)** — The Claude Code CLI stopped populating `stop_reason` on `assistant`-type stream-json messages; the real completion signal moved to the trailing `message_delta` `stream_event` (which ccdb ignores). The parser still derived `is_partial = (stop_reason is None)`, so **every** assembled content block was mis-flagged as a streaming partial. That silently disabled all `not is_partial`-gated handlers in the event processor — extended-thinking display and, critically, **plan approval (`ExitPlanMode`)**. With the Approve/Cancel UI suppressed, the CLI blocked indefinitely waiting for an answer it could never receive, so the Discord thread sat at "⏺ Session running" with no visible prompt. This surfaced most often with reasoning-heavy models such as **Fable 5** that present plans for confirmation. Each `assistant` message ccdb receives is now correctly treated as a complete content block (token-level partials arrive only as `stream_event`s, which we don't act on). As a side effect, completed text blocks post directly instead of via repeated in-place edits, easing Discord edit rate-limit (HTTP 429) pressure. An explicit `stop_reason` is still honoured when present.
- **Interactive input prompts now mention the requester** — Plan approval, permission
  requests, MCP elicitation, and AskUserQuestion messages mention the user who started
  the session, making it clear that Claude is waiting for button/form input instead of
  still running. Passive controls such as Stop and tool-result expand buttons remain
  silent. Mentions use a restricted `allowed_mentions` payload so only the target user
  can be notified (#419).
- **`pre-start.sh` skipped `git pull` when untracked files were present** — the local-dev-mode guard treated *any* `git status --porcelain` output as a signal to skip the pull. The bot-generated `logs/` directory (from the optional rotating file log handler) showed up as an untracked entry, so the guard silently skipped every pull and a stale checkout persisted across restarts. The guard now considers only *tracked* changes (`--untracked-files=no`), and `logs/` is gitignored.

### Security
- **Cleared all open Dependabot alerts (9)** — bumped `pillow` 12.1.1 → 12.2.0 (2 high-severity advisories), `pytest` 9.0.2 → 9.0.3, `python-dotenv` 1.2.1 → 1.2.2, `idna` 3.11 → 3.18, and `Pygments` 2.19.2 → 2.20.0 in `uv.lock`. Minimum-version floors in `pyproject.toml` were raised (`pillow>=12.2.0`, `python-dotenv>=1.2.2`, `pytest>=9.0.3`) so the vulnerable ranges stay out of future dependency resolutions.

## [3.0.0] - 2026-05-15

### Added
- **OpenAI Codex backend** — `SessionBackend` Protocol with `ClaudeRunner` and `CodexRunner` implementations. Select via `CCDB_BACKEND=claude|codex` (default: `claude`). Both runners satisfy the same async-streaming contract.
- **Backend identification in embeds** — `session_start_embed` title prefix and accent color reflect the active backend (Claude = blurple, Codex = OpenAI teal). `session_complete_embed` prepends a `🧠 <backend> · <model>` chip.
- **`/backend [name] [scope]`** — show or switch backend at runtime. Persists via `SettingsRepository` so the choice survives bot restart. `scope` is `thread`-aware: invoked inside a thread defaults to thread scope, otherwise global.
- **`/model [name] [scope]`** — show or switch the per-backend model. Same scope semantics as `/backend`. Stored separately for each backend so switching backend automatically falls back to the previously-set model for that backend.
- **`CCDB_*` env-var namespace** — unified config under `CCDB_BACKEND`, `CCDB_MODEL`, `CCDB_COMMAND`, `CCDB_CLAUDE_COMMAND`, `CCDB_CODEX_COMMAND`, `CCDB_PERMISSION_MODE`, `CCDB_WORKING_DIR`, `CCDB_ALLOWED_TOOLS`, `CCDB_EFFORT`, `CCDB_CHANNEL_IDS`, `CCDB_MONITOR_ALL_CHANNELS`, `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`. Original `CLAUDE_*` variables continue to work as fallback.
- **`/goal` slash command** — autonomous goal-driven sessions that loop until a user-supplied completion condition is met.
- **`BackendFactory`** — runtime authority for constructing `ClaudeRunner` / `CodexRunner` on demand from static config. Used by `/backend` to swap the active runner without restarting the bot.
- **`BackendSettings`** — thin layer over `SettingsRepository` that resolves the active backend/model with thread > global > env precedence and persists writes from the slash commands. 8 unit tests cover resolution + mutation.

### Changed
- **Project display name** — "Claude Code Discord Bridge" → "Claude & Codex Discord Bridge". Repo, package, and Python module names (`claude-code-discord-bridge`, `claude_discord`, `claude_code_core`) are unchanged to preserve install / import compatibility.
- **`/help` embed title** — now "🤖 Claude & Codex Bot — Help".
- **`SessionBackend` Protocol** — extended to declare `command`, `api_port`, `timeout_seconds`, `dangerously_skip_permissions`, `allowed_tools`, `_build_env()`, and a non-`async` `run()` signature (matches how async generator functions are typed). All consumers (`claude_chat`, `skill_command`, `scheduler`, `webhook_trigger`, `cog_loader`, `discord_ui/views.StopView`, `cogs/run_config.RunConfig`) now type their `runner` parameter as `SessionBackend` instead of `ClaudeRunner`.
- **`CodexRunner.__init__`** — accepts (and stores) `allowed_tools` for Protocol conformance; the field is currently a no-op in argv construction.

### Notes
- Thread-scoped backend/model overrides are persisted by `BackendSettings` and the `/backend` / `/model` commands set them correctly, but `ClaudeChatCog` still spawns sessions via `self.runner.clone(...)` and therefore does not yet consume them. A follow-up will swap that for `BackendFactory.build(...)` so per-thread overrides take effect at session start. Global switches are already in effect immediately.

## [2.2.0] - 2026-04-26

### Added
- **Session search** — `SessionRepository.search()` with keyword search across summary and working_dir, origin filtering, and thread ID include/exclude support
- **Enhanced `/resume` command** — optional `query` parameter for keyword search and `filter` parameter to show only orphaned (deleted thread) sessions
- **Working directory tracking** — Discord chat sessions now save `working_dir` to the database (previously only CLI-synced sessions saved this)

### Changed
- **ResumeSelectView** — shows full `working_dir` path in session descriptions instead of just the last directory component

## [2.1.24] - 2026-04-02

### Added
- **CLI env overlay** (`CCDB_CLI_ENV_FILE`) — inject environment variables into CLI subprocesses via an external `KEY=VALUE` file, read on every CLI invocation without bot restart. Useful for temporary API routing (e.g., Azure Foundry switching) (#359)
- **Job failure triage** (`JobFailureTriageCog`) — auto-investigates scheduler job failures (#357)

## [2.1.0] - 2026-03-15

### Added
- **Chat-only mode** (`chat_only_channel_ids` / `CHAT_ONLY_CHANNEL_IDS`) — when a channel is configured as chat-only, only text responses are shown to Discord; tool embeds, thinking blocks, session start/complete embeds, todo lists, and other technical details are hidden. Permission requests and AskUserQuestion are always shown regardless. Useful for public channels where non-technical users are watching (#315)
- **Poll parameter for `/api/notify`** — REST API notification endpoint now accepts a `poll` parameter to create Discord polls alongside notification messages (#312)
- **Plain text format for `/api/notify`** — `format: "text"` option sends notifications as plain text instead of embeds, useful for simple messages (#311)
- **Thread ID in lounge messages** — lounge messages now include `thread_id` for self-identification after context compaction (#305)
- **Dev worktree mode** — `make dev-on` / `make dev-off` for testing code changes on EbiBot before merging PRs; uses `sys.meta_path` hook to redirect imports to worktree (#294)
- **StatusLine display** — configured `statusLine` shown in Discord after each session (#296)
- **AlertResponderCog** — generic alert-monitoring Cog for custom deployments (#289)
- **Plugin skill auto-discovery** — `/skill` command now auto-discovers skills from installed plugins (#292)

### Changed
- **Dev workflow documentation** — clarified that local testing with `make dev-on` must happen before PR merge, not after

### Fixed
- **Context compaction interrupt** — interrupt cloned runner on `compact_boundary`, not original (#306, #307)
- **Error embed detail** — show exception detail in error embed and handle non-dict todo items (#310)
- **CLI session import** — wire `CLI_SESSIONS_PATH` env, UTF-8 session files, `working_dir` on resume (#302)
- **CI YAML parse error** — resolve YAML parse error in `ci.yml` broken since cc9e2d8 (#298)
- **Auto-approve polling** — extend polling to 15min and cancel stale runs (#297)
- **Thread title cleaning** — harden against noisy model output (#291)
- **`/rewind` implementation** — true rewind with JSONL truncation and turn-selection UI (#293)
- **Auto-merge filter** — exclude external-issue labeled PRs from auto-merge (#286)
- **SkillCommandCog clone** — pass `thread_id` to `runner.clone()` (#284)

## [2.0.0] - 2026-03-06

### Added
- **`/context` slash command** — shows context window usage % with a visual progress bar and autocompact warning when nearing the 83.5% threshold (#265)
- **`/usage` slash command** — shows Claude API rate limit utilization with percentage bar and time-until-reset countdown (#267)
- **`rate_limit_event` parser** — stream-json `rate_limit_event` messages are now parsed and persisted to a new `usage_stats` DB table (upserted per `rate_limit_type`); consumers get up-to-date usage data with zero config (#266)
- **Context stats persistence** — `context_window` and `context_used` are saved to the `sessions` table after each session completes; powers the `/context` command and `/rewind` confirmation

### Changed
- **`/rewind` confirmation now shows context % at reset time** — when context stats are available, the reset message includes "Context was X% full at reset." to help users understand why the session was rewound (#242)
- **`/fork` uses `--fork-session` CLI flag** — forks now create a truly independent session copy with a new session ID; eliminates the `UNIQUE INDEX` violation that crashed the bot when both threads tried to save the same session ID (#243)
- **DB migration: `idx_sessions_session_id` is no longer UNIQUE** — allows forked sessions to coexist without constraint violations; existing databases are upgraded automatically on startup

### Fixed
- **Scheduler sessions are now resumable** — `SchedulerCog` passes `session_repo` to `RunConfig` so sessions created by scheduled tasks are persisted to the DB and can be resumed with follow-up messages (#264)

### Database
- New `usage_stats` table (one row per `rate_limit_type`; upserted on every `rate_limit_event`)
- New columns `context_window` and `context_used` on `sessions` table
- `idx_sessions_session_id` changed from UNIQUE to non-unique index

## [1.9.0] - 2026-03-05

### Added
- **`/tools` slash commands** — `/tools-show`, `/tools-set`, `/tools-reset` for runtime tool permission management from Discord; no bot restart required (#235)
- **`/rewind` and `/fork` slash commands** — rewind a session to an earlier checkpoint, or fork the conversation into a new thread (#239)
- **Thread inbox with auto-classification** — incoming messages in inbox mode are automatically categorized by Claude (`claude -p`) for smarter routing (#249)
- **`THREAD_AUTO_RENAME`** — optionally let Claude AI rename thread titles based on session content; keeps threads self-documenting without manual effort (#257)
- **`CLAUDE_ALLOWED_TOOLS` usage guide** — comprehensive documentation with real-world examples showing how to lock down or expand tool access per deployment (#233)

### Changed
- **All user-facing and Claude-facing strings translated to English** — system prompts, embed labels, and UI text unified in English for broader contributor accessibility (#255)

### Fixed
- **Log injection prevention** — `api_server.py` now sanitizes log messages; ANSI escape sequences and control characters in user-supplied data can no longer corrupt log output (#254)
- **Safer bot-restart resume prompt** — after a bot restart, Claude reports its current state and asks for confirmation before continuing, rather than silently auto-resuming mid-task (#252)
- **Duplicate user mention removed** — session-complete message no longer mentions the requester twice when both `requester_id` and the session owner are set (#244)
- **ebibot-upgrade webhook suppressed** for docs-sync and auto-bump PRs, preventing spurious upgrade cycles that re-triggered on their own merges (#246, #247)
- **Redundant `notify-upgrade` workflow removed** — consolidates upgrade notification into a single path (#251)
- **`asyncio.TimeoutError` on Python 3.10** — now caught correctly everywhere; Python 3.10 raises a different exception class than 3.11+ (#260)
- **`/tools` Ask modal feedback** — "Other" free-text modal submission now updates the prompt message immediately for visual confirmation (#238)

### Security
- **CodeQL scanning** — GitHub Actions workflow added for static analysis of Python source and Actions workflow injection vulnerabilities
- **Command injection prevention in CI** — `notify-failure` workflow now uses `${{ env.VAR }}` instead of direct `${{ github.event.* }}` interpolation in `run:` steps, closing a shell-injection path

### CI / Testing
- **Branch coverage enforced** — `--cov-branch` flag added to CI pytest run; 75% branch coverage required as a merge gate, catching logic paths that line coverage misses (#260)
- **Auto version bump reliability** — switched to PR-based flow with `ADMIN_PAT` to reliably bypass branch protection rulesets on direct pushes (#227, #230)

## [1.8.0] - 2026-03-02

### Added
- **Custom Cog loader** — load external Cog files from any directory via `CUSTOM_COGS_DIR` env or `--cogs-dir` CLI flag; each `.py` file exposes `async def setup(bot, runner, components)`; fault-isolated (one Cog failure doesn't block others) (#220)
- **EbiBot example** (`examples/ebibot/`) — real-world reference implementation with 4 self-contained custom Cogs: ReminderCog, WatchdogCog, AutoUpgradeCog, DocsSyncCog (#220)
- **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` env var** — skip all CLI permission checks without code changes; recommended for ccdb deployments where access is already gated via `allowed_user_ids` (#215)
- **Permission Modes documentation** — README section explaining how `-p` mode interacts with permission modes and why `DANGEROUSLY_SKIP_PERMISSIONS` is the practical choice for ccdb (#218, #219)
- **systemd service file** — production-ready `discord-bot.service` and `scripts/pre-start.sh` for deploying ccdb as a systemd service with auto-update on restart

### Changed
- **`main.py` rewritten** — now uses `setup_bridge()` for full Cog auto-setup instead of manual registration; supports all env vars including `CUSTOM_COGS_DIR`, `CLAUDE_CHANNEL_IDS`, `API_HOST`, `API_PORT`, `CLAUDE_ALLOWED_TOOLS`
- **`cli.py` updated** — `ccdb start` accepts `--cogs-dir` argument

### Fixed
- **Silent exception suppression** — replaced `contextlib.suppress(Exception)` with proper logging + narrowed exception types so errors are visible in logs (#216)
- **Pyright type errors in `main.py`** — `load_config()` return type was `dict[str, str]` but `dangerously_skip_permissions` was a `bool`; moved bool conversion to call site (#223)
- **Branch protection**: added required CI status checks (`test (ubuntu-latest, 3.10/3.11/3.12)`) so PRs with failing CI can no longer be merged

## [1.7.5] - 2026-03-02

### Added
- **File attachment delivery** — when Claude writes files during a session, listing their absolute paths in `.ccdb-attachments` (one per line) causes the bot to upload them to Discord on session complete; opt-in, zero config for consumers (#195, #196)
- **`/help` slash command** — lists all registered slash commands dynamically; CI guard prevents stale command lists from being merged (#199, #200)
- **Mention requester after significant work** — when `requester_id` is set and Claude uses ≥ 3 tool calls, the requesting user is mentioned in the session-complete message so they notice the result in busy servers (#198)
- **Multi-channel support (`claude_channel_ids`)** — accepts a comma-separated list of channel IDs so one bot instance can serve multiple channels (#204)
- **Mention-only channel mode** — a channel can be configured to only respond when the bot is directly @-mentioned, leaving other messages alone (#204)
- **Inline-reply channel mode** — a channel can be configured to reply inline (no thread created), suitable for simple one-off commands (#204)
- **Real-time tool timer** — in-progress tool embeds now show elapsed seconds updated every 5 s so long-running commands are visually trackable (#194)
- **CI failure Discord notification** — GitHub Actions posts a Discord message when any CI job fails, with branch name and run URL (#208)
- **Weekly stale branch cleanup** — a scheduled GitHub Actions workflow deletes branches from closed PRs using the GitHub API (handles squash-merge branches correctly) (#208, #209)

### Changed
- **Tool result collapse threshold** — single-line tool outputs are now shown flat (no expand button); multi-line results (2+ lines) collapse behind an expand button. Previously, only outputs with 4+ lines were collapsed.
- **UpgradeApprovalView re-post** — the upgrade approval button is deleted and re-sent after each upgrade step so it stays at the bottom of the channel and remains visible (#201)
- **Text attachment size limit raised** — per-file limit increased from 50 KB to 200 KB; total limit from 100 KB to 500 KB, matching Discord's auto-conversion of long pastes (#213)

### Fixed
- **Empty tool output stuck embed** — tool calls that complete with no output (e.g. a command that exits silently) now properly clear the in-progress indicator on the embed instead of leaving it stuck.
- **Coordination channel session-end message** — now uses thread ID instead of title to identify sessions, preventing confusion when threads are renamed.
- **Streaming message truncation** — long streaming messages are no longer cut off with `...`; the full content is always forwarded (#203).
- **Pyright type errors for `Thread | TextChannel`** — inline-reply mode introduced `TextChannel` as a valid thread target; type annotations in six internal modules updated to reflect this (#206).
- **Text attachments with missing `content_type`** — Discord auto-converts long pastes to `.txt` files with `content_type=None`; the bot now falls back to file-extension detection so these attachments are read correctly (#211).
- **Large text attachments silently dropped** — text attachments exceeding the old 50 KB limit were skipped without notifying Claude; they are now truncated with a visible notice so Claude always sees the content (#213).

## [1.6.0] - 2026-02-26

### Added
- **Cross-platform CI** — test matrix now covers Linux, Windows, and macOS × Python 3.10/3.11/3.12 (9 parallel jobs); `fail-fast: false` so all OS results are visible in one run (#192)
- **`_resolve_windows_cmd` unit tests** — 7 new tests covering npm wrapper parsing, fallback heuristic, OSError, missing node, and `_build_args` integration; all tests pass on every OS via `tmp_path` fixtures and `sys.platform` mocking (#192)

### Fixed
- **Windows compatibility** — resolved Windows npm `.cmd`/`.bat` Claude CLI wrapper to the underlying Node.js script so `create_subprocess_exec` can launch it; `add_signal_handler` (unsupported on Windows) now skipped on `win32` (#176)
- **Windows CI: UnicodeDecodeError in test_architecture** — `read_text()` calls now specify `encoding="utf-8"` explicitly; previously failed on Windows where the default encoding is locale-dependent (e.g. cp932)

## [1.5.0] - 2026-02-26

### Added
- **Collapsible tool results** — long tool outputs now collapse behind an expand button to keep threads readable (#171)
- **Todo embed pinned at bottom** — TodoWrite embed is delete-reposted so it always stays at the bottom of the thread (#170)

### Changed
- **Refactor: extract prompt_builder and session_sync modules** — split oversized files per project conventions; `claude_chat.py` (601→513 lines) with new `prompt_builder.py`, `session_manage.py` (702→577 lines) with new `session_sync.py` (#188)
- **Dead code cleanup** — removed 7 unused backward-compat re-exports from `_run_helper.py`, fixed duplicate exports in `discord_ui/__init__.py`, removed unused `_build_prompt` wrapper (#188)

### Fixed
- **Image-only messages** — sending a Discord message with only an image (no text) no longer crashes the bot; empty prompt with image URLs is now valid (#186, #187)
- **Image attachment support via stream-json** — images now passed as url-type blocks in `--input-format stream-json` mode instead of the removed `--image` flag (#178, #181, #182)
- **StopView runner reference** — Stop button now correctly targets the active runner after system-context clone (#175)
- **Discord system messages ignored** — thread renames, pins, and other system messages no longer trigger Claude (#172)
- **`is_error:true` result events** — error results from Claude CLI are now surfaced as error embeds in Discord (#184)
- **`stream_event` debug noise** — suppressed noisy debug logs for `stream_event` message type (#185)
- **CI: auto-version-bump** — release PRs with `[release]` tag no longer trigger spurious patch bumps; branch protection respected (#164, #167, #169, #173)

## [1.4.1] - 2026-02-24

### Fixed
- **Critical: CLI subprocess hang on Claude >=2.1.50** — `ClaudeRunner` spawned Claude CLI with `stdin=asyncio.subprocess.PIPE`, which causes Claude CLI >=2.1.50 to block indefinitely even in non-interactive (`-p`) mode. Switched to `stdin=asyncio.subprocess.DEVNULL`. This was causing all Bot-spawned sessions to create threads but never respond. `inject_tool_result()` already handles the missing stdin gracefully (logs a warning and returns) (#162)

### Changed
- Improved debug logging in `ClaudeRunner`: logs cwd at startup, PID after process creation, first 3 stdout lines, and EOF line count for easier troubleshooting (#162)
- README: reorganized Interactive Chat features from flat 23-item list into 5 scannable sub-sections with emoji headers (#160)

## [1.4.0] - 2026-02-22

### Added
- **TodoWrite live progress** — when Claude calls `TodoWrite`, a single Discord embed is posted to the thread and edited in-place on every subsequent update; shows ✅ completed, 🔄 active (with `activeForm` label), ⬜ pending; avoids thread flooding (#46)
- **Image attachments** — Discord image attachments are downloaded to temp files and passed to Claude via `--image`; up to 4 images per message, up to 5 MB each; temp files cleaned up after session (#43)
- **Bidirectional runner** — `ClaudeRunner` subprocess now opened with `stdin=PIPE`; new `inject_tool_result(request_id, data)` method writes JSON to stdin, enabling interactive tool-result injection (#50)
- **Plan Mode** — when Claude calls `ExitPlanMode`, the plan text is sent to Discord as an embed with Approve/Cancel buttons (`PlanApprovalView`); Claude's execution resumes only after approval; 5-minute timeout auto-cancels (#44)
- **Tool permission requests** — when Claude needs permission to execute a tool, Discord shows an embed with Allow/Deny buttons (`PermissionView`) showing tool name and JSON input; 2-minute timeout auto-denies (#47)
- **MCP Elicitation** — MCP server `elicitation` requests surfaced in Discord: form-mode generates a Modal with up to 5 fields from the JSON schema; url-mode shows a URL button with Done/Cancel; 5-minute timeout (#48)

### Changed
- `RunConfig` gains `image_paths: list[str] | None` field for per-invocation image passing
- `ClaudeRunner.__init__` accepts optional `image_paths` parameter; `_build_args()` appends `--image <path>` for each

## [1.3.0] - 2026-02-22

### Added
- **AI Lounge** (`LoungeChannel`) — shared Discord channel where concurrent Claude Code sessions announce themselves; hooks and concurrency notice injected automatically into every session's system prompt (#102, #107)
- **Startup resume** — bot restart auto-resumes interrupted sessions via `on_ready`; `pending_resumes` DB table tracks sessions that need resumption (#115)
- **`POST /api/spawn`** — programmatic Claude Code session creation from external callers (GitHub Actions, schedulers, other Claude sessions) without a Discord message trigger (#113)
- **`DISCORD_THREAD_ID` env injection** — subprocess env includes `DISCORD_THREAD_ID` so Claude can self-register for resume via `mark-resume` endpoint without knowing its session ID (#116)
- **Auto-mark on upgrade restart** — `AutoUpgradeCog` marks active sessions for resume before applying a package upgrade restart, so sessions survive bot upgrades (#126)
- **Auto-mark on any shutdown** — `cog_unload()` marks active sessions for resume on any bot shutdown (not just upgrades), ensuring no session is lost on `systemctl restart` (#128)
- **Automatic worktree cleanup** — `WorktreeCleanupCog` removes stale git worktrees left by finished sessions on a configurable interval (#124)
- **Stop button always at bottom** — Stop button is re-posted to the thread after each assistant message so it stays reachable without scrolling (#119)
- **`BridgeComponents.apply_to_api_server()`** — convenience method to wire `CoordinationChannel` and `SessionRegistry` into the REST API server; also auto-wired in `setup_bridge()` (#103)
- **`session_registry` in scheduler tasks** — `SchedulerCog` passes `session_registry` into spawned tasks so Claude can detect concurrent sessions before starting (#99)

### Changed
- **Layered architecture refactor** — large-scale internal refactor introducing `RunConfig` (immutable per-run config) and `EventProcessor` (stateful stream processor), replacing ad-hoc kwargs threading through the runner stack (#110)
- **Dead code removal** — eliminated unreachable branches and unused symbols identified by vulture, ruff, and coverage analysis (#104)
- **README rewrite** — README now leads with the concurrent multi-session development use case as the primary value proposition (#100)

### Fixed
- `session_start_embed` sent exactly once regardless of how many `SYSTEM` events arrive (#105)
- docs-sync webhook sent from `auto-approve.yml` after PR merge (was missing) (#106)
- Duplicate result text guarded by flag instead of fragile string comparison (#109)
- `spawn_session` made non-blocking via `asyncio.create_task` to avoid blocking the event loop (#117)
- `ServerDisconnectedError` from aiohttp on bot shutdown now handled gracefully (#120)
- Pre-commit hook exits with a clear error message when `uv` is not installed (#121)
- `asyncio.TimeoutError` in `auto_upgrade` now caught correctly on Python 3.10 (#123)
- `asyncio.TimeoutError` in `runner` and `ask_handler` now caught correctly on Python 3.10 (#130)

## [1.2.0] - 2026-02-20

### Added
- **Scheduled Task Executor** (`SchedulerCog`) — register periodic Claude Code tasks via Discord chat or REST API. Tasks are stored in SQLite and executed by a single 30-second master loop. No code changes needed to add new tasks (#90)
- **`/api/tasks` REST endpoints** — `POST`, `GET`, `DELETE`, `PATCH` for managing scheduled tasks. Claude Code calls these via Bash tool using `CCDB_API_URL` env var (#90)
- **`TaskRepository`** (`database/task_repo.py`) — CRUD for `scheduled_tasks` table with `get_due()`, `update_next_run()`, enable/disable support (#90)
- **`ClaudeRunner.api_port` / `api_secret` params** — when set, `CCDB_API_URL` (and optionally `CCDB_API_SECRET`) are injected into Claude subprocess env, enabling Claude to self-register tasks (#90)
- **`setup_bridge()` auto-discovery** — convenience factory that auto-wires `ClaudeRunner`, `SessionStore`, and `CoordinationChannel` from env vars; consumer smoke test in CI (#92)
- **Zero-config coordination** — `CoordinationChannel` auto-creates its channel from `CCDB_COORDINATION_CHANNEL_NAME` env var with no consumer wiring needed (#89)
- **Session Sync** — sync existing Claude Code CLI sessions into Discord threads with `/sync-sessions` command; backfills recent conversation messages into the thread (#30, #31, #36)
- **Session sync filters** — `since_days` / `since_hours` + `min_results` two-tier filtering, configurable thread style, origin filter for `/sessions` (#37, #38, #39)
- **LiveToolTimer** — live elapsed-time updates on long-running tool call embeds (#84, #85)
- **Coordination channel** — cross-session awareness so concurrent Claude Code sessions can see each other (#78)
- **Persistent AskView buttons** — bus routing and restart recovery for interactive Discord buttons (#81, #86)
- **AskUserQuestion integration** — `AskUserQuestion` tool calls render as Discord Buttons and Select Menus (#45, #66)
- **Thread status dashboard** — status embed with owner mention when session is waiting for input (#67, #68)
- **⏹ Stop button** — inline stop button in tool embeds for graceful `SIGINT` interrupt without clearing the session (#56, #61)
- **Token usage display** — cache hit rate and token counts shown in session-complete embed (#41, #63)
- **Redacted thinking placeholder** — embed shown for `redacted_thinking` blocks instead of silent skip (#49, #64)
- **Auto-discover registry** — bot auto-discovers cog registry; zero-config for consumers (#54)
- **Concurrency awareness** — multiple simultaneous sessions detected and surfaced in Discord (#53)
- **`upgrade_approval` flag** — gate `AutoUpgradeCog` restart behind explicit approval before applying updates (#60)
- **`restart_approval` mode** — `AutoUpgradeCog` can require approval before restarting the bot (#28)
- **DrainAware protocol** — cogs implementing `DrainAware` are auto-discovered and drained before bot restart (#26)
- **Pyright** — strict type checking added to CI pipeline (#22)
- **Auto-format on commit** — Python files are auto-formatted by ruff before every commit to prevent CI failures (#16)

### Changed
- **Test coverage**: 152 → 473 tests
- Removed `/skills` command; `/skill` with autocomplete is the sole entry point (#40)
- Tool result embeds show elapsed time in description rather than title field (#84, #88)

### Fixed
- Persistent AskView buttons survive bot restarts via bus routing (#81)
- SchedulerCog posts starter message before creating thread (#93, #94)
- GFM tables wrapped in code fences for consistent Discord rendering (#73, #76)
- Table header prepended to continuation chunks for Discord rendering (#73, #74)
- Markdown tables kept intact when chunking for Discord (#55, #57)
- Concurrency notice strengthened with diagnostic logging (#52, #62)
- Active Claude sessions drained before bot restart (#13, #15)
- `raw` field added to `StreamEvent` dataclass (#20)
- Extended thinking embed rendered as plain code block (#18, #19)
- `notify-upgrade` workflow triggered on PR close rather than push (#17)
- Auto-approve workflow waits for active webhook triggers before merging (#24)

## [1.1.0] - 2026-02-19

### Added
- **`/stop` command** — Stop a running Claude Code session without clearing the session ID, so users can resume by sending a new message (unlike `/clear` which deletes the session)
- **Attachment support** — Text-type file attachments (plain text, Markdown, CSV, JSON, XML, etc.) are automatically appended to the prompt; up to 5 files × 50 KB per file, 100 KB total
- **Timeout notifications** — Dedicated timeout embed with elapsed seconds and actionable guidance replaces the generic error embed for `SESSION_TIMEOUT_SECONDS` timeouts

### Changed
- **Test coverage**: 131 → 152 tests

## [1.0.0] - 2026-02-19

### Added
- **CI/CD Automation**: WebhookTriggerCog — trigger Claude Code tasks from GitHub Actions via Discord webhooks
- **Auto-Upgrade**: AutoUpgradeCog — automatically update bot when upstream packages are released
- **REST API**: Optional notification API server with scheduling support (requires aiohttp)
- **Rich Discord Experience**: Streaming text, tool result embeds, extended thinking spoilers
- **Bilingual Documentation**: Full docs in English, Japanese, Chinese, Korean, Spanish, Portuguese, and French
- **Auto-Approve Workflow**: GitHub Actions workflow to auto-approve and auto-merge owner PRs
- **Docs-Sync Workflow**: Automated documentation sync with infinite loop prevention (3-layer guard)
- **Docs-Sync Failure Notification**: Discord notification when docs-sync CI fails

### Changed
- **Architecture**: Evolved from mobile-only Discord frontend to full CI/CD automation framework
- **Test coverage**: 71 → 131 tests covering all new features
- **Codebase**: ~800 LOC → ~2500 LOC
- **README**: Complete rewrite reflecting GitHub + CI/CD automation capabilities

### Fixed
- Duplicate docs-sync PRs caused by merge conflict resolution triggering re-runs

## [0.1.0] - 2026-02-18

### Added
- Initial release — interactive Claude Code chat via Discord threads
- Thread = Session model with `--resume` support
- Real-time emoji status reactions (debounced)
- Fence-aware message chunking
- `/skill` slash command with autocomplete
- Session persistence via SQLite
- Security: subprocess exec only, session ID validation, secret isolation
- CI pipeline: Python 3.10/3.11/3.12, ruff, pytest
- Branch protection and PR workflow

[Unreleased]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v4.2.0...HEAD
[4.2.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v4.1.0...v4.2.0
[4.1.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v4.0.0...v4.1.0
[4.0.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v3.4.0...v4.0.0
[3.4.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v3.3.0...v3.4.0
[3.3.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v3.2.0...v3.3.0
[3.2.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v2.2.0...v3.0.0
[2.2.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v2.1.24...v2.2.0
[2.1.24]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v2.1.0...v2.1.24
[2.1.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v2.0.5...v2.1.0
[2.0.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.9.0...v2.0.5
[1.9.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.7.5...v1.8.0
[1.7.5]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.6.0...v1.7.5
[1.6.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.4.1...v1.5.0
[1.4.1]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ebibibi/ebi-agent-chat-relay/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/ebibibi/ebi-agent-chat-relay/releases/tag/v0.1.0
