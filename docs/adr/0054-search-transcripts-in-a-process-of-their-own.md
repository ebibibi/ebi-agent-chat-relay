# ADR-0054: Search transcripts in a process of their own

- Status: accepted
- Date: 2026-12-27
- Issue: #2586

## Context

A body search (`/api/search?body=1`, the Console's message search, `/search`) ran `grep` over
every transcript and then parsed the matching files in a thread of the relay. The thread kept the
event loop free on paper only: Python runs one thread at a time, and going through hundreds of
megabytes of JSON lines is Python work. Agents look things up in bursts. With three or more
searches at once, the board took up to 61 seconds.

## Decision

1. **One process per search.** `claude_code_core/transcript_scan.py` is started as a script, gets
   the request on its standard input and answers with the hits. It imports only the standard
   library and runs at low priority. A caller that gives up takes it down with its `grep`s.
2. **Newest first, in batches.** `grep` reads 250 files at a time, three batches side by side, and
   the search ends once it has enough hits. A common word no longer reads the whole history.
3. **Three searches at a time.** The others wait their turn.

Measured on 13,400 transcripts (8.8 GB), slowest board answer while twelve searches run:
15.7 s before, 0.41 s after. The twelve searches took 29.9 s before and 11.6 s after.

## Alternatives

- **A full-text index.** Faster for rare words, but it is a second copy of every conversation that
  has to be kept current, protected and deleted with the original. Worth another look if a search
  that reads everything becomes too slow.
- **Only limiting the number of searches.** One search with a word that is common in tool output
  still holds up the board for seconds.

## Consequences

- A word that occurs nowhere still reads every transcript, now without holding up the relay.
- When many searches arrive at once, the later ones wait. The Console's own search gives up on
  transcripts after 15 seconds, waiting included, and says that its results are partial.
