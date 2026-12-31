# Anonymize by context

Choose once that a customer's conversations are anonymized; every conversation started there then
is, without anything to remember. What anonymizing does, and what it needs, is in
[anonymization.md](anonymization.md). Why it works this way is in
[ADR-0056](adr/0056-turn-anonymization-on-per-context.md).

It is off until you turn something on.

## Turn it on

- **For a context or project**: open **🗂️ Ebi Workspace**, pick the entry, and choose **On**,
  **Off** or **Inherit** beside 🛡️. A project follows its context unless you choose. Entries that
  are on carry 🛡️ in the list.
- **For everything**: choose the default for *Conversations without a setting* in the 🛡️ window.
  This also works without Ebi Workspace.
- **For one conversation**: choose it before you send (**Change** in the line above the capture
  box) or later with 🛡️ in the conversation's header. `/anonymize on` and `/anonymize off` do the
  same in Discord, Teams and the Console.
- **For a scheduled task**: send `"anonymize": true` with `POST /api/tasks`. A task that an agent
  registers from an anonymized conversation, or that continues one, is anonymized
  [without it](guide/automation.md#anonymizing-a-task).

## Check the outgoing text and add a name

On the computer running the Console, open it directly on localhost and sign in.
In an anonymized conversation, open the shield and choose **Latest sent body**.
This shows the latest request body accepted by the model endpoint, including instructions
and tool data. Keep the screen private. Detectors can miss names. The process keeps up to
eight such bodies in memory for ten minutes each, up to 4 MiB per body. Closing the view
clears the displayed text. Restarting clears the records. Forwarded requests are rejected.

In the Workspace entry for a context or project, open **Local dictionary for this location**.
Choose Person or Organization and add the exact name. The next launch reads the updated
dictionary for that location. If a registered name still appears in a request, including
replayed history, the relay stops it before sending. Try a fresh conversation and check
the dictionary for short or common words that could also occur in tool data.

## See what applies

- **Before you send**, the line above the capture box says on or off and why. While nothing is on
  anywhere, there is only a small 🛡️ button.
- **In a conversation**, the header says the same. On a phone it has a line of its own.
- **In lists**, 🛡️ marks the conversations that are on.

| Reason shown | Meaning |
|---|---|
| set on "Acme" | You chose it for that context or project |
| seems to belong to "Acme" | The working folder points to an entry that is on |
| context not known yet, to be safe | Some context is on and this one is not placed yet |
| its parent is anonymized | A conversation that is on started it |
| it received text from an anonymized conversation | A message or report came from one |
| continues an anonymized session | It resumes or forks one |
| set on the scheduled task | The task was created with `anonymize`, or from or into an anonymized conversation |
| chosen for this conversation / global default | As it says |

## Before the context is known

The Console often works out where a conversation belongs only after it starts. While any context
is on, a new conversation without a place is therefore on. Pick its context before sending, or turn
it off for that conversation. To make unplaced conversations follow the global default instead,
change *Before the context is known* in the 🛡️ window.

Conversations that were already under way when you turned on the first context stay as they are.

## What stays on

A conversation that ran anonymized stays on when it moves to another context or when the context is
turned off. Only a person turns it off, for that conversation, after a confirmation: from the next
message on, everything said so far is sent with real names. Its aliases also stay the same.

## When it cannot run

If the conversation's AI is not supported or something is missing, nothing is sent. The Console says
what is wrong and what to do, and keeps your text. It never falls back to a direct connection.

## The relay's own model calls

Titles, triage, working out the context, inbox sorting, checking finished threads, decision clean-up,
goal advice and quick questions follow the same setting. A call that cannot be anonymized is not
made: the conversation keeps its old title, for example. The same happens when checking the text
takes longer than the call may last, which is likely right after the detector is installed; what was
checked is remembered, so a later call gets through. These calls are not made to Codex, whose
[conversations](anonymization.md#codex) are anonymized. While the mode is in use, the thread finder
answers with the plain search. An anonymized Codex conversation cannot be compacted.

## Limits

- **What was sent stays sent.** Turning it on later protects only what follows.
- **It decides about conversations, not files.** An agent in a conversation that is off can still
  open a customer's folder, or read another conversation through the API, if it is told to.
- **Lounge posts and the list of running sessions** leave out the text of anonymized conversations
  for the others. Their working directory is still listed.
- **An unplaced scheduled task** on an unsupported backend is refused while any context is on.
