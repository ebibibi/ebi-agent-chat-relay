// Post-completion note update (ADR-0044): when a thread is marked done, a follow-up conversation
// (a fork of it when possible) brings the Workspace notes in line with what happened, then
// closes itself. The nav line shows whether it is on; its panel switches it and, optionally,
// pins the AI it runs on (default: the finished thread's own AI, which keeps the prompt cache).
// Loaded before app.js; app.js calls nav().
"use strict";

window.ConsoleFollowup = (() => {
  const PATH = "/defaults/completion-followup";
  const STRINGS = {
    en: {
      nav: (on) => `📝 Notes after Done: ${on ? "on" : "off"}`,
      title: "When a thread is marked done, a follow-up conversation updates the project's status.md, log.md and related notes, then closes itself",
      head: "📝 Update notes after Done", on: "On", off: "Off",
      forced: "Set on the server (CCDB_COMPLETION_FOLLOWUP); change it there.",
      ai: "AI for the follow-up", same: "Same as the finished thread (recommended: reuses its cache)",
      custom: "Choose", model: "Model (empty: the backend's default)", effort: "Effort",
      backend: "Backend", saved: "Saved", save: "Save",
      note: "A different backend cannot fork the conversation; the follow-up then gets a summary, the notes it wrote and its last messages.",
    },
    ja: {
      nav: (on) => `📝 完了後のノート更新: ${on ? "オン" : "オフ"}`,
      title: "スレッドを完了にすると、別の会話がプロジェクトの status.md・log.md などを実際の結果に合わせて更新し、終わったら自動で完了します",
      head: "📝 完了後のノート更新", on: "オン", off: "オフ",
      forced: "サーバーの設定（CCDB_COMPLETION_FOLLOWUP）で決まっています。変更はそちらで。",
      ai: "後処理のAI", same: "完了したスレッドと同じ（おすすめ：キャッシュが効く）",
      custom: "指定する", model: "モデル（空欄＝バックエンドの既定）", effort: "思考の深さ",
      backend: "バックエンド", saved: "保存しました", save: "保存",
      note: "別のバックエンドを選ぶと会話を分岐できないため、要約・触ったノート・最後のやり取りを渡して新しく始めます。",
    },
  };
  const S = () => STRINGS[document.documentElement.lang === "ja" ? "ja" : "en"];
  const valid = (s) => s && typeof s.enabled === "boolean" && Array.isArray(s.backends) ? s : null;

  let state = null;
  let loading = false;
  let tried = false; // one automatic load: a relay without the route is not asked on every redraw
  let panel = null;

  async function load() {
    if (loading) return;
    loading = true;
    try { state = valid(await api(PATH)); } catch { state = null; }
    loading = false;
    if (state && typeof render === "function") render();
  }

  function close() {
    if (!panel) return;
    panel.remove();
    panel = null;
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("click", onOutside, true);
  }
  function onKey(e) { if (e.key === "Escape") { e.stopPropagation(); close(); } }
  function onOutside(e) { if (panel && !panel.contains(e.target)) close(); }

  async function save(body) {
    const next = valid(await api(PATH, { method: "POST", body }));
    if (!next) throw new Error(`${S().saved}: invalid response`);
    state = next;
    toast(`✅ ${S().saved}`);
    if (typeof render === "function") render();
  }

  function aiForm(s) {
    const pinned = state.ai;
    const backend = h("select", { class: "bp-custom" },
      ...state.backends.map((b) => h("option", { value: b, text: b, selected: pinned ? pinned.backend === b : b === state.models_for })));
    const model = h("input", { class: "bp-custom", list: "followup-models", value: pinned?.model || "", placeholder: s.model });
    const models = h("datalist", { id: "followup-models" },
      ...(state.models || []).map((m) => h("option", { value: m.value, label: m.label || m.value })));
    const effort = h("select", { class: "bp-custom" });
    const fillEffort = () => effort.replaceChildren(h("option", { value: "", text: "—" }),
      ...(state.efforts[backend.value] || []).map((e) => h("option", { value: e, text: e, selected: pinned?.effort === e })));
    fillEffort();
    backend.onchange = async () => {
      fillEffort();
      try {
        const other = valid(await api(`${PATH}?backend=${encodeURIComponent(backend.value)}`));
        if (other) models.replaceChildren(...other.models.map((m) => h("option", { value: m.value, label: m.label || m.value })));
      } catch { /* the list is only a suggestion */ }
    };
    const submit = h("button", { type: "button", class: "btn", text: s.save, onclick: async () => {
      try { await save({ ai: { backend: backend.value, model: model.value.trim(), effort: effort.value } }); close(); }
      catch (err) { toast(err.message); }
    } });
    return h("div", { class: "followup-ai" },
      h("div", { class: "bp-label", text: s.backend }), backend,
      h("div", { class: "bp-label", text: s.model }), model, models,
      h("div", { class: "bp-label", text: s.effort }), effort, submit);
  }

  function show(btn) {
    close();
    const s = S();
    let custom = Boolean(state.ai);
    panel = h("div", { class: "backend-picker", role: "dialog", "aria-label": s.head });
    const chip = (on, text, onclick, disabled) => h("button", { type: "button", class: "chip" + (on ? " on" : ""),
      "aria-pressed": on ? "true" : "false", text, onclick, disabled });
    const draw = () => {
      panel.replaceChildren(
        h("div", { class: "bp-head" }, h("strong", { text: s.head }),
          h("button", { class: "icon-btn", type: "button", "aria-label": "close", onclick: close, text: "×" })),
        h("p", { class: "dim bp-note", text: s.title }),
        h("div", { class: "chips" },
          chip(state.enabled, s.on, () => save({ enabled: true }).then(draw).catch((e) => toast(e.message)), state.forced || !state.store),
          chip(!state.enabled, s.off, () => save({ enabled: false }).then(draw).catch((e) => toast(e.message)), state.forced || !state.store)),
        state.forced ? h("p", { class: "dim bp-note", text: s.forced }) : null,
        h("div", { class: "bp-label", text: s.ai }),
        h("div", { class: "chips" },
          chip(!custom, s.same, async () => {
            custom = false;
            if (state.ai) { try { await save({ ai: null }); } catch (e) { toast(e.message); } }
            draw();
          }),
          chip(custom, s.custom, () => { custom = true; draw(); })),
        custom ? aiForm(s) : null,
        custom ? h("p", { class: "dim bp-note", text: s.note }) : null);
    };
    draw();
    document.body.append(panel);
    const r = btn.getBoundingClientRect();
    panel.style.top = `${Math.max(8, Math.min(r.bottom + 6, window.innerHeight - panel.offsetHeight - 8))}px`;
    panel.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - panel.offsetWidth - 8))}px`;
    setTimeout(() => {
      document.addEventListener("keydown", onKey, true);
      document.addEventListener("click", onOutside, true);
    }, 0);
  }

  // The nav line; null until the first answer (or on a relay without the route).
  function nav() {
    if (!state && !loading && !tried) { tried = true; load(); }
    if (!state) return null;
    const s = S();
    const btn = h("button", { class: "nav-parent-mode nav-followup" + (state.enabled ? " on" : ""), type: "button",
      title: s.title, text: s.nav(state.enabled) });
    btn.onclick = (e) => { e.stopPropagation(); show(btn); };
    return btn;
  }

  return { nav, load };
})();
