# Decision cards: how they are used, and the shape that follows

A decision card is what an agent hands the person when only the person can move the work on:
a question, something to look at, or a task outside the chat (ADR-0024). This note records how
cards are actually answered, what went wrong, and the card format built from that (#1946,
ADR-0046).

## What the cards were used for

Measured on one deployment's stored cards (about 990) and the answers given from the Console:

| Kind | Cards | Typical matter |
|---|---|---|
| `waiting` (question) | ~450 | merge or not, which of 2–3 approaches, go/no-go, "is this already done?" |
| `review` (look at it) | ~270 | publish a draft or article, accept a design, check a screenshot |
| `action` (only you can) | ~270 | sign in / MFA, send a prepared mail, pay, try something on a device |

Of roughly 410 answers matched to their card, **~70% were a button tap** and **~30% were typed**.
The typed answers fall into four groups of about the same size:

1. **A choice plus a condition** — "merge it, but set the price to X", "OK if the thumbnail and the
   paywall are set". The buttons could not carry the condition.
2. **A question back** — "what is this about?", "why is it that old?". The card did not explain
   enough; that is the agent's writing, not the format.
3. **Done, differently** — "already sent", "make a Gmail draft instead", "you send it".
4. **Something else** — a new instruction that replaced the question.

Of the taps, about one in ten was followed by the agent asking again. The pattern was always
one of two:

- the choice needed **a value** the button could not carry ("approve — specify the year",
  "another day", "tried it — write the result");
- the label was **vague** ("OK", "do it"), and what reached the agent did not say what to do.

And before any of that, about **7% of card requests were refused** (400) for their format after
the repairs of #1909 (earlier, 23%). An agent refused once or twice writes its question in prose,
where the person never sees a card.

## The shape that follows

### 1. Every request becomes a card

The relay no longer refuses a request for its content (`claude_discord/decision_accept.py`):

1. normalize shapes agents send by habit — `detail.choices` as an array (#1920), options as
   strings, non-boolean `recommended`, unknown fields (dropped);
2. repair (`decision_repair.py`) — line breaks, slightly long lines, detail copied from the card;
3. check strictly; a request that passes is kept unchanged;
4. otherwise coerce — fill the title from `detail.ask`, the context from `detail.about`, the
   deadline with "no deadline"; cut long lines into the card's budget; add the usual buttons of a
   `review` or `action` card that had none; turn a choice card without choices into a free-text
   card; drop an invalid `if_no_answer`, `due_at` or `unblocks`;
5. and if even that fails (a bug, never an input), build a free-answer card from the thread.

Broken JSON is salvaged (raw line breaks in strings, trailing commas, then the one-line fields
picked out of the text). A bare ❓/👀/📋 on a thread with no open card gets a card built from the
thread's name and the agent's last message. One exception: a bare ❓ while the thread has an
active [wait](waits.md) is skipped (`"status": "skipped"`, no marker, no card), because the wait
resumes the thread and the person has nothing to answer. Every change is returned in `warnings`; the reason
codes go to the log as `decision request coerced`. A fuzz test feeds random JSON and broken
real requests and checks that each one becomes a card the strict check accepts.

`now` and `materials` — what only the agent knows — are optional. A review without anything to
look at is still a card; the Console sends the person to the thread for it.

### 2. Card types

| Type | The person | Use for |
|---|---|---|
| `choice` (default) | taps one of up to 3 buttons | go/no-go, which approach, done / not yet |
| `choice` with `"input"` on an option | taps it, types a value, sends | "another day" (date), "a different amount" (number) |
| `multi` | checks several of up to 8, sends | which articles to publish, which fixes to include |
| `input` | types one value (text, date, time, datetime, number), or taps a suggestion | which year, what name, what price |

Every card also shows a one-line **note** field: whatever is typed there goes with the tap
("merge, but tag it 5.3.1"). **✏️ Another answer** stays for everything else.

### 3. What reaches the agent

A tap sends `choice: {options: [i…], value, comment}` with the reply. The relay looks up the
stored card and writes the message itself:

```
「訪問日をいつにするか」への回答: 別の日
→ 入れた日で返信を下書きして送る
入力: 2027-01-06
ひとこと: 午後なら在宅
```

and adds to the closed-card note (which only the agent sees) that this is the complete
instruction: do exactly that, within that scope, without asking for confirmation again; ask
only about something new, with a new card. The effect line is the agent's own promise from the
card, so "OK" can no longer arrive alone. A label that says nothing on its own ("OK", "はい",
"do it") is replaced by `label：effect` when the card is stored.

A typed answer is passed through as typed: it may be a question back.

One card is carried out by the relay instead: whether to pause a
[scheduled task that keeps failing](schedules.md#a-task-that-keeps-failing). A tap there reaches the
agent only when the person added a note, and the agent is told to act on that note alone.

### 4. The entry point: `ccdb-ask`

Agents no longer hand-write JSON. `claude_discord/ask_cli.py` (standard library only; also the
`ccdb-ask` console script) builds the card from arguments and posts it:

```bash
python3 …/ask_cli.py waiting \
  --title "訪問日をいつにするか" \
  --context "先方から在宅日を聞かれている。返信はあとで直せる。" \
  --option "1/4（月）午前 :: この日で返信を送る" --recommend 1 \
  --option "別の日 :: 入れた日で返信を下書きして送る :: date" \
  --deadline "今週中。決まらなければ返信しない"
```

`--multi`, `--input KIND --suggest …`, `--now`, `--materials-file`, `--key`, `--auth`,
`--ai-minutes`, `--due-at` and `--if-no-answer-after/--scope` cover the rest. The agent guide
prints the absolute path of the script and is about a fifth shorter than before.
