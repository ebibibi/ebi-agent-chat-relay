# Anonymization gateway

Replace the parts of a message that identify *your* organisation, send the rest
to the strongest external model you can reach, and put the real names back in
the answer.

There are two modes. The **message gateway** described first covers the text of a message, and
`/ask` uses it. [**Whole conversations**](#anonymizing-a-whole-conversation) covers everything
Claude Code or [Codex](#codex) sends: files it reads, output of commands, tool arguments. Both are
off by default.

The intent is narrow and worth stating plainly: the safe model your company
provides is often not good enough, and the model people actually want to use
becomes a policy violation the moment internal information is pasted into it.
The result is that it gets used anyway, unreported. This feature exists to make
the safe path the default path — not to claim the problem is solved.

## What it does

```
Discord message
   │
   ▼
[1] rule-based replacement ── deterministic, reversible, no model involved
   │
   ▼
[2] local model inspection ── looks for proper nouns the rules missed
   │                          (never rewrites; only reports)
   ▼
[3] policy decision ──────── block / warn / off
   │
   ▼
   claude / codex CLI ──────► external API
   │
   ▼
[4] restore aliases in the answer, then show it to the user
```

Everything except step 3's outbound call happens on your machine. The mapping
table — the only thing that can undo the replacement — never leaves it.

## Why the rules replace and the model only inspects

Handing the replacement itself to a model is the obvious design and the wrong
one:

- **It is not deterministic.** The same hostname becomes a different alias on
  each run, so the answer can no longer be mapped back.
- **It summarises.** Detail disappears — and detail is the reason you asked an
  AI in the first place.

A rule table replaces the same string the same way forever, which is what makes
restoration possible. The local model is good at something else: noticing a
proper noun nobody wrote a rule for. So it reports, and a human decides.

## Turning it on

The feature is off until a rules file exists. Create one at
`~/.ccdb/anonymize-rules.json` (see
[`examples/anonymize-rules.example.json`](../examples/anonymize-rules.example.json)):

```json
{
  "terms": [
    { "value": "Contoso Japan", "category": "org" },
    { "value": "Contoso", "category": "org" },
    { "value": "Taro Yamada", "category": "person" }
  ],
  "patterns": [
    { "regex": "srv-[a-z0-9\\-]+", "category": "host" },
    { "regex": "[a-z0-9\\-]+\\.onmicrosoft\\.com", "category": "domain" }
  ],
  "builtins": ["email", "ipv4"]
}
```

- `terms` — literal strings, matched case-insensitively. Longer terms win, so
  `Contoso Japan` is replaced as a unit rather than as `org-001 Japan`.
- `patterns` — regular expressions, for naming conventions.
- `builtins` — `email` and `ipv4` are enabled by default; pass `[]` to disable.

Categories decide the shape of the alias, so the external model still sees "a
hostname" or "an address" and can reason structurally:

| category | alias |
|---|---|
| `org`, `person`, `host`, `project`, `term` | `org-001`, `person-002`, … |
| `domain` | `example-001.invalid` |
| `email` | `person-001@example.invalid` |
| `ipv4` | `203.0.113.1` (RFC 5737 documentation range) |

Then restart the bot, or just save the file — the rules are re-read when the
file's mtime changes.

## The local inspector

Any Ollama-compatible endpoint works. A small model is enough; the task is
"does this still contain a proper noun", not reasoning.

```bash
CCDB_ANONYMIZE_INSPECTOR_URL=http://127.0.0.1:11434
CCDB_ANONYMIZE_INSPECTOR_MODEL=qwen3:4b
```

All of the text is inspected, in overlapping pieces if it is long. When the
inspector skips a piece, answers with something that is not a list of suspects,
or may not have read everything, the inspection counts as unavailable, and
`block` and `adopt` send nothing.

Suspects it reports are filtered twice before a human sees them: anything that
does not appear in the text is dropped (hallucination; a different spelling of
something that does appear is kept), and anything
that turns out to be one of our own aliases is dropped too. That second filter
is not paranoia — a local model does report `person-001@example.invalid` as a
real address even when the prompt tells it not to, and under the block policy
that false positive stops a message that was already safe.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `CCDB_ANONYMIZE` | `1` | Set to `0` to disable even with a rules file present |
| `CCDB_ANONYMIZE_RULES` | `~/.ccdb/anonymize-rules.json` | Rules file; its absence disables the feature |
| `CCDB_ANONYMIZE_MAPPING` | next to the rules file | The mapping table. **Back this up, never share it** |
| `CCDB_ANONYMIZE_SCOPE` | `escalation` | `escalation` (only `/ask`) or `all` (every backend too) |
| `CCDB_ANONYMIZE_POLICY` | `block` | `block` / `adopt` / `warn` / `off` |
| `CCDB_ANONYMIZE_INSPECTOR_URL` | `http://127.0.0.1:11434` | Ollama-compatible endpoint |
| `CCDB_ANONYMIZE_INSPECTOR_MODEL` | `qwen3:4b` | Inspection model |
| `CCDB_ANONYMIZE_INSPECTOR_TIMEOUT` | `30` | Seconds |
| `CCDB_ANONYMIZE_AUDIT` | next to the rules file | JSONL audit trail |
| `CCDB_ANONYMIZE_AUDIT_ENABLED` | `1` | Set to `0` to write no audit trail |
| `CCDB_ANONYMIZE_AUDIT_TEXT` | `1` | Set to `0` to log metadata without the sent text |
| `CCDB_ASK_ANSWERABILITY` | `1` | Set to `0` to send `/ask` questions without judging whether anonymization left them answerable |

### Scope

By default the gateway sits on **the escalation hop only** — `/ask`. The agent
itself is expected to run on a model you control (see
[the local backend](local-backend.md)), and anonymizing that traffic buys
nothing while making the local model reason about `host-001` instead of the
real name. Worse, with the fail-closed default it would stop every thread
whenever the local inspector is unreachable.

Set `CCDB_ANONYMIZE_SCOPE=all` to wrap every backend as well. That is the right
setting when your agent still runs against a vendor by default — but be aware
of what it does *not* cover: the CLI reads local files and sends them itself.
See "What it does not protect".

Policies:

- **`block`** (default) — nothing is sent while the inspector reports a
  leftover, and nothing is sent when the inspector cannot be reached. Fail
  closed: an inspector that is down must not silently become "no inspection".
- **`adopt`** — mint an alias for each reported leftover, replace it, and send.
  The term is written to the mapping table, so from then on it is replaced by
  the table like any rule term — one detection is permanent, and the model is
  not asked about it again. Still fail-closed on an unreachable inspector: it
  can only adopt what was actually reported.
- **`warn`** — send anyway, but say so in the thread and in the audit log.
- **`off`** — skip inspection entirely. Rule-based replacement still runs.

### Why `adopt` does not break the "no model chooses aliases" rule

The model still only *reports*. The mapping table mints the alias and performs
every substitution, exactly as for a rule term, so the answer restores. What
changes is the consequence of a hit: `block` demands the operator edit the
rules file before anything can be sent, which in practice means a new customer
name stops the command until someone maintains a list by hand. `adopt` closes
that loop automatically while keeping the same determinism.

The category an inspector invents (`organization_name`) is normalized onto
the known ones (`org`) before the alias is minted, so an adopted term does
not get replaced by something longer than the name it hides.

The trade-off worth knowing: a false positive is replaced too. An over-eager
inspector that calls `Azure` an organisation will alias it, and the external
model then answers about `org-004`. The sent text is shown in the reply
(`show_sent`), which is where that shows up.

A malformed rules file raises instead of disabling the feature. Sending real
names because of a missing comma is the exact failure this exists to prevent.

### When replacement succeeds and the question dies

Hiding the subject of a question leaves nothing to answer: "the pros and cons of
`org-002`" is correctly anonymized and unanswerable. `/ask` therefore asks a
local model one more thing before spending the external call — *does answering
need the hidden identity?* — and withholds the question if it does. That check
fails **open**, the opposite of the inspector above, because its worst case is a
wasted call rather than a leak. See [escalation](escalation.md).

## What it does not protect

Say this part out loud to anyone who asks:

- **Only the message text is anonymized.** Claude Code and Codex read files and
  run commands on your machine, and what they read goes to the API directly.
  This gateway sits on the chat path, not on the API path. For Claude Code,
  [anonymize the whole conversation](#anonymizing-a-whole-conversation) instead.
- **Replacement misses are possible.** That is why the inspector and the block
  policy exist, and why neither is a guarantee.
- **The body still goes out.** Identifiers are removed; the sentences are not.
  If the text itself is the secret, this is the wrong tool.
- **It cannot stop copy-paste.** Someone pasting into a personal AI account in
  a browser is outside this path entirely.

What you get is not "safe". It is *describable*: you can say exactly what was
sent, and show the log.

## Files it owns

| File | Contents | Sensitivity |
|---|---|---|
| `anonymize-rules.json` | What to replace | Names your organisation — keep it internal |
| `anonymize-mapping.json` | alias ⇄ real name | **Highest.** Losing it makes old answers unreadable; leaking it undoes the anonymization |
| `anonymize-audit.jsonl` | What was sent, when, by which thread | Contains anonymized text only |

The mapping table and audit log are created with `0600` permissions.

# Anonymizing a whole conversation

Here the replacement happens on the API path. A relay on your computer stands between Claude Code
and its model endpoint and rewrites every request, so file contents, command output, tool
arguments and the system prompt leave with aliases. Answers are restored before Claude Code sees
them: it edits your files, runs your commands and shows its text with the real names.

```
Claude Code ──► relay on 127.0.0.1 ──► detector on your CPU ──► alias table ──► model endpoint
   ▲                                                                                  │
   └───────────────── real names put back ◄───────────────────────────────────────────┘
```

A detector only points at names. The table replaces them, as in the message gateway, so every
replacement can be undone exactly.

The relay answers only requests that carry a secret made for that one launch. The CLI gets it in
its environment, not in its arguments, which other users of the computer can read.

## Setting it up

The default installer needs Python's `venv` and `ensurepip` modules. On Debian or Ubuntu,
install the `venv` package matching the Python version that runs `ccdb`. For example, with
Python 3.12, run `sudo apt install python3.12-venv`. If environment creation failed, rerun
`ccdb anonymize install` after installing the package. The installer prepares the environment
before downloading any models.

```bash
ccdb anonymize install   # packages and models, about 3 GB; asks for nothing else
ccdb anonymize status    # can it run here, and if not, why
```

If `status` or the Console reports an incomplete detector installation, rerun
`ccdb anonymize install`. The check looks for key packages and the Japanese dictionary in
the managed environment without loading the models. If you set `CCDB_ANONYMIZE_DETECTOR_PYTHON`,
you are responsible for the packages in that interpreter.

The detector is optional. It gets an interpreter of its own under `~/.ccdb/anonymize/detector`,
and every package and model file is checked against a pinned digest. After the installation it runs
offline. Without it, a conversation with anonymization on is refused and says what is missing.

`ccdb anonymize status` checks the detector and the setup of Claude Code. It does not check the
[sign-in and settings of Codex](#codex); the Console does, and a Codex turn that cannot run
anonymized is refused with the reason.

Whether a conversation is anonymized is a property of its runner:

```python
runner = create_backend(backend="claude", anonymize=True, anonymize_namespace="customer-a")
```

`anonymize_namespace` selects the alias table. Use one per customer: names and aliases of one
never appear in the other. Without it, every conversation has a table of its own.

## What the model can still tell

An alias stands for the name alone. Titles, particles, legal forms, file extensions and the ordinary
words around a name stay readable, and the same name has the same alias in every sentence:

| Written | Sent |
|---|---|
| `諸星 あかり` / `諸星さん` / `諸星あかり` | `person-003 person-004` / `person-003さん` / `person-003person-004` |
| `a.morohoshi@sakuraba-logi.example` | `person-003-alt2@example.invalid` |
| `桜庭ロジ向けの報告書 report.md` | `org-002向けの報告書 report.md` |
| `sbrfile03` | `host-001` |

- If the table already knows `諸星` as `person-003`, it sends `決裁は諸星さん` as
  `決裁はperson-003さん` even when the detector includes `決裁は` in the name.
  If both `はすみ` and `すみ` are known, the `は` in `決裁はすみ` could belong to the
  name, so the whole finding stays hidden.
- **When the family and given names are known separately**, each has its own alias. People of one
  family share the first and differ in the second.
- If a Japanese full name first gets a single person alias, adding a space can keep its number.
  For example, `諸星あかり`, `諸星 あかり` and `諸星　あかり` can appear as `person-001`,
  `person-001-alt2` and `person-001-alt3`. The suffix restores the original spacing. In a text where
  the family or given name also stands on its own (`諸星さん`), the full name is written with two
  aliases instead, so that the shared name stays visible.
- When the detector reports a Japanese full name with a one-character family or given name,
  one alias hides both parts. Restoring the alias preserves the space, whether half-width
  (`林 太郎`) or full-width (`林　太郎`).
- **`-altN` also links spellings of a family name**: a login, a mail address or Latin letters
  next to Japanese. A reader would see that `morohoshi` is 諸星; the alias says no more than that. The
  model is told so, and to ask when several people have the name.
- **Nobody is merged by a guess.** `a-sato` and `k-sato` get two numbers. So do 斎藤 and 斉藤, which are
  read alike. When it is not clear whose name a login has, there is no `-alt`.

Limits:

- With only one 佐藤 known, a login `k-sato` is shown as the same family name even if it belongs to a
  佐藤 nobody has mentioned. The initial is not visible to the model.
- The relation is found when a name first gets its alias. A login that a conversation has already
  sent keeps the alias it had. Unusual readings, logins without a separator (`ksato`) and logins from
  a given name are not related at all.
- When a name that was found overlaps the edge of a mail address, the whole stretch gets one address
  alias. If `Contact sakura` was reported, `Contact sakura@tidepool.example` is sent as a single alias
  such as `person-002@example.invalid`. No part of it stays readable, but the model does not see the
  extra word either. Restoring the alias brings back the full original text.
- A family name of one character is hidden together with its title (`林さん`), because the character
  alone is part of many words. It is not related to the full name.
- A Japanese full name whose family or given name has one character (`林 太郎`, `佐藤 翔`) gets a new
  number when only its spacing changes, so the model may take one person for two.
- When a full name was sent under a single alias and the family name first appears alone in a later
  message, that message does not show that the two belong together. The link shows once both stand in
  one text.
- Short forms of a company (`桜庭ロジ`, `桜庭ロジスティクス`) are different organizations to the model.
- A name made of a particle and an ordinary word, such as a shop called `まちの電話`, may be hidden
  only in part (`org-001の電話`). Put such names into the dictionary.

## Give it a dictionary

The detector does not find every name. On 28 fictional documents (logs, code, mail, tickets) it
and the fixed patterns hid 77 of 79 names. It missed a company and a project code name that are
ordinary words. Add people and organizations in the
[Console on this computer](anonymize-contexts.md#check-the-outgoing-text-and-add-a-name), or write the
names you know into a rules file, in the [format above](#turning-it-on):

- `~/.ccdb/anonymize/namespaces/<name>-<digest>/rules.json` for one namespace. The folder appears
  with the first conversation, or when you add a name in the Console, which writes to this file.
- `CCDB_ANONYMIZE_RULES` (`~/.ccdb/anonymize-rules.json`) for all of them. This file also turns on
  the message gateway for `/ask`.

What the rules name is always replaced, even a word the detector would leave alone. If a literal
name from `terms` is still in the finished request, the request is
[stopped](#when-something-fails-nothing-is-sent).

Also found by form, without the detector: mail and IPv4 addresses, `*.onmicrosoft.com` and
SharePoint tenants, Azure resource endpoints, names in `「」` after words such as 基盤 or システム, internal zones such as `.local`, UNC servers, the
user in a home path, host names made of a role and a number (`tk-web-02`), Japanese phone numbers.

### A second opinion

A larger model of your own can read everything the detector reads and add what it missed:

| Variable | Meaning |
|---|---|
| `CCDB_ANONYMIZE_REVIEWER_URL` | `http://127.0.0.1:11434` for Ollama, or an OpenAI-compatible URL that ends in `/v1` |
| `CCDB_ANONYMIZE_REVIEWER_MODEL` | Its name |
| `CCDB_ANONYMIZE_REVIEWER_API` | `ollama` (default) or `openai` |
| `CCDB_ANONYMIZE_REVIEWER_KEY` | Sent as a bearer token to an `openai` server. Not visible to the agent |

**This server receives the text with the real names.** Point it only at a computer you trust with
them, and use HTTPS outside your own network. When it does not answer, nothing is sent.

## When something fails, nothing is sent

There is no path from the relay to the endpoint that skips the replacement. The turn ends with the
reason when the detector is missing, crashes or does not answer; when a request has a form the
relay does not know; when a literal dictionary name is still in the request after the replacement,
for example in replayed history; and when the relay itself stops, which also stops Claude Code. A model answer
that appears before any request passed the relay means Claude Code found another way: it is
stopped, and the message says that names may have been sent.

## What it does not protect

- **Names nobody recognised.** Neither the detector nor a dictionary is complete. Misspelled
  names, names cut in two, and names inside encoded data are typical misses.
- **Text already sent.** A name that is found only later stays as it was in what this conversation
  already sent: it has left, and changing it would break the provider's prompt cache and the
  model's signed reasoning. New text and new conversations use the full table. The audit entry
  counts these as `leftovers`. The number is not a number of leaked names: ordinary words the
  detector reported by mistake are in the table too and are counted. It does mean that a real name
  can have been among them. A literal name you add to the dictionary is the exception:
  a request that would repeat it is stopped, so continue in a new conversation.
- **What the agent does itself.** A command such as `curl`, `git push` or `gh` talks to the network
  with real names. The relay sees requests to the model, not other traffic.
- **The meaning.** Names are replaced, the sentences are not. A rare incident or a role that only
  one person holds can still identify someone.
- **Account data of the request.** Your credentials and the account and session identifiers Claude
  Code adds go to the provider as always.
- **Your own disk.** Claude Code keeps its transcripts, and the relay its alias tables, with real
  names.

## What is switched off or refused

| What | While anonymization is on |
|---|---|
| Web search, web fetch, artifacts, remote triggers, feedback | Not offered to the agent |
| MCP servers, connectors | Not loaded |
| Images and PDF files | Refused in a message. Read by the agent: the model gets a note instead |
| Reasoning from before anonymization was on | Left out of the request |
| Tools that run at the provider | The request is refused |
| pi, Antigravity, AG-UI and local backends | The turn is refused |
| Container, `bwrap`, `native` and `ssh` execution, `CCDB_AGENT_USER` | The turn is refused |
| Bedrock, Vertex, Foundry | The turn is refused |
| Endpoint, proxy or telemetry set by managed or project settings | The turn is refused |

An endpoint in your own `~/.claude/settings.json` or in `ANTHROPIC_BASE_URL` is used, behind the
relay, if it is reached over HTTPS or on this computer.

### Codex

Codex works with its ordinary ChatGPT sign-in (`codex login`). No API key is needed and nothing is
billed separately: it uses your plan like any other Codex turn. The relay passes the sign-in of the
CLI on to `chatgpt.com` and does not store it. Text conversations on the default connection are
covered, in the host execution environment. The turn is refused with an API key sign-in, another
connection, an image in the message, or Codex settings in the project's `.codex/config.toml` or in
`/etc/codex`.

- The relay builds each request from the fields it knows and refuses any other, so a Codex update
  can stop anonymized turns until ccdb follows. Tested with codex-cli 0.180.0.
- Metadata of the turn, such as the working directory and the installation, is left out. The random
  session identifiers stay: without them the provider does not find its prompt cache.
- The model is offered only the tools that run on this computer: programs, commands and patches.
  Subagents, plugins, apps, hooks, web search and Codex memories are off.
- Your own `~/.codex/config.toml` is ignored for these turns. `AGENTS.md` and skills are read, and
  anonymized. Long ones make the first turn slow, because the detector reads them once.
- Turns run with `codex exec`, also when `CCDB_CODEX_TRANSPORT=app-server` is set.
- Codex keeps its history with real names in `CODEX_HOME`, as always. Memories are off so that a
  later conversation without anonymization does not summarise it.

## What it costs

Measured on a 16-thread x86-64 computer without a GPU, 8 threads for the detector:

| | |
|---|---|
| Disk | 3.1 GB: 1.5 GB of packages (PyTorch is more than half), 1.6 GB of models |
| Memory while in use | 2.3 to 3 GB for the detector, once for all conversations. Given back after 15 idle minutes |
| First conversation ever | 1.5 to 2.5 minutes, most of it reading Claude Code's own instructions |
| Start of a later conversation | about 8 seconds to a complete short answer; about 15 seconds more when the detector has to start |
| New text | about 0.7 seconds per 700 characters |
| Four conversations starting together | 18 to 39 seconds each |

What was read once is remembered as a keyed digest, without its text, and is not read again.
Conversations that start together share this too. An update of the CLI changes its instructions, and
those parts are read again.

When the first check of a Claude Code turn takes more than about 10 seconds, the conversation says
that local anonymization is being prepared. That check may also run past the
[idle timeout](runtime-reliability.md), by up to 15 minutes. If it still does not finish, the turn ends
with a message that asks you to retry once other conversations have finished.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `CCDB_ANONYMIZE_STATE_DIR` | `~/.ccdb/anonymize` | Alias tables, digests, detector |
| `CCDB_ANONYMIZE_THREADS` | half the CPU threads, at most 8 | Threads of the detector |
| `CCDB_ANONYMIZE_DETECTOR_IDLE` | `900` | Seconds until an idle detector is stopped; `0` keeps it |
| `CCDB_ANONYMIZE_DETECTOR_PYTHON` | installed one | Another interpreter that has the packages |
| `CCDB_ANONYMIZE_MODELS_DIR` | installed ones | Another folder with the models |

Each launch adds one line of counts to the audit log (`CCDB_ANONYMIZE_AUDIT`). It holds no text.

## Files

| Under `~/.ccdb/anonymize` | Contents | Sensitivity |
|---|---|---|
| `namespaces/*/names.json` | alias ⇄ real name | **Highest.** Without it, aliases cannot be read any more |
| `namespaces/*/rules.json` | Your dictionary | Real names |
| `namespaces/*/conversations/` | Which text was sent with which state of the table, as digests, and the model's own wording with aliases | No real names |
| `*-chunks.txt`, `digest.key` | Digests of text already read, and their key | No text |

All of them are created with `0600` permissions.

## Licences

Nothing of the detector is part of this package; `ccdb anonymize install` downloads it.

| | Licence stated by the publisher |
|---|---|
| [`fastino/gliner2-privacy-filter-PII-multi`](https://huggingface.co/fastino/gliner2-privacy-filter-PII-multi) | Apache-2.0. The model card does not name a base model |
| [`japan-opendata/ja-pii-ner-v1`](https://huggingface.co/japan-opendata/ja-pii-ner-v1) | Apache-2.0. Based on `tohoku-nlp/bert-base-japanese-v3` (Apache-2.0); training data `nvidia/Nemotron-PII-Japan` (CC BY 4.0) |
| gliner2, transformers | Apache-2.0 |
| PyTorch (CPU build) | BSD-3-Clause, with third-party parts under their own licences |
| fugashi, unidic-lite | MIT, with parts of MeCab and UniDic under BSD |

The other packages are listed with their versions in
[`claude_code_core/privacy/requirements`](../claude_code_core/privacy/requirements/detector-wheels.txt).
