// A layout of the current work list. Status belongs to the relay.
"use strict";

window.ConsoleKanban = (() => {
  const key = "console.layout";
  let chosen = false;
  try { chosen = localStorage.getItem(key) === "kanban"; } catch { /* session only */ }
  const groupKey = "console.kanban.group";
  const modes = ["status", "bucket", "project", "goal"];
  let mode = "status";
  try {
    const saved = localStorage.getItem(groupKey);
    if (modes.includes(saved)) mode = saved;
  } catch { /* session only */ }
  const available = () => window.ConsoleDevPreview?.enabled("kanban") &&
    state.view !== window.ConsoleSecretary.VIEW && !window.ConsoleBoards.active();
  const active = () => chosen && available();
  // Section columns put the sidebar's work lists side by side, so opening any one of them shows them all.
  // Other views (Done, Snoozed, Recent, a saved view) keep their own cards.
  const LISTS = ["me", "candidate", "ai", "todo", "idle"];
  const SECTIONS = [...LISTS, "snoozed", "done"];
  const everyList = () => active() && mode === "bucket" && LISTS.includes(state.view);

  const ja = () => LANG === "ja";

  function controls() {
    if (!available()) return [];
    const chip = (label, pressed, onclick) => h("button", {
      type: "button", class: "chip" + (pressed ? " on" : ""),
      "aria-pressed": String(pressed), text: label, onclick,
    });
    function select(layout, group) {
      chosen = layout;
      mode = group;
      try {
        localStorage.setItem(key, chosen ? "kanban" : "list");
        localStorage.setItem(groupKey, mode);
      } catch { /* session only */ }
      renderList();
    }
    const labels = ja() ? ["ステータス", "分類", "プロジェクト", "目標"] : ["Status", "Section", "Project", "Goal"];
    return [{node: h("li", {class: "place-bar kanban-toggle"},
      chip(ja() ? "リスト" : "List", !chosen, () => select(false, mode)),
      chip(ja() ? "カンバン" : "Kanban", chosen, () => select(true, mode)),
      chosen ? h("div", {class: "kanban-group", role: "group", "aria-label": ja() ? "列の分け方" : "Group by"},
        modes.map((value, i) => chip(labels[i], mode === value, () => select(true, value)))) : null)}];
  }

  // Reuse the Goals API. A render during a request must not start another one.
  // `placed`: the goal the Goals screen puts a card under (by its Workspace project or context).
  let goals = new Map(), placed = new Map(), loading = false, refreshAt = 0;
  async function loadGoals() {
    if (loading || Date.now() < refreshAt) return;
    loading = true;
    try {
      const data = await api("/goals");
      goals = new Map(data.goals.map(g => [g.id, g.title]));
      placed = new Map(data.goals.flatMap(g => (g.items || []).map(id => [id, g.id])));
    } catch { /* Keep the last known names if offline. */ }
    finally { loading = false; refreshAt = Date.now() + 60000; }
    if (active() && mode === "goal") renderList();
  }

  function columns(items, order) {
    // A status missing from the chip order still needs a column, or its cards would vanish.
    if (mode === "status") return [...new Set([...order, ...items.map(item => item.status)])].map(status => ({
      status, name: T.st[status] || status, cards: items.filter(item => item.status === status),
    })).filter(group => group.cards.length);
    if (mode === "bucket") return SECTIONS.map(bucket => ({
      name: T[bucket], cards: items.filter(item => item.bucket === bucket),
    })).filter(group => group.cards.length);

    const byGoal = mode === "goal";
    const none = byGoal ? (ja() ? "目標なし" : "No goal") : (ja() ? "プロジェクトなし" : "No project");
    const unknown = ja() ? "目標名不明" : "Unknown goal";
    const groups = new Map();
    // The free-text project is rarely set; the Workspace binding is the usual project.
    for (const item of items) {
      const tagged = (item.tags || []).filter(tag => tag.startsWith("goal:")).map(tag => tag.slice(5)).filter(Boolean);
      // A chosen goal wins; "goal:none" means the person chose no goal.
      const keys = !byGoal ? [item.project?.trim() || item.workspace_path || null]
        : tagged.length ? tagged.filter(id => id !== "none") : [placed.get(item.id)].filter(Boolean);
      for (const id of new Set(keys.length ? keys : [null])) {
        if (!groups.has(id)) groups.set(id, []);
        groups.get(id).push(item);
      }
    }
    const unassigned = groups.get(null);
    groups.delete(null);
    if (byGoal) loadGoals();
    const result = [...groups].map(([id, cards]) => ({
      name: byGoal ? goals.get(id) || unknown : id, cards,
    }));
    result.sort((a, b) => a.name.localeCompare(b.name, LANG, {numeric:true}));
    if (unassigned) result.push({name: none, cards: unassigned});
    return result;
  }

  // `strip` holds the standing conversations: every list opens with them, and no chip counts them.
  function rows(all, bars, strip) {
    const filter = window.ConsoleStatusFilter;
    const unique = new Map();
    for (const {item} of all) if (item && !unique.has(item.id)) unique.set(item.id, item);
    const items = filter.apply([...unique.values()]);
    const track = h("li", {class: "kanban-track"});
    if (state.view === "focus") bars.push(window.ConsoleFocus.filters(),
      ...all.map(row => row.node).filter(node => node?.matches(".place-bar, .effort-bar")));
    const result = [...controls(), ...bars.filter(Boolean).map(node => ({node})), ...strip, {node: track}];
    // Keep selection, Shift-click and keyboard navigation in the same order as the DOM.
    const seen = new Set();
    for (const {status, name, cards} of columns(items, filter.ORDER)) {
      const column = h("ul", {class: "kanban-cards", "aria-label": name});
      const ids = [...new Set(cards.map(item => item.id))];
      const all = ids.every(id => window.ConsoleBulk.has(id));
      track.append(h("section", {class: "kanban-column", "data-status": status},
        h("h3", {}, status ? h("bdi", {"aria-hidden": "true", iconText: (STATUS_ICON[status] || "·") + " "}) : null, name,
          h("button", {type: "button", class: "btn kanban-select", "aria-pressed": String(all),
            text: all ? (ja() ? "選択解除" : "Clear") : (ja() ? "全て選択" : "Select all"),
            onclick: () => window.ConsoleBulk.selectAll(ids)}),
          h("span", {text: String(cards.length)})), column));
      // Pin positions are global. Only the list presents their reorder controls.
      for (const item of cards) {
        // Keyboard selection is by ID. Repeating it would trap the cursor in a loop.
        result.push({item, depth: 0, column, repeated: seen.has(item.id)});
        seen.add(item.id);
      }
    }
    return result;
  }

  return {active, controls, rows, everyList, LISTS};
})();
