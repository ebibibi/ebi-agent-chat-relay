---
type: adr
id: ADR-0048
title: Build Console screens from page kinds and a shared widget catalog, with providers that supply data only
decision: A page gets a kind. Besides today's list, a board kind lays out widgets from a catalog the Console owns (stat, progress, rows, tree, links, text). A provider supplies the board as JSON - pushed over /api/pages by any session or job, or pulled from an in-process Python provider registered by entry point - and receives the actions a person taps. No provider code runs in the browser. The Goals screen is rebuilt as the first provider, and the catalog is only fixed once a second real screen fits it too.
status: proposed
date: 2026-12-15
decided_by: human+ai
deciders: [owner, Claude]
scope: repository
extends: ADR-0018
---

# ADR-0048: Build Console screens from page kinds and a shared widget catalog

## Context

The Goals screen (ADR-0029, ADR-0036, ADR-0039, ADR-0042, ADR-0043, ADR-0047) is built by hand.
It is roughly 5,800 lines of code that serve that one screen: `goals.py`, `goal_tree*.py`,
`goal_outcome.py`, `goal_tasks.py` and their routes on the server, and `goals.js`, `goalsdash.js`,
`goaltree.js`, `goaltasks.js` in the browser. On top of that, `app.js` has about 30 places that ask
`state.view === "goals"`, and `index.html` hard-codes the screen's containers and scripts. Parts of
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

### 1. A page has a kind; the Console owns every kind

`PUT /api/pages/{slug}` takes an optional `kind`. `list` is today's page and stays the default, so
every existing page and generator keeps working. `board` is new: a page drawn as a layout of
widgets. New kinds are added to the Console's code by a reviewed change, never shipped by a
provider. Slugs, the menu, the open count and the 20-page limit work as they do now.

### 2. A widget catalog derived from what Goals draws today

A board is `{"rev", "sections": [{"id", "title", "widgets": [...]}]}`. Each widget has an `id`, a
`type` and its data. The first catalog is exactly what the Goals screen needs, nothing more:

| Type | Draws | Goals uses it for |
|---|---|---|
| `stat` | a label, a current value, an optional target and previous value, a tone (`good`, `low`, `none`) | the 指標 line, the share of work serving a goal |
| `progress` | a bar for current / target, or a fraction | outcome against target |
| `rows` | lines with a title, a sub-line, badges, a link and actions; optional star and order | the goal list, next steps, related threads |
| `tree` | nodes with the same fields as rows and children; levels below a depth open on tap | the goal tree |
| `links` | plain links | related pages |
| `text` | Markdown with HTML off, rendered like notes (`markdown.js`) | done-when, why |

Rules shared by every widget:

- Everything is drawn with `textContent` or the Markdown renderer with HTML off. A link is `http`,
  `https` or a Console deep link (`/#focus/...`, `/#note/...`) and anything else is dropped.
- A widget is redrawn only when its own data changed (compared by a hash of its JSON), the way
  the goals dashboard avoids repainting on every board refresh today.
- Limits keep a provider from flooding the page: payload size, number of widgets, tree depth and
  nodes per level, each with a documented value and a clear error.
- Labels a person reads come from the provider in the language it chooses; the Console's own words
  (open, undo, reload) follow the Console's language.

A type is added to the catalog only when a real screen needs it and it is not specific to one
screen. "A goal" is not a widget; "a line with a next step and a button" is.

### 3. Providers supply data; two ways to supply it

A provider is whatever produces a page's board and handles its actions. Two forms produce the same
JSON, and the Console cannot tell them apart:

- **Push.** Any session, script or scheduled job writes a snapshot:
  `PUT /api/pages/{slug}/board`. It needs no installation and no restart, so an agent can add a
  screen mid-turn, exactly as with list pages. It suits data that changes when a job runs (a weekly
  statistics page, a release dashboard).
- **Pull.** A Python provider installed next to the relay and registered under the entry point
  group `ccdb.console_providers` exposes `board(context) -> dict` and `act(context, action) -> dict`.
  The relay calls it when the page is opened and on the normal board refresh. It suits data that
  must be read live from a source the relay can see (the Goals note in the vault). A provider is
  enabled per deployment in configuration, like the custom Cog loader; installing a package does not
  enable it.

Pull providers run inside the relay, with the relay's trust, the same as a custom Cog. That is the
price of live data and the reason they are opt-in per deployment. Push providers keep ADR-0018's
trust: whoever can reach `/api/*` can write text and links, nothing more.

### 4. Actions are declared, and the relay carries them

A row or tree node may declare actions: `{"id", "label", "confirm", "input"}` where `input` is one
of the decision-card value kinds (text, date, number, choice). A tap goes to
`POST /console/api/pages/{slug}/actions` with the Console's sign-in and CSRF check, and carries the
board's `rev`. The relay records who acted (always `person`, never taken from the request) and then:

- for a pull provider, calls `act()`; a stale `rev` answers 409 and the page reloads, so nothing a
  person did not see is overwritten (the rule the goal tree follows today);
- for a push provider, either starts a thread from a prompt the provider declared with the action
  (`"run": "thread"`, the shape of the goal tree's 🔍 and 🔄 buttons), or queues the action for the
  provider to read and resolve (`GET /api/pages/{slug}/actions?state=open`, `PATCH ...`), the same
  way list items are resolved by automation.

`act()` may return an `undo` action, which the Console offers on its toast; undo is one more action,
not a special mechanism.

### 5. No provider code in the browser

The browser only ever runs the Console's own code. When a screen needs a look the catalog cannot
give, the escape hatch is an `html` widget drawn in a frame with scripts, forms and same-origin
access off, as HTML previews (`html-frame.html`) and review decks already do. A provider that needs interactive
code in the browser is out of scope for this decision; if it is ever needed, it is a separate ADR
about a sandboxed frame with a narrow message API, not a relaxation of this one.

### 6. Goals is the first provider, and a second screen sets the catalog

The catalog is not fixed from Goals alone, because a catalog shaped by one screen is that screen's
code under another name. The order is:

1. Write the board schema and the catalog renderer behind the development preview setting, with
   the `list` kind untouched.
2. Express the Goals dashboard and the goal tree as a pull provider that reads the same note and
   folders through the existing `goals.py` / `goal_tree.py` (the note format does not change), and
   show both screens side by side in the preview.
3. Express one more real screen as a provider before the catalog is called stable. It must not be
   goal-shaped; whatever it needs that the catalog lacks is added or the catalog is reshaped.
4. Switch the Goals menu entry to the board page, then delete `goalsdash.js`, `goaltree.js`,
   `goaltasks.js`, the goals branches in `app.js` and the fixed containers in `index.html`.

## Alternatives considered

- **Keep building screens by hand.** Each screen costs thousands of lines and widens `app.js`.
  Rejected: it is the situation this ADR exists to end.
- **A directory of JavaScript the Console loads.** The most flexible, and the option ADR-0018
  rejected: a script in the Console's origin holds the person's full authority. Still rejected.
- **Sandboxed iframe apps with a message API.** Safe if the API is narrow, but every app
  re-implements layout, theming, mobile and language, and the API surface becomes the real design
  problem. Deferred until a screen exists that the catalog plus the `html` widget cannot express.

## Consequences

- Existing list pages, their API and their generators do not change.
- A new tracking screen becomes a provider of a few hundred lines (or a job writing JSON) instead of
  a feature in the Console.
- The Console takes on a schema it must keep compatible; the board JSON is versioned, and a type a
  Console does not know is drawn as a plain "not supported here" line rather than failing the page.
- Pull providers enlarge what runs inside the relay. They are opt-in per deployment and documented
  with the same warning as custom Cogs.
- Frontend parity (ADR-0040): the board JSON is frontend-neutral, so Discord or Teams can later
  render a summary of a board (stats and the first rows) without new provider code.
- Until step 4 of the migration, the Goals screen exists twice behind the preview; that is accepted
  as the cost of proving the catalog on the real screen.
