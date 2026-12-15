---
type: adr
id: ADR-0048
title: Build Console screens from page kinds and a shared widget catalog, with providers that supply data only
decision: A page gets a kind. Besides today's list, a board kind lays out widgets from a catalog the Console owns. Data widgets come from the provider; live widgets (threads, decision cards, the ask box) are the Console's own, and a provider only says which. A provider supplies the board as JSON - pushed over /api/pages by any session or job, or pulled from a Python provider file the operator enables - and receives declared actions, which answer with a fixed set of effects (undo, open, panel, confirm). No provider code runs in the browser. Goals is rebuilt as the first provider, against a parity table and its existing browser tests, before the hand-built screen is removed.
status: accepted
date: 2026-12-15
decided_by: human+ai
deciders: [owner, Claude]
scope: repository
extends: ADR-0018
---

# ADR-0048: Build Console screens from page kinds and a shared widget catalog

## Context

The Goals screen (ADR-0029, ADR-0036, ADR-0039, ADR-0042, ADR-0043, ADR-0047) is built by hand.
It is roughly 7,200 lines that serve that one screen: `goals.py`, `goal_tree*.py`,
`goal_outcome.py`, `goal_tasks.py`, `placement.py` and their routes on the server, and `goals.js`,
`goalsdash.js`, `goaltree.js`, `goaltasks.js` and their stylesheets in the browser. On top of that,
`app.js` names the screen on about 30 lines, and `index.html` hard-codes its containers and scripts. Parts of
it are good ideas worth keeping (one note as the only copy, labels read in Japanese and English, a
folder's place set by one frontmatter key, writes guarded by the file's revision with undo), but
none of them is a part another screen can use.

So the next screen of the same shape - "a few numbers against targets, a tree or list of things
with their next step, a button on each line that starts work" - would be another few thousand lines
and more branches in `app.js`. The owner wants the opposite: screens that people can plug into the
Console the way they add a page today, for whatever they want to track.

ADR-0018 already made a screen registered data instead of loaded code, for a reason that still
holds: the Console acts with the signed-in person's authority (it can reply into any session, and
sessions run arbitrary commands), so a script in its origin has all of that. ADR-0018 also said a
page is one list with fixed actions, and that "a `kind` on the page is the place to add" a screen
that does not fit, once a real case exists. The Goals screen is that case.

## Decision

The owner's condition for adopting this: the Goals screen of today must be reproducible on it. A
first draft had six display widgets and one revision per board. Checked against the code, it could
not do that: it had no live threads, filters, forms with several fields or screen state, and nothing
that shows outside the page. The decision below includes what was missing;
[Parity](#parity-with-the-goals-screen) maps every function to it.

### 1. A page has a kind; the Console owns every kind

`PUT /api/pages/{slug}` takes an optional `kind`. `list` is today's page and stays the default, so
every existing page and generator keeps working. `board` is new: a page drawn as a layout of
widgets. New kinds are added to the Console's code by a reviewed change, never shipped by a
provider. Slugs, the menu, the open count and the 20-page limit work as they do now.

### 2. The widget catalog

A board is `{"schema", "sig", "state", "sections": [{"id", "title", "fold", "widgets": [...]}]}`.
`state` is `ready`, `setup` (the board holds a form that configures the provider) or `error`.

**Data widgets** draw what the provider sends:

| Type | Draws |
|---|---|
| `stat` | label, value, optional target, previous value and change, tone, bar |
| `tree` | nodes with children; `layout` is `cards` (the first level always shown) or `rows` (a flat list is a tree of depth one) |
| `text`, `links` | Markdown with HTML off; plain links |
| `form` | one or more fields: `text`, `multiline`, `date`, `time`, `datetime`, `number`, `choice`, `search` (a filtered picker), `files` |
| `html` | markup in a frame with scripts, forms and same-origin access off |

**Live widgets** are the Console's own parts. The provider says which, the Console draws the current
state from its own board, so they are never as old as the provider's last answer:

| Type | Draws |
|---|---|
| `threads` | the threads with the given ids: status, title, last activity, children, finished ones behind a toggle; `style` is `line` or `full` (the board's own row with its menu) |
| `decisions` | the open decision cards of the given threads, answered in place, in the secretary's order |
| `ask` | the box that starts a thread from text and attachments |

**A node** (a tree node or row) has an `id`, `title`, `icon`, `tone`, a `sub` line, `cells`, `detail`
and `actions`. `cells` is an ordered list of small parts: `chip` (text, tone, hint, optional link or
action), `stat`, `bar` (done / total) and `tally` (icon and number per state). `detail` is a list of
sections of widgets shown when the node is opened; a cell may open it at one section, and a
`detail` marked `load` is asked for only then.

**Filters.** A board may declare facets (`{"id", "label", "values", "default"}`), and a node carries
its value per facet. The Console draws the toggles with counts and folds what is filtered out into
one line that names it. A node marked `keep` stays in sight whatever the filter (something runs
there, or waits on the person).

### 3. What the renderer guarantees

These were solved once by hand in the Goals screen and belong to the Console, not to each provider:

- What is open, folded, filtered or chosen is kept per page and browser, keyed by node id.
- A part is redrawn only when its own data changed. A form being typed in, its draft, the focus, the
  scroll position and an IME composition survive a refresh.
- The Console asks again with the last `sig` and an unchanged board answers without a body.
- Links and effects can target a node (`#page/<slug>/<node id>`): the Console opens its parents,
  scrolls to it and marks it.
- Phone layout, keyboard use and accessible names come with the widgets.
- Everything is drawn with `textContent` or the Markdown renderer with HTML off. A link is `http`,
  `https` or a Console deep link, and anything else is dropped.
- Payload size, node count and depth have documented limits with a clear error. Goals on a real
  workspace sets their floor.

The request carries the person's language; the provider answers in it. The Console's own words (undo,
reload, hidden) follow the Console's language.

### 4. Providers supply data; two ways to supply it

Both produce the same JSON, and the renderer cannot tell them apart:

- **Push.** Any session, script or scheduled job writes a snapshot: `PUT /api/pages/{slug}/board`. It
  needs no installation and no restart. It suits data that changes when a job runs. Trust is that of
  ADR-0018: text, links and references to threads, nothing more.
- **Pull.** A Python file in a directory the operator names, with a `setup` function, the way custom
  Cogs are loaded (`cog_loader.py`). It suits data read live. A provider has `board(ctx)`, optionally
  `detail(ctx, node)`, `act(ctx, action)`, `tick(ctx)` (called on the Console's periodic pass, for work
  a person switched on) and `placements(ctx)` (section 6). It runs inside the relay with the relay's
  trust, the same as a custom Cog, which is why the operator has to enable it. A provider that fails
  shows an error on its own page only.

`ctx` is the supported surface, so a provider does not reach into the Console's internals: the
language, the board's items, the Workspace snapshot, revision-checked note reads and writes, starting
a thread (with its folder, tags, title and brief), and a small store for settings.

### 5. Actions are declared, and answer with effects

An action is `{"id", "label", "tone", "confirm", "form", "token"}`. A tap goes to
`POST /console/api/pages/{slug}/actions` with the Console's sign-in and CSRF check. Who acted is
recorded by the relay and never taken from the request.

- **`token` belongs to what the action changes**, not to the board: for Goals it is the revision of one
  file. A token that no longer matches answers 409, the page reloads and nothing is overwritten. One
  revision for the whole board would refuse a tap whenever anything else moved.
- **The answer is a list of effects** from a fixed set: `toast` (optionally with `undo`, which is
  another declared action), `open` (a thread, note or node), `panel` (widgets shown on the page),
  `confirm` (a question whose text depends on what the provider just found, with the action that
  follows a yes) and `reload`.
- **Console actions** need no provider code: open a thread or note, finish threads with undo, start a
  thread. A provider names them with their arguments, and the Console runs them as if the person had
  used its own button.
- **For a push page** an action starts a thread from a prompt declared with it, or is queued for the
  provider to read and resolve (`GET /api/pages/{slug}/actions?state=open`), as list items are.

### 6. What a page may place outside itself

Goals also shows in places that are not its page. Each is a named slot the Console draws:

- **Thread chip**: a pull provider's `placements(ctx)` says which node each thread belongs to and why.
  The Console shows it in the thread's header and under its row, with a picker that sends the
  provider's `place` action.
- **Thread brief**: text a pull provider adds to the context of a thread placed under a node.
- **Menu**: title, number, position and shortcut. The operator or the person chooses which page the
  Console opens on; a provider cannot take the first screen by itself.

### 7. No provider code in the browser

The browser only ever runs the Console's own code. The `html` widget covers looks the catalog cannot
give, without interaction. Interactive provider code would be a separate ADR about a sandboxed frame
with a narrow message API, not a relaxation of this one.

### 8. Goals is the first provider, and parity decides the switch

1. Board schema, renderer and data widgets behind the development preview setting. `list` is untouched.
2. Live widgets, actions with effects, filters and the slots.
3. Goals as a pull provider over the existing `goals.py`, `goal_tree.py` and their checks. The note
   format and the rules do not change. Both screens are available side by side.
4. The browser tests of the hand-built screen (`tests/console_goal*.browser.cjs`) run against the
   board page, with selectors changed and what they check unchanged. The owner compares both screens on
   a desktop and a phone.
5. One more real screen, not goal-shaped, is built as a provider. What it lacks is added, or the
   catalog is reshaped, before the schema is called stable.
6. Only after 4 and 5: the menu entry moves to the board page, and the hand-built browser code, the
   goals branches in `app.js` and the fixed containers in `index.html` are deleted.

If step 4 finds something the board cannot do, the hand-built screen stays until it can.

## Parity with the Goals screen

Same functions and same information; spacing and markup may differ. Checked by reading the code of
2026-12-15, including the open work in #1940, #1959 and #1978. It is a mapping on paper: step 4 is the
proof.

| Today | On the board | In the first draft |
|---|---|---|
| Share of work serving a goal, 7 and 30 days | `stat` with bar and tone | yes |
| Goal cards, sub-goals, contexts, projects; first level always shown, deeper on tap | `tree`, `cards` | partly |
| Metric with target and change, level, the person's time, AI-only count | `stat` and `chip` cells | partly |
| Milestone bar and roll-up, next step, done-when | `bar` cell, `sub`, `text` | partly |
| State badge, states rolled up per goal | `chip`, `tally` | no |
| State filter, folded line, busy nodes kept in sight, notice of what is hidden | facets, `keep` | no |
| Open and folded parts remembered per browser | renderer | no |
| Threads of a node with live status; finished ones on request; child counts | `threads` | no |
| All threads by goal, with the board's own rows | `threads`, `full`, in a `tree` | no |
| Decision cards answered in place, also ranked at the top (#1940) | `decisions` | no |
| Move in the tree, link and unlink projects, rebind lost threads (searchable picker) | `form` with `search`, `token`, `undo` | no |
| Write and edit a goal, over-limit question, reorder, pause, complete | `form`, `confirm` effect, actions | partly |
| Next actions: hand to AI, open, tick off, add to a chosen file | nodes, actions, `form` with `choice` | partly |
| Suggested next move for a stalled goal | node with actions | yes |
| Ask AI about a node, with pasted or dropped files | `ask` | no |
| 🔍 check: finds first, then asks with the number found | `confirm` effect | no |
| 📋 list of mismatches | `panel` effect | no |
| 🔄 update; one per scope, the button opens the running one | action replaced by `open` while running | partly |
| Finish the threads of an archived project, with undo | Console action | no |
| Detail panel opened at the part a chip is about, warnings loaded later (#1940) | `detail`, `load` | no |
| Daily follow-up a person switches on (#1940) | action, `tick` | no |
| Conflict with an edit in Obsidian: reload, nothing overwritten | `token` | no |
| Typing survives the refresh; drafts kept | renderer | no |
| Jump to a goal or to unlinked threads | node target | no |
| Choosing the goals note when none is set | `state: setup`, `form` | no |
| 🧭 chip in the thread header and under rows | thread chip slot | no |
| Goal context given to the agent of a thread | thread brief slot | no |
| Menu count, shortcut, first screen | menu slot | partly |
| Related pages, deliverables | `links` | yes |

## Alternatives considered

- **Keep building screens by hand.** Each screen costs thousands of lines and widens `app.js`.
  Rejected: it is the situation this ADR exists to end.
- **A directory of JavaScript the Console loads.** The most flexible, and the option ADR-0018
  rejected: a script in the Console's origin holds the person's full authority. Still rejected.
- **Sandboxed iframe apps with a message API.** Safe if the API is narrow, but every app
  re-implements layout, theming, mobile and language, and the API surface becomes the real design
  problem. Deferred until a screen exists that the catalog plus the `html` widget cannot express.
- **Fewer widgets, with Goals keeping some code of its own.** Smaller, but the first provider would not
  prove the mechanism, and the next screen with threads or filters would be hand-built again. Rejected.
- **Python entry points for pull providers.** The relay already loads extensions from a directory the
  operator names; a second way to load code would need its own rules. Rejected.

## Consequences

- Existing list pages, their API and their generators do not change.
- The catalog is larger than a list of display widgets, because the Goals screen is mostly about
  acting on threads. The cost is paid once, in the Console.
- A push page gets the same widgets, but its own data is as old as its last write. Threads and
  decisions on it are live.
- The Console takes on a schema it must keep compatible. `schema` is a version, and a type a Console
  does not know is drawn as a "not supported here" line rather than failing the page.
- Pull providers enlarge what runs inside the relay. They are enabled per deployment and documented
  with the same warning as custom Cogs.
- Frontend parity (ADR-0040): the board JSON is frontend-neutral, so Discord or Teams can later show a
  summary of a board without new provider code.
- Work on the hand-built Goals screen goes on meanwhile. A function added there adds a row to the
  parity table, or the switch in step 6 would drop it.
- Until step 6 the Goals screen exists twice; that is the cost of proving the catalog on it.
