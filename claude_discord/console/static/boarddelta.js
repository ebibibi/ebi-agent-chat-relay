// Rebuilds the board list from the items that changed (console/board_delta.py).
// Loaded before app.js; refresh() calls merge() with the list its request was based on.
window.ConsoleBoardDelta = (() => {
  // The new list, or null when *delta* does not fit *items*: then only a full list will do.
  function merge(items, delta) {
    const moved = new Set(delta.removed);
    for (const entry of delta.changed) moved.add(entry.item.id);
    // Changed items by the item they follow; several in a row chain onto each other.
    const following = new Map();
    for (const entry of delta.changed) {
      if (following.has(entry.after)) return null;
      following.set(entry.after, entry.item);
    }
    const merged = [];
    const addFollowers = (id) => {
      for (let next = following.get(id); next; next = following.get(id)) {
        following.delete(id);
        merged.push(next);
        id = next.id;
      }
    };
    addFollowers(null);
    for (const item of items) {
      if (moved.has(item.id)) continue;
      merged.push(item);
      addFollowers(item.id);
    }
    return following.size ? null : merged;
  }
  return { merge };
})();
