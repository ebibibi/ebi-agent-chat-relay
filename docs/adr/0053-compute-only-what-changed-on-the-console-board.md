# ADR-0053: Compute only what changed on the Console board

- Status: accepted
- Date: 2026-12-26
- Issue: #2531

## Context

The Console shares one process, one event loop and one GIL with the sessions it shows. The
board was cached under the version of the whole database (#2006), which any row any agent
writes moves. With several agents working, nearly every poll therefore rebuilt everything:
thousands of rows became objects, then dicts, then triaged copies, then digests, to find the
one item that had changed.

Three things made opening the page worse than polling it:

- the home view asked for every finished item ever before it drew anything;
- the board waited for the goals pages to place every item, which reads the notes folder;
- those placements, about half a megabyte of JSON, were sent with every answer, also with
  `unchanged`.

## Decision

1. **Reuse by comparing inputs, per item.** Each step keeps, per item, what it was made from
   and what came out, and computes again only when the inputs differ: rows to objects
   (`row_cache.py`), objects to items (`BuiltItems`), items to triaged items (`TriagedItems`),
   items to digests (`ItemDigests`). Nothing announces a change, so nothing can forget to.
2. **What the clock changes is an input too.** An ended snooze or a passed due date is part of
   the comparison; an item with a due or ready time is not reused by triage at all.
3. **The two scopes stay separate.** The polled board reads the recent items only. Deriving it
   from the whole board was tried: it computes once instead of twice, but every poll then pays
   for the whole history, and it was slower than reading the recent rows alone.
4. **A poll does not wait for a page that computes itself.** It goes out with the placements of
   the last run and starts the next one. Only after a change made in the Console, or before the
   first run has finished, does it wait, at most `MENU_PATIENCE_SECONDS`. The first version
   waited on every poll. The placements expire every ten seconds, so nearly every poll paid for
   it: 336 of 568 ms (#2579).
5. **Heavy, rarely changing parts have their own signature.** A client that sends
   `pages=<pages_sig>` gets the pages without the placements it holds.
6. **The home view loads recent items first.** A board that lists threads asks for the finished
   ones after it is drawn.

## Alternatives

- **SQLite triggers and a change log.** They would also skip reading unchanged tables. Reading
  raw rows is a small part of the cost, and triggers add schema that every writer pays for.
- **A separate Console process.** It would isolate the GIL but not remove the work, and the
  Console reads live state (running turns, slots) from the relay process.
- **Keeping the last board in the browser.** The first paint would be instant, but API answers
  are `no-store` on purpose, and this would put titles and notes on the device's disk.

## Consequences

- The kept items cost memory: a few copies of the board, bounded by its size.
- Shared dicts are read-only by convention. `tests/test_console_board_reads.py` compares a board
  that reuses the last one with one built from nothing, over random writes.
