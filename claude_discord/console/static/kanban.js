// A layout of the current work list. Status belongs to the relay.
"use strict";

window.ConsoleKanban = (() => {
  const key = "console.layout";
  let chosen = false;
  try { chosen = localStorage.getItem(key) === "kanban"; } catch { /* session only */ }
  const available = () => window.ConsoleDevPreview?.enabled("kanban") &&
    state.view !== window.ConsoleSecretary.VIEW && !window.ConsoleBoards.active();
  const active = () => chosen && available();

  function controls() {
    if (!available()) return [];
    const button = (value, label) => h("button", {
      type: "button", class: "chip" + (chosen === value ? " on" : ""),
      "aria-pressed": String(chosen === value), text: label,
      onclick: () => {
        chosen = value;
        try { localStorage.setItem(key, value ? "kanban" : "list"); } catch { /* session only */ }
        renderList();
      },
    });
    return [{node: h("li", {class: "place-bar kanban-toggle"},
      button(false, LANG === "ja" ? "リスト" : "List"),
      button(true, LANG === "ja" ? "カンバン" : "Kanban"))}];
  }

  function rows(all, bars) {
    const filter = window.ConsoleStatusFilter;
    const unique = new Map();
    for (const {item} of all) if (item && !unique.has(item.id)) unique.set(item.id, item);
    const items = filter.apply([...unique.values()]);
    const track = h("li", {class: "kanban-track"});
    if (state.view === "focus") bars.push(window.ConsoleFocus.filters(),
      ...all.map(row => row.node).filter(node => node?.matches(".place-bar, .effort-bar")));
    const result = [...controls(), ...bars.filter(Boolean).map(node => ({node})), {node: track}];
    // Keep selection, Shift-click and keyboard navigation in the same order as the DOM.
    for (const status of filter.ORDER) {
      const cards = items.filter(item => item.status === status);
      if (!cards.length) continue;
      const column = h("ul", {class: "kanban-cards", "aria-label": T.st[status]});
      track.append(h("section", {class: "kanban-column", "data-status": status},
        h("h3", {}, STATUS_ICON[status] || "·", " ", T.st[status],
          h("span", {text: String(cards.length)})), column));
      // Pin positions are global. Only the list presents their reorder controls.
      for (const item of cards) result.push({item, depth: 0, column});
    }
    return result;
  }

  return {active, controls, rows};
})();
