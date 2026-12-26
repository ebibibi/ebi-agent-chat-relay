# Review decks (experimental)

A review deck is a set of small visual checks an agent hands a person: "does this screenshot look
right", "is this the wording we agreed", "does the rendered page overlap". The person goes through
the cards one at a time in the Console, on a phone held upright: **swipe right to approve, left to
send back** with a reason, or write an instruction. When the deck is done (or the person sends it
early), the answers arrive in the thread that registered it as one message with a JSON result, and
that thread's agent continues from it.

A decision request asks one question of someone who has forgotten the matter (see
[Secretary mode](console.md#secretary-mode)). A deck is the other shape: many looks, one answer
each. Why it is a separate store is in [ADR-0030](adr/0030-add-review-decks-beside-decision-requests.md).

## Register a deck

```bash
cat > deck.json <<'JSON'
{
  "title": "Settings screen after the redesign",
  "intro": "Optional one paragraph for the person",
  "cards": [
    {"id": "header", "title": "Header", "check": "The title fits on one line",
     "image": "https://example.com/header.png"},
    {"id": "save", "title": "Save button", "check": "It says Save, not Submit",
     "markdown": "**Save** is the label", "reasons": ["wording", "too long"]},
    {"id": "page", "title": "Rendered page", "check": "Nothing overlaps",
     "html": "<h1>Settings</h1><p>…</p>", "url": "https://example.com/settings"}
  ]
}
JSON
curl -s -X POST "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/reviews" \
  -H "Content-Type: application/json" --data-binary @deck.json
# 201 {"deck": {"id": "3f2a…", "console_path": "/#review/3f2a…", "state": "open", …}}
```

Give the person the `console_path` link. Open decks are also listed in the Console menu under
**🃏 Reviews**.

| Deck field | Meaning |
|---|---|
| `title` | Required, up to 120 characters |
| `cards` | Required, 1-50 cards, shown in this order |
| `intro` | Optional, up to 1,000 characters |
| `key` | Optional, 1-40 of letters, digits, `_ . : -`. A new deck with the key of an open deck of the same thread replaces it (the old one becomes `replaced`) |
| `reasons` | Optional default reasons for every card (1-8, each up to 40 characters) |

| Card field | Meaning |
|---|---|
| `id` | Required, unique in the deck, 1-64 of letters, digits, `_ . : -`. Comes back in the result |
| `title` | Required, up to 120 characters |
| `check` | Required, up to 500 characters: what to look at. One check per card |
| `image` | Optional: an `https` URL, or a file uploaded with `POST /api/reviews/files`. Shown fitted to the card; a tap opens it full screen with zoom, so a full-resolution screenshot is fine |
| `markdown` | Optional, up to 20,000 characters. Rendered with raw HTML off and sanitized; images in it are not loaded (use `image`) |
| `html` | Optional, up to 100,000 characters. Shown in an iframe with an empty `sandbox`: no scripts, forms, popups or same-origin access. Send `markdown` or `html`, not both |
| `url` | Optional `http(s)` link the person can open in a new tab |
| `reasons` | Optional reasons for this card only |

Without `reasons` a card offers the default codes `layout`, `wording`, `spec`, `data`, `other`,
which the Console shows in the person's language. Custom reasons are shown and returned as given.

A deck with problems is refused with `400` and every problem listed, like a decision request.
A thread may hold 10 open decks (`409` beyond that).

### Upload a screenshot

```bash
curl -s -X POST "$CCDB_API_URL/api/reviews/files" \
  -H "Content-Type: image/png" -H "X-Filename: header.png" --data-binary @header.png
# 201 {"url": "/console/api/reviews/files/<token>/header.png", "type": "image/png", …}
```

PNG, JPEG, GIF and WebP up to 10 MB, recognised by their bytes (the same checks as
[page files](console-pages.md#upload-an-image-or-video)). Files are kept under `review_files/`
next to the database and served only to a signed-in Console user, inert.
The `review_files/` directory can be a symlink. The Console returns `404` if any directory or file
below it on the path to the image is a symlink.

## What the person does

- **Right** (swipe, the Approve button, or →): approve.
- **Left** (swipe, the Send back button, or ←): send back. Pick reason chips and/or write a word.
- **Instruct** (the button or ↑): write an instruction about this card instead of a verdict.
- **Undo** (the button, `Z` or Backspace): take back the last answer.
- **Send so far**: go to the summary early; unanswered cards are listed as `unreviewed`.
- **Withdraw**: drop the whole deck without answering. The thread is not told; its deck reads
  `withdrawn`.

Marking the thread done withdraws its open decks too. A thread with an open deck is not completed
[automatically](auto-complete.md).

The summary shows every answer and takes an optional instruction for the whole deck. Progress is
kept in the browser, so closing the screen loses nothing. A deck is answered once: a second send
is refused with `409`.

## What comes back

The thread receives a message as if the person had replied in the Console (so a running turn takes
it as input, otherwise it queues and starts the next turn):

````text
🃏 Review deck "Settings screen after the redesign" answered: 1 approved, 1 sent back, 1 with an instruction.
Continue from this result: …

```json
{
  "type": "review_result",
  "deck_id": "3f2a…",
  "key": "",
  "title": "Settings screen after the redesign",
  "complete": true,
  "counts": {"approve": 1, "reject": 1, "instruct": 1, "unreviewed": 0},
  "answers": [
    {"card_id": "header", "title": "Header", "verdict": "approve", "reasons": [], "comment": ""},
    {"card_id": "save", "title": "Save button", "verdict": "reject", "reasons": ["wording"], "comment": "Say 保存する"},
    {"card_id": "page", "title": "Rendered page", "verdict": "instruct", "reasons": [], "comment": "Check the dark theme too"}
  ],
  "unreviewed": [],
  "instructions": "Looks good overall"
}
```
````

`verdict` is `approve`, `reject` or `instruct`. `reasons` is non-empty only for `reject`.
A very long result arrives as an attached text file, the way a long Console reply does.
The result is also kept with the deck:

```bash
curl -s "$CCDB_API_URL/api/reviews/<deck_id>"                     # one deck, "result" once answered
curl -s "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/reviews"    # the thread's decks, newest first
curl -s -X DELETE "$CCDB_API_URL/api/threads/$DISCORD_THREAD_ID/reviews/<deck_id>"   # withdraw
```

If the result cannot be delivered (the thread is gone, the bot is not ready), the Console shows the
error and the deck stays open, so the person can send again.

## Limits of this version

- One person answers a deck; there is no per-card assignment.
- Cards are shown in the order given; there is no shuffle or grouping.
- Up-swipe is not a gesture: vertical movement stays the page's scroll, and Instruct is a button.
