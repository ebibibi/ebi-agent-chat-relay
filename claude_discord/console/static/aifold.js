// "Auto" display (#1760): the pickers that exist because of how LLMs work — the thread's and its
// children's backend / model / effort, the model line above the reply box — fold into one
// "🤖 Auto: <what is in effect>" line. Nothing is removed: one tap opens all of it.
// What the person reads rather than sets is never folded (#1938): the 🧠 context percentage and
// the usage strip stay on screen whether this line is open or not.
// Not a view mode: one root class (html.ai-open) shows or hides elements marked .ai-detail.
// The choice is remembered per browser; a browser that never chose follows the operator's
// default (GET /api/me → ui.ai_details, CCDB_CONSOLE_AI_DETAILS), folded when unset.
// Loaded before backend.js and slash.js, which mark what folds.
"use strict";

window.ConsoleAiFold = (() => {
  const KEY = "aiDetailsOpen";
  let operatorOpen = false;

  const stored = () => {
    try { return localStorage.getItem(KEY); } catch { return null; }
  };
  const isOpen = () => {
    const s = stored();
    return s === null ? operatorOpen : s === "1";
  };

  function apply() {
    const on = isOpen();
    document.documentElement.classList.toggle("ai-open", on);
    for (const btn of document.querySelectorAll(".ai-fold-toggle")) {
      btn.setAttribute("aria-expanded", String(on));
      btn.classList.toggle("on", on);
      draw(btn);
    }
    window.dispatchEvent(new Event("console-ai-fold-change"));
  }

  function setOpen(on) {
    try { localStorage.setItem(KEY, on ? "1" : "0"); } catch { /* private mode: this page only */ }
    apply();
  }

  const text = () => document.documentElement.lang === "ja"
    ? { auto: "おまかせ", open: "AI設定", hintOpen: "モデル・effort の設定を開く",
        hintClose: "AI設定を畳んで「おまかせ」表示に戻す" }
    : { auto: "Auto", open: "AI settings", hintOpen: "Show the AI settings: backend, model and effort",
        hintClose: "Fold the AI settings back into the Auto line" };

  function draw(btn) {
    const t = text();
    const on = isOpen();
    const summary = btn.dataset.summary || "";
    btn.textContent = on ? `🤖 ${t.open} ▴` : `🤖 ${t.auto}${summary ? `: ${summary}` : ""} ▸`;
    btn.title = on ? t.hintClose : t.hintOpen;
  }

  // The one line that stands for every folded control. *summary* is filled in once known.
  function toggle() {
    const btn = h("button", { class: "btn ai-fold-toggle", type: "button", "aria-expanded": String(isOpen()),
      onclick: (e) => { e.stopPropagation(); setOpen(!isOpen()); } });
    draw(btn);
    return btn;
  }
  function setSummary(btn, summary) {
    btn.dataset.summary = summary || "";
    draw(btn);
  }

  async function loadOperatorDefault() {
    const headers = { Accept: "application/json" };
    let token = null;
    try { token = localStorage.getItem("token"); } catch { /* none */ }
    if (token) headers.Authorization = `Bearer ${token}`;
    try {
      const res = await window.ConsoleNet.fetch("/console/api/me", { headers, credentials: "same-origin" });
      if (!res.ok) return;
      const me = await res.json();
      operatorOpen = Boolean(me && me.ui && me.ui.ai_details === "open");
      apply();
    } catch { /* offline or older relay: stay folded */ }
  }

  // Before the first paint: no flash of controls that are about to fold.
  document.documentElement.classList.toggle("ai-open", isOpen());
  window.addEventListener("console-language-change", apply);
  window.addEventListener("storage", (e) => { if (e.key === KEY) apply(); });
  loadOperatorDefault();

  return { isOpen, setOpen, toggle, setSummary };
})();
