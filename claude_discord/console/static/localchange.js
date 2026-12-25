// A field change shows on the screen the moment it is made and is put back if the server
// refuses it (#2441). What the server last said about the item is kept apart from the changes
// still on their way, so a poll that answers in between can neither undo a change nor become
// the state a refused change returns to. Used by patch() and refresh() in app.js.
"use strict";

window.ConsoleLocal = (() => {
  // Fields whose effect the page can show by itself. Others (parent_id) wait for the server.
  const FIELDS = ["title", "priority", "due_at", "project", "tags", "snoozed_until", "readiness", "place"];
  const open = new Map(); // item id -> { server, changes, heard: a board answer named it }

  function apply(item, changes) {
    const next = { ...item };
    for (const key of FIELDS) if (key in changes) next[key] = changes[key];
    if ("priority" in changes) next.priority_by = null;
    if ("readiness" in changes) next.readiness_by = changes.readiness ? "you" : null;
    if ("due_at" in changes) {
      next.due_by = null;
      next.overdue = Boolean(changes.due_at) && new Date(changes.due_at).getTime() < Date.now();
    }
    if ("pinned" in changes) next.pinned_at = changes.pinned ? new Date().toISOString() : null;
    return next;
  }
  const local = (entry) => entry.changes.reduce(apply, entry.server);

  function put(id, item) {
    state.items = state.items.map((i) => (i.id === id ? item : i));
    if (state.byId.has(id)) state.byId.set(id, item);
    render();
  }

  /** Show *changes* now. The caller ends it with undo(), or with saved(refresh). */
  function show(id, changes) {
    const item = state.byId.get(id);
    if (!item) return { undo() {}, saved: (refresh) => refresh() };
    const entry = open.get(id) || { server: item, changes: [], heard: false };
    open.set(id, entry);
    entry.changes.push(changes);
    put(id, local(entry));
    const drop = () => {
      entry.changes = entry.changes.filter((c) => c !== changes);
      if (!entry.changes.length) open.delete(id);
      if (state.byId.has(id)) put(id, local(entry));
    };
    return {
      undo: drop,
      /** Saved: the refresh normally brings it. If it brought nothing, the change stands all the same. */
      async saved(refresh) {
        entry.heard = false;
        await refresh();
        if (!entry.heard) entry.server = apply(entry.server, changes);
        drop();
      },
    };
  }

  /** The list as the server last sent it: the base a delta applies to. */
  const serverItems = (items) => items.map((i) => open.get(i.id)?.server || i);

  /** A board answer: remember what it says, keep showing the changes still on their way. */
  function receive(items) {
    return items.map((item) => {
      const entry = open.get(item.id);
      if (!entry) return item;
      if (item !== entry.server) { entry.server = item; entry.heard = true; }
      return local(entry);
    });
  }

  return { show, serverItems, receive };
})();
