// Development preview (#1895, ADR-0042): features a person may opt into before they are done.
// One menu entry opens a panel that says plainly the features are in development and meant for
// people interested in that, and lets a person turn each one on or off. The choice is stored on
// the server (the settings table), so it applies at once, without a restart; an operator's
// environment variable can force a feature on, and the panel then says so.
// Loaded before app.js; app.js calls nav() while drawing the menu.
"use strict";

window.ConsoleDevPreview = (() => {
  // One row each, in this order. A server that does not know a feature answers nothing usable for
  // it, and its row is left out. `after` shows the change without a reload.
  const FEATURES = [
    { key: "goal_tree", path: "/preview/goal-tree", id: "dp-goal-tree", after: async () => {
      // The goals screen asks the server again, which now answers with (or without) the tree.
      if (window.ConsoleGoals) { await window.ConsoleGoals.load(true); if (typeof render === "function") render(); }
    } },
    // Board pages come and go with the page list, which travels with the board.
    { key: "boards", path: "/preview/boards", id: "dp-boards", after: () => (typeof refresh === "function" ? refresh() : null) },
  ];
  const STRINGS = {
    en: {
      heading: "🧪 Development preview", badge: "In development", close: "Close", on: "On", off: "Off",
      warn: "These features are still being built. How they work and look may change without notice. They are meant for people interested in development; we do not recommend them for everyday use.",
      goal_tree: { label: "🧭 Goal tree",
      desc: "Shows the 🧭 Goals screen as a tree built from your Workspace folders, with the pillars of your goals note on top.",
      writes: "While it is on, the tree's actions (put in, move, remove) write one goal: line in the frontmatter of the folder's note (AGENTS.md or status.md). Turning the preview off leaves those lines in place; nothing else reads them, so they are harmless." },
      boards: { label: "🧩 Board pages",
        desc: "Shows pages that sessions, scripts and jobs supply as data: numbers, trees, text and links, drawn by the Console. They appear under 📋 Pages in the menu.",
        writes: "Turning the preview off only hides these pages. Nothing is deleted." },
      forced: "The server turns this on (CCDB_CONSOLE_GOAL_TREE), so it cannot be switched off here.",
      nostore: "This deployment has no settings store, so it cannot be switched here.",
      saved: (name, v) => `${name}: ${v ? "on" : "off"}`,
    },
    ja: {
      heading: "🧪 開発プレビュー", badge: "開発中", close: "閉じる", on: "オン", off: "オフ",
      warn: "開発中の機能です。仕様と見た目は予告なく変わります。開発に興味がある人向けで、ふだん使いにはおすすめしません。",
      goal_tree: { label: "🧭 目標の木",
      desc: "「🧭 目標」の画面を、Workspace のフォルダの木をそのまま使った目標の木で見せます（目標ノートの柱がいちばん上）。",
      writes: "オンの間、木の操作（入れる・移す・外す）は、そのフォルダのノート（AGENTS.md / status.md）の frontmatter に goal: の1行を書きます。オフに戻しても書いた goal: は残りますが、ほかの画面は読まないので害はありません。" },
      boards: { label: "🧩 差し込みページ",
        desc: "セッション・スクリプト・定期ジョブがデータとして送ったページ（数字・木・文章・リンク）を、Console の部品で表示します。メニューの「📋 ページ」に並びます。",
        writes: "オフに戻すと、これらのページが見えなくなるだけです。データは消えません。" },
      forced: "サーバーの設定（CCDB_CONSOLE_GOAL_TREE）で常にオンです。ここでは切り替えられません。",
      nostore: "この環境には設定の保存先がないため、ここでは切り替えられません。",
      saved: (name, v) => `「${name}」を${v ? "オン" : "オフ"}にしました`,
    },
  };
  const S = () => STRINGS[document.documentElement.lang === "ja" ? "ja" : "en"];

  let status = {}; // feature key -> the server's answer
  let loading = null;
  let panel = null;
  let busy = null; // the key of the feature being switched
  const known = () => FEATURES.filter((f) => status[f.key]);

  const valid = (s) => s && typeof s.enabled === "boolean" && typeof s.forced === "boolean" ? s : null;

  async function load() {
    if (loading) return loading;
    loading = (async () => {
      const before = known().length;
      await Promise.all(FEATURES.map(async (f) => {
        let answer = null;
        try { answer = valid(await api(f.path)); } catch { /* keep what we had */ }
        // Read `status` only now: the other feature's answer may have arrived meanwhile.
        if (answer) status = { ...status, [f.key]: answer };
      }));
      loading = null;
      if (!before && known().length && typeof renderNav === "function") renderNav();
    })();
    return loading;
  }

  function nav() {
    if (!known().length) { load(); return null; }
    return h("div", { class: "nav-devpreview" },
      h("button", { type: "button", class: "nav-page nav-devpreview-btn", onclick: show },
        h("span", { text: S().heading }),
        h("span", { class: "dp-badge", text: known().some((f) => status[f.key].enabled) ? S().on : S().badge })));
  }

  function ensurePanel() {
    if (panel) return;
    panel = h("section", { id: "devpreview-panel", class: "workspace-panel page-panel", role: "dialog", "aria-modal": "true", tabindex: "-1" });
    panel.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); hide(); } });
    panel.addEventListener("click", (e) => { if (e.target === panel) hide(); });
    document.body.append(panel);
  }

  async function show() {
    ensurePanel();
    panel.hidden = false;
    panel.setAttribute("aria-label", S().heading);
    $("nav").classList.remove("open");
    draw();
    panel.focus();
    await load();
    draw();
  }

  function hide() { if (panel) panel.hidden = true; }

  async function flip(feature) {
    const now = status[feature.key];
    if (busy || !now || now.forced || !now.store) return;
    busy = feature.key;
    draw();
    try {
      const answer = valid(await api(feature.path, { method: "POST", body: { enabled: !now.enabled } })) || now;
      status = { ...status, [feature.key]: answer };
      toast(S().saved(S()[feature.key].label, answer.enabled));
      await feature.after();
      if (typeof renderNav === "function") renderNav();
    } catch (err) { toast(err.message); }
    finally { busy = null; draw(); }
  }

  function row(feature) {
    const s = S();
    const text = s[feature.key];
    const now = status[feature.key];
    const on = now.enabled;
    const note = now.forced ? s.forced : !now.store ? s.nostore : null;
    return h("li", { class: "switch-row dp-row" },
      h("div", { class: "switch-text" },
        h("label", { class: "switch-label", for: feature.id, text: text.label }),
        h("div", { class: "switch-desc dim", text: text.desc }),
        h("div", { class: "switch-desc dp-writes", text: text.writes }),
        note ? h("div", { class: "switch-meta dp-note", text: note }) : null),
      h("button", {
        id: feature.id, type: "button", role: "switch", class: "switch-toggle" + (on ? " on" : ""),
        "aria-checked": on ? "true" : "false", disabled: Boolean(busy) || now.forced || !now.store, onclick: () => flip(feature),
      }, h("span", { class: "switch-knob" }), h("span", { class: "switch-state", text: on ? s.on : s.off })));
  }

  function draw() {
    if (!panel || panel.hidden) return;
    const s = S();
    panel.replaceChildren(h("div", { class: "ws-shell page-shell switch-shell dp-shell" },
      h("div", { class: "ws-head" },
        h("h1", { text: s.heading }),
        h("button", { type: "button", class: "btn", text: s.close, onclick: hide })),
      h("div", { class: "switch-groups" },
        h("div", { class: "dp-warn", role: "note" },
          h("span", { class: "dp-badge", text: s.badge }), h("span", { text: s.warn })),
        h("ul", { class: "switch-list" }, known().map(row)))));
    if (!panel.contains(document.activeElement)) panel.focus();
  }

  return { nav, show, hide, load };
})();
