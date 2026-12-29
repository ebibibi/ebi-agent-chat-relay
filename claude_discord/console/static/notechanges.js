// What an update changed in the note on screen: which lines are new, and where an old line
// went. notes.js marks those parts when the open note is redrawn after somebody wrote it.
// Pure functions; loaded after noteedit.js, whose line diff it uses.
"use strict";

window.ConsoleNoteChanges = (() => {
  // Past this many compared line pairs the whole differing part counts as changed.
  const LIMIT = 4_000_000;

  /** {lines, map}: *lines* are the 1-based lines of *after* that are new or follow a removal;
   *  *map(line)* is where a line of *before* is now. */
  function track(before, after) {
    const a = before.split("\n"), b = after.split("\n");
    // An update touches a few lines of a long note: compare only the part that differs.
    let head = 0;
    while (head < a.length && head < b.length && a[head] === b[head]) head += 1;
    let tail = 0;
    while (tail < a.length - head && tail < b.length - head
      && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail += 1;
    const midA = a.slice(head, a.length - tail), midB = b.slice(head, b.length - tail);
    const lines = new Set();
    const moved = new Map();
    let i = head + 1, j = head + 1; // the next line of each side
    if (midA.length && midB.length && midA.length * midB.length <= LIMIT) {
      let pending = []; // removed lines waiting for what replaced them
      for (const [kind] of window.ConsoleNoteEdit.diff(midA.join("\n"), midB.join("\n"))) {
        if (kind === "-") { moved.set(i, j); pending.push(i); i += 1; }
        else if (kind === "+") {
          lines.add(j);
          if (pending.length) moved.set(pending.shift(), j);
          j += 1;
        } else {
          if (pending.length) lines.add(j);
          pending = [];
          moved.set(i, j); i += 1; j += 1;
        }
      }
      if (pending.length) lines.add(Math.min(j, b.length));
    } else {
      midB.forEach((_, n) => lines.add(head + 1 + n));
      midA.forEach((_, n) => moved.set(head + 1 + n, head + 1 + Math.min(n, Math.max(0, midB.length - 1))));
      if (midA.length && !midB.length) lines.add(Math.min(head + 1, b.length));
    }
    const shift = b.length - a.length;
    const map = (line) => {
      if (line <= head) return line;
      if (line > a.length - tail) return line + shift;
      return Math.min(moved.get(line) ?? line, b.length);
    };
    return { lines: before === after ? [] : [...lines].sort((x, y) => x - y), map };
  }

  /** The innermost rendered block holding source line *line* (blocks carry data-line). */
  function blockAt(body, line) {
    let best = null;
    for (const el of body.querySelectorAll("[data-line]")) {
      const at = Number(el.dataset.line);
      if (at <= line && (!best || at >= Number(best.dataset.line))) best = el;
    }
    return best;
  }

  return { track, blockAt };
})();
