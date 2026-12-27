# ADR-0056: Turn anonymization on per context, and let only a person turn it off

- Status: accepted
- Date: 2026-12-27
- Issue: #2593

## Context

Anonymization ([docs/anonymization.md](../anonymization.md)) replaces real names on the owner's
machine before text goes to a model. A person who works for several customers needs it for some of
them, all the time, and not for the rest. A switch per conversation is forgotten once, and once is
enough.

Three things make an automatic switch hard:

- Where a conversation belongs is often worked out after it starts, by a model that has then
  already read the text.
- The text moves: to child conversations, to other conversations, to another backend, into a
  resumed session.
- The relay calls models itself, for titles, triage and more, with the same text.

## Decision

1. **A choice per Workspace entry.** A context or project is On, Off or Inherit. The nearest choice
   at or above the entry counts, then a global default, which is Off. Nothing changes for a
   deployment where nobody turns anything on.
2. **A conversation keeps On.** The first anonymized turn settles it. Moving the conversation or
   changing the context does not turn it off; only a person can, for that conversation.
3. **A guess can turn it on, never off.** A place guessed from the working directory or by a model
   counts only if it says On.
4. **Unknown counts as On** for a new conversation while any context is On. The cost of a wrong On
   is a turn with fewer abilities; the cost of a wrong Off is a name that has left. A person can
   change this to the global default. Conversations already under way when the first context is
   turned on are left as they were, and so are children of a conversation known to be Off.
5. **The value travels with the text.** Children, forks, resumed sessions, relayed messages and
   reports to a parent bring On with them. A message from an anonymized conversation turns On even
   a conversation a person had turned off, because the text in it has changed.
6. **The alias table is fixed at the first anonymized turn** (`anonymize_namespace`): the parent's
   or the resumed session's, else the Workspace entry's, else the conversation's own. Another table
   later could not restore the aliases already used. The entry itself names the table and not the
   context that decided, since one context can hold projects of several customers.
7. **It refuses instead of falling back.** When the mode is on and cannot run, nothing starts. The
   Console keeps the text and says why and what to do, before anything is sent.
   A turn that waited in the queue is decided again just before it starts, and the relay context
   that names other conversations is written then, not before the wait.
8. **The relay's own calls follow the same decision.** The caller says which conversation a call is
   about. A call that says nothing is On while the mode is in use anywhere, so a forgotten call
   site fails closed. A test lists every module that starts a program and fails when a new one
   appears.

The decision lives in `claude_discord/anonymize_policy.py`, above all frontends (ADR-0040). The
only file that touches the privacy package is `claude_discord/anonymize_link.py`.

## Alternatives

- **Wait until the place is known.** The place is often worked out from the conversation, so this
  would hold every start for a model call that must itself be anonymized.
- **Unknown counts as Off, with a warning.** The first message is where the name is.
- **Follow the context when a conversation moves.** What was said under the old context is still in
  it, and would be sent again in full on the next turn.
- **A separate settings page.** The choice belongs beside the context and the conversation; the
  defaults are in the same window.

## Consequences

- With one context On, a new conversation nobody placed is On too, also a scheduled one. On a
  backend the relay cannot protect it is refused until a person places it, turns it off or changes
  the setting for unknown places.
- Turning it on later does not take back what was sent. The Console says so.
- An agent in a conversation that is Off can still open files, notes and other conversations by
  itself. The setting decides about conversations, not about what is on the disk.
- While the mode is in use, the thread finder's own agent is not used, since it reads every context
  by itself; the plain search answers.
