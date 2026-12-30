// Development preview (#1895, ADR-0042): features a person may opt into before they are done.
// One menu entry opens a panel that says plainly the features are in development and meant for
// people interested in that, and lets a person turn each one on or off. The choice is stored on
// the server (the settings table), so it applies at once, without a restart.
// A feature leaves this list when it is released: the goal tree did in 6.0 (ADR-0049), and its
// layout switch is on the Goals page.
// Loaded before app.js; app.js calls nav() while drawing the menu.
"use strict";

window.ConsoleDevPreview = (() => {
  // One row each, in this order. A server that does not know a feature answers nothing usable for
  // it, and its row is left out. `after` shows the change without a reload.
  const FEATURES = [
    { key: "drawio", path: "/preview/drawio", id: "dp-drawio", after: () => location.reload() },
    { key: "kanban", path: "/preview/kanban", id: "dp-kanban", after: () => renderList() },
    // Board pages come and go with the page list, which travels with the board.
    { key: "boards", path: "/preview/boards", id: "dp-boards", after: () => (typeof refresh === "function" ? refresh() : null) },
    { key: "fluent", path: "/preview/fluent", id: "dp-fluent", after: applyClasses },
    { key: "compact", path: "/preview/compact-phone", id: "dp-compact", after: () => applyClasses() },
    { key: "quickask", path: "/preview/quick-ask", id: "dp-quickask", after: () => applyClasses() },
  ];
  const STRINGS = {
    en: {
      fluent: { label: "Fluent 2 appearance",
        desc: "Use Fluent corners and a high-contrast dark palette across this deployment.",
        writes: "Turn this off to restore the original appearance." },
      quickask: { label: "Ask AI", desc: "Ask a short question without starting a thread (Alt+Q).", writes: "Nothing is saved until you continue in a thread." },
      drawio: { label: "draw.io diagrams", desc: "Edit diagrams and ask AI for changes.", writes: "Saves overwrite the current file after checking its revision." },
      heading: "🧪 Development preview", badge: "In development", close: "Close", on: "On", off: "Off",
      warn: "These features are still being built. How they work and look may change without notice. They are meant for people interested in development; we do not recommend them for everyday use.",
      kanban: { label: "Kanban",
        desc: "View work in columns by status, project or goal. Dragging cannot change status.",
        writes: "Turn this off to return to the list." },
      boards: { label: "🧩 Board pages",
        desc: "Shows pages that sessions, scripts and jobs supply as data: numbers, trees, text and links, drawn by the Console. They appear under 📋 Pages in the menu.",
        writes: "Turning this off hides optional boards and pauses daily follow-up. Goals stays visible." },
      compact: { label: "📱 Compact phone header",
        desc: "On a phone, AI usage, search and the filter become icons on one header row, the filter icon opens the filter and chip bars, and the capture box shows one line until tapped. The list keeps more of the screen.",
        writes: "Turn this off to return to the full header." },
      nostore: "This deployment has no settings store, so it cannot be switched here.",
      saved: (name, v) => `${name}: ${v ? "on" : "off"}`,
    },
    ja: {
      fluent: { label: "Fluent 2 の外観",
        desc: "このサーバー全体で Fluent 標準の角丸とコントラストの高いダーク配色を使います。",
        writes: "オフにすると元の外観に戻ります。" },
      quickask: { label: "AIに質問", desc: "スレッドを作らずに短く質問します（Alt+Q）。", writes: "「スレッドで続ける」まで何も保存しません。" },
      drawio: { label: "draw.io の図", desc: "図を編集し、スレッドの AI に変更を依頼できます。", writes: "保存時に版を照合し、元のファイルを更新します。" },
      heading: "🧪 開発プレビュー", badge: "開発中", close: "閉じる", on: "オン", off: "オフ",
      warn: "開発中の機能です。仕様と見た目は予告なく変わります。開発に興味がある人向けで、ふだん使いにはおすすめしません。",
      kanban: { label: "カンバン表示",
        desc: "一覧をステータス・プロジェクト・目標別の列で表示します。ドラッグで状態は変更できません。",
        writes: "オフにすると元の一覧に戻ります。" },
      boards: { label: "🧩 差し込みページ",
        desc: "セッション・スクリプト・定期ジョブがデータとして送ったページ（数字・木・文章・リンク）を、Console の部品で表示します。メニューの「📋 ページ」に並びます。",
        writes: "オフにすると追加のページが非表示になり、毎日の確認が一時停止します。目標画面は引き続き使えます。" },
      compact: { label: "📱 スマホのヘッダーを詰める",
        desc: "スマホで、AI使用量・本文検索・絞り込みを見出しの1行のアイコンにまとめます。絞り込みアイコンで絞り込み欄とチップを開き、新規入力欄はタップするまで1行にします。一覧を広く使えます。",
        writes: "オフにすると元の表示に戻ります。" },
      nostore: "この環境には設定の保存先がないため、ここでは切り替えられません。",
      saved: (name, v) => `「${name}」を${v ? "オン" : "オフ"}にしました`,
    },
  };
  const S = () => STRINGS[document.documentElement.lang === "ja" ? "ja" : "en"];

  let status = {}; // feature key -> the server's answer
  let loading = null;
  const dialog = window.ConsolePanels.page("devpreview-panel", "switch-shell dp-shell");
  const { hide } = dialog;
  let busy = null; // the key of the feature being switched
  const known = () => FEATURES.filter((f) => status[f.key]);

  const valid = (s) => s && typeof s.enabled === "boolean" ? s : null;
  // The compact phone header lives in CSS (mobile.css) under this class; usage.js redraws on the event.
  // The Ask AI buttons (quickask.css) show only under theirs.
  function applyClasses() {
    const fluent = Boolean(status.fluent?.enabled);
    const changed = document.documentElement.classList.contains("preview-fluent") !== fluent;
    document.documentElement.classList.toggle("preview-fluent", fluent);
    if (changed) {
      // Masks also update the names in an already open conversation.
      const style = document.documentElement.style;
      for (const [name, symbol] of [["person", "👤"], ["bot", "🤖"]]) {
        const property = "--fluent-" + name;
        if (fluent) {
          const svg = new XMLSerializer().serializeToString(consoleIcon(symbol));
          style.setProperty(property, `url("data:image/svg+xml,${encodeURIComponent(svg)}")`);
        } else style.removeProperty(property);
      }
      render();
    }
    document.documentElement.classList.toggle("preview-quickask", Boolean(status.quickask?.enabled));
    document.documentElement.classList.toggle("phone-compact", Boolean(status.compact?.enabled));
    window.dispatchEvent(new Event("console-phone-compact-change"));
  }

  async function load() {
    if (loading) return loading;
    loading = (async () => {
      const wasEnabled = Boolean(status.kanban?.enabled);
      const before = known().length;
      await Promise.all(FEATURES.map(async (f) => {
        let answer = null;
        try { answer = valid(await api(f.path)); } catch { /* keep what we had */ }
        // Read `status` only now: the other feature's answer may have arrived meanwhile.
        if (answer) status = { ...status, [f.key]: answer };
      }));
      loading = null;
      applyClasses();
      if (wasEnabled !== Boolean(status.kanban?.enabled) && typeof renderList === "function") renderList();
      if (!before && known().length && typeof renderNav === "function") renderNav();
    })();
    return loading;
  }

  function nav() {
    if (!known().length) { load(); return null; }
    return h("div", { class: "nav-devpreview" },
      h("button", { type: "button", class: "nav-page nav-devpreview-btn", onclick: show },
        h("span", { iconText: S().heading }),
        h("span", { class: "dp-badge", text: known().some((f) => status[f.key].enabled) ? S().on : S().badge })));
  }

  async function show() {
    dialog.show(S().heading, draw);
    await load();
    draw();
  }

  async function flip(feature) {
    const now = status[feature.key];
    if (busy || !now || !now.store) return;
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
    const note = now.store ? null : s.nostore;
    return h("li", { class: "switch-row dp-row" },
      h("div", { class: "switch-text" },
        h("label", { class: "switch-label", for: feature.id, text: text.label }),
        h("div", { class: "switch-desc dim", text: text.desc }),
        h("div", { class: "switch-desc dp-writes", text: text.writes }),
        note ? h("div", { class: "switch-meta dp-note", text: note }) : null),
      h("button", {
        id: feature.id, type: "button", role: "switch", class: "switch-toggle" + (on ? " on" : ""),
        "aria-checked": on ? "true" : "false", disabled: Boolean(busy) || !now.store, onclick: () => flip(feature),
      }, h("span", { class: "switch-knob" }), h("span", { class: "switch-state", text: on ? s.on : s.off })));
  }

  function draw() {
    if (!dialog.visible) return;
    const s = S();
    dialog.render(s.heading, s.close,
      h("div", { class: "switch-groups" },
        h("div", { class: "dp-warn", role: "note" },
          h("span", { class: "dp-badge", text: s.badge }), h("span", { text: s.warn })),
        h("ul", { class: "switch-list" }, known().map(row))));
  }

  // Shown on the folded Settings entry, so that a preview that is on stays visible.
  const mark = () => known().some((f) => status[f.key].enabled)
    ? h("span", { class: "dp-badge nav-settings-preview", role: "img", "aria-label": `${S().heading}: ${S().on}`, title: `${S().heading}: ${S().on}`, iconText: "🧪" }) : null;
  return { nav, mark, show, hide, load, enabled: key => Boolean(status[key]?.enabled) };
})();
