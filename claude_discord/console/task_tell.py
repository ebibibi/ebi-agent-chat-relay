"""What the agent is told when a person says in a line what should become of a task.

"🤖 Tell the AI" on a task in the Focus view reuses ``POST /workspace/note/ask``
(:mod:`note_ask`): the note is the file the task is written in and ``about`` its line. With
``"task": true`` the route adds this block, because the words are an instruction about one
task given from a list, where nobody is looking at the note.
"""

from __future__ import annotations

_BRIEF = """\
[TASK CONTEXT]
The person did not open the note. They read {subject} in the Console's task list, which is
built from the notes, and said what should become of it. Do that in the notes: reword, move,
merge, re-date, hand over or remove the task, or correct the project's status. Follow the
Workspace's own instructions for how its notes are kept, and record the change where they say.
- Not theirs to do: take it off their open tasks. Do not mark it done, because they did not
  do it. When the project still depends on it, keep it as waiting for whoever does it.
- Remove or drop: delete the open task and record why. Leave no second open line, in this
  note or a related one, that would bring the same task back to the list.
- A question or a wish to talk it over: answer, and change nothing until they decide.
- If the words could mean different things and a wrong guess loses information, ask one short
  question first.
Their words allow what they name. They do not allow sending, publishing, paying or changing
anything outside the notes unless they say so.
Your last message is shown to them in the list: say in one or two sentences what you changed."""


def task_brief(has_line: bool) -> str:
    """The block added to the note brief; without a line, the project itself is the subject."""
    subject = "the quoted task" if has_line else "this project, which has no next action,"
    return _BRIEF.format(subject=subject)


def task_name(path: str) -> str:
    """The project or context a task note belongs to: its file name is the same everywhere."""
    parts = path.split("/")
    return (parts[-2] if len(parts) > 1 else parts[-1].removesuffix(".md"))[:40]
