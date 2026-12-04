# Proceeding when nobody answers a decision card

A decision card ([ADR-0024](adr/0024-add-a-secretary-mode-built-around-decisions.md)) waits for
the person. For some kinds of work that wait costs more than it protects: the agent recommends a
reversible choice ("write the draft, publish nothing") and the card sits for days. This feature
lets the **owner** list such kinds of work in advance. A card that names one of them proceeds
with its recommended option once its time has passed (#1478).

It is **off by default**. Until the owner turns a scope on (in the Console or in the scope
file) every card waits for a person, exactly as before, and agents are not told about it.
A new installation stays off on purpose: this feature makes silence count as consent, and
consent is the one thing a default cannot give on the owner's behalf.

## Turning it on in the Console

Open **🗂 Secretary** and unfold the last block, **⏱️ When nobody answers a card in time**
(#1759). Each scope has a switch; a change applies to the next card and the next pass at once,
with no file and no restart. The Console offers a fixed list of reversible work only:

| Scope | What silence may approve |
|---|---|
| `drafts` | Write drafts, manuscripts, notes and documents; publish or send nothing |
| `readonly_checks` | Read-only investigation and checks: change no system |

Nothing a browser sends can add to that list: the route refuses any other key, so publishing,
sending, payment, deletion and production changes cannot be switched on from the screen. Only
a signed-in owner can switch, through the Console's usual sign-in, CSRF header and change rate
limit (`POST /console/api/defaults/decision-defaults` with `{"scope": "drafts", "mode":
"on"}`; `GET` returns the state). The switches live in the relay's settings table
(`decision_defaults.scope.<key>` = `on`/`off`).

## The scope file

The file still works, alone or beside the switches. Point `CCDB_DECISION_DEFAULTS_FILE` at a
JSON file:

```json
{
  "scopes": {
    "drafts": {"label": "Write drafts and notes in the repository; publish or send nothing"},
    "readonly_checks": {"label": "Read-only investigation: no change to any system"}
  }
}
```

The file is re-read on every pass and every request, so editing the list takes effect without a
restart; setting or unsetting the variable itself needs one. A file can list scopes the Console
does not offer (for example `repo_pr`, "branches and PRs in a personal repository, no merge");
the Console shows those read-only.

### When both say something

- **A Console switch wins for its own key.** Switched off in the Console, `drafts` is off even
  if the file lists it; switched on, it is on even if the file does not. `"mode": "default"`
  removes the switch and lets the file decide again. Turning a file scope off from the screen is
  always allowed, because off is the safe direction.
- **Scopes only the file lists** follow the file and cannot be switched in the Console.
- **A label the file gives** a catalog key (say, in Japanese) is kept when the Console turns
  that key on; otherwise the catalog's label is used.
- **A broken file turns everything off**, the Console switches included: the file is the
  operator's word, and a guard that cannot be read is not consent. The Console says so and
  disables the switches until the file is fixed or the variable removed.
- **A switch that cannot be read** (the settings store fails) counts as off, even over the file.

## What agents send

With any scope on, agents learn an extra field on a ❓ or 👀 request:

```json
"if_no_answer": {"after": "2026-11-23T09:00:00+09:00", "scope": "drafts"}
```

The request is refused (400) when the scope is not in the list, the time has no offset, no
option is marked recommended, or the card is a 📋 action (a task only the person can do).
With every scope off, a request carrying the field is refused too, so no agent stores a
promise nothing will keep.

## What happens at the time

A Console loop (every 60 seconds) looks at open cards whose time has passed. For each one whose
scope is still on, that nobody moved to **Later**, and whose thread is idle (not running,
queued, done, a completion candidate or archived), it posts this into the thread:

> ⏱️ Nobody answered the card "…" by …. Proceeding with the recommended option **…** — …
> This is an automatic default, not the person's answer …

and closes the card with reason `defaulted`. The notice resumes the agent like a reply would,
but it is not attributed to the person and is not counted as their attention. At most one card
per thread and three cards in total proceed per pass.

## What silence never approves

A scope key that names publishing, sending, mail, posting, payment, purchase, billing,
deletion, removal or production (`publish`, `send`, `mail`, `post`, `pay`, `delete`, `prod`, …)
is refused when the file is loaded, and a file that fails validation turns the whole feature
**off**, never on. The Console cannot name such a scope at all: it switches only its fixed list. The harm of a broken guard here is work proceeding without consent, so the
guard fails closed.

## Related

- Finishing an item in the Console (**Done**) now closes its open cards, as 🏁/✅ always did.
  Before, a card outlived the finished thread and came back as soon as anything touched it.
- Agents are told that an open card does not stop independent work in the same thread.
- Decisions of one family are already gathered under the root thread (**Decide together** in
  [console.md](console.md)).
