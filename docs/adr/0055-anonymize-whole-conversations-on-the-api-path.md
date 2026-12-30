# ADR-0055: Anonymize whole conversations on the API path

- Status: accepted
- Date: 2026-12-27
- Issue: #2592 (also #2585)

## Context

The anonymization gateway replaces names in the message a person writes. An agent then reads files
and runs commands, and sends what it finds to the model itself. For a customer's documents that is
nearly all of the text. The rule from the first version stays: a table replaces, a model only
finds, because only a table can be undone.

## Decision

1. **A relay per launch, on the loopback interface.** `ANTHROPIC_BASE_URL` points Claude Code at it.
   The login stays the CLI's own; the relay passes the header on and stores nothing. Its address
   holds a random token, and only the two inference endpoints are forwarded.
2. **Unknown means text.** Requests are walked by position. Only what is known to be protocol is
   left alone, so a field a later CLI adds is anonymized, and a block that cannot be read is
   withheld or refused.
3. **What was sent is sent again unchanged.** The table only grows, so a text is remembered as a
   keyed digest and the number of entries the table had. Resending the same bytes keeps the prompt
   cache and the signed reasoning valid. A name found later therefore stays in earlier text of the
   same conversation; it had already left. This is counted and documented.
4. **The model's own words go back as it wrote them.** They came from the provider, so they need no
   inspection, and re-rendering them could differ.
5. **Detection on the CPU, in a process of its own.** Two small models find different things and
   are used together, next to a dictionary per customer and patterns for fixed forms. The packages
   are large, so they are an optional installation with its own interpreter. The relay's process
   gains no dependency. A second stage (Ollama or the OpenAI API) can be added.
6. **Read once.** The CLI's own instructions are about 110 pieces of text and take over a minute.
   Pieces are cut by content, and a keyed digest remembers the ones already read. The digest
   depends on the models and on the code and word lists that judge their reports.
7. **Fail closed, and look for ways around.** A refused request is an error the CLI does not retry.
   Settings that beat ours refuse the launch. Tools that reach the network without the relay are
   off. Output without a request through the relay stops the CLI.
8. **Backends that are not covered refuse.** The switch is on every runner, so setting it on the
   wrong one stops the turn instead of being ignored.

9. **An entry is a name, not the phrase it was reported in.** Detectors report `諸星さんのメールアドレス`.
   As an entry that hides who is asked about, and leaves the name readable in the next sentence.
   Only titles, particles and listed ordinary words are cut off, and nothing is cut where a
   particle could be a syllable of the name.
10. **Relations a reader sees are kept, others are not invented.** A full name is written as two
   aliases. A login and a Japanese name with the same reading share a number (`-altN`) if there is
   exactly one candidate. The reading comes from the dictionary the Japanese model needs anyway.
11. **Japanese lines are read a second time, each alone.** What the model finds in a line depends on
   the lines and line numbers around it, so a name was hidden in one request and sent in another.
   This takes about a fifth more time.

## Alternatives

- **Replace names in the files first and work on a copy.** Commands and paths then no longer match
  the computer, and results have to be copied back.
- **Hooks of the CLI.** They see tool results, but not the system prompt, attached files or
  resumed history, and a hook that fails to load fails open.
- **Let the relay choose a new alias table for old text** when a name is found later. It hides
  nothing that has not left already, costs the prompt cache, and the API rejects signed reasoning
  whose context changed.
- **Quantized or batched detection.** int8 was not faster on the test computer and gave other
  results on 21 of 32 pieces. Batches gave the same results at the same speed.
- **Codex now.** Its endpoint can be replaced with a ChatGPT login (codex-cli 0.180.0), but its
  request format, program-text tool calls and metadata headers need a codec of their own. Added
  later: see [ADR-0058](0058-anonymize-codex-with-its-chatgpt-sign-in.md).

- **One alias for a person** in all spellings. It would merge people who share a family name, and an
  alias has to give back the exact text it replaced.

## Consequences

- The Anthropic documentation advises gateways against changing request bodies. A CLI update can
  break this. `tests/test_anonymize_session.py` runs the installed CLI against a scripted model
  without an account; it is skipped where no CLI is installed, as on the CI runners, so it has to
  run on a computer that has one.
- The detector misses names. The dictionary is part of the feature, not a refinement.
- Images, PDF files, web tools and MCP servers are not available in an anonymized conversation.
