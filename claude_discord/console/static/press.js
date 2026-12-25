// Every press answers at once, before anything reaches the server (#2441):
//
// * a ring drawn where the press landed. It is its own layer, not a class on the button,
//   because the Console redraws whole panes and a class would vanish with the old node;
// * a line at the top while a request the press started is open. It names the button, says so
//   when the answer is slow, and keeps a failure readable until it is dismissed;
// * no lost clicks: a browser fires no click when the pressed node was replaced before the
//   release, so answers that would redraw the page wait until the press is over (released()).
//
// Loaded before every other module; net.js and app.js call hold points and track().
"use strict";

window.ConsolePress = (() => {
  const PRESSABLE = "button, a[href], summary, select, label, input[type=checkbox], input[type=radio], [role=button], .tw, .row";
  const RING_MS = 450;
  const AFTER_UP_MS = 400;    // touch browsers may deliver the click a little after pointerup
  const HOLD_MAX_MS = 5000;   // a press whose end never arrives must not stop the updates
  const ACT_MS = 2000;        // a request this soon after a press belongs to it
  const SLOW_MS = 6000;
  const DONE_MS = 900;
  const FAIL_MS = 15000;
  const NAME_MAX = 28;
  const L = new Proxy({
    en: { work: (n) => `⏳ ${n}Working…`, slow: (n) => `⏳ ${n}Still waiting for an answer…`,
      done: (n) => `✓ ${n}Done`, fail: (n) => `⚠️ ${n}Did not go through`, name: (n) => `“${n}” · `, dismiss: "Dismiss" },
    ja: { work: (n) => `⏳ ${n}処理しています…`, slow: (n) => `⏳ ${n}まだ応答を待っています…`,
      done: (n) => `✓ ${n}完了しました`, fail: (n) => `⚠️ ${n}反映できませんでした`, name: (n) => `「${n}」`, dismiss: "閉じる" },
  }, { get: (s, k) => s[document.documentElement.lang === "ja" ? "ja" : "en"][k] });

  // ------------------------------------------------------------ holding redraws during a press
  let pointer = null, holdTimer = null, waiting = [];
  function letGo() {
    clearTimeout(holdTimer);
    pointer = null;
    const ready = waiting;
    waiting = [];
    for (const go of ready) go();
  }
  function letGoIn(ms) { clearTimeout(holdTimer); holdTimer = setTimeout(letGo, ms); }
  const held = () => pointer !== null;
  /** Resolves once no press is in progress; at once when there is none. */
  const released = () => (held() ? new Promise((go) => waiting.push(go)) : Promise.resolve());

  window.addEventListener("pointerdown", (e) => {
    if (!e.isPrimary || e.button !== 0) return;
    pointer = e.pointerId;
    letGoIn(HOLD_MAX_MS);
  }, true);
  window.addEventListener("pointerup", (e) => { if (e.pointerId === pointer) letGoIn(AFTER_UP_MS); }, true);
  window.addEventListener("pointercancel", (e) => { if (e.pointerId === pointer) letGo(); }, true);
  window.addEventListener("blur", letGo);

  // ------------------------------------------------------------ the ring
  // A manual popover sits in the top layer, so it also shows over an open modal dialog.
  function overlay(el) {
    if ("popover" in el) el.popover = "manual";
    document.body.append(el);
    raise(el);
  }
  function raise(el) {
    if (!el.showPopover) return;
    if (el.matches(":popover-open")) el.hidePopover();
    el.showPopover();
  }
  function ring(target) {
    const box = target.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const el = document.createElement("div");
    el.className = "press-ring";
    el.setAttribute("aria-hidden", "true");
    Object.assign(el.style, { left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`, height: `${box.height}px` });
    overlay(el);
    setTimeout(() => el.remove(), RING_MS);
  }

  // ------------------------------------------------------------ what was pressed last
  let last = { at: -Infinity, name: "" };
  const spoken = (s) => (/[\p{L}\p{N}]/u.test(s || "") ? s : "");
  function nameOf(el) {
    if (el.matches(".row, .tw, select, input")) return "";
    const text = (spoken(el.textContent) || spoken(el.getAttribute("aria-label")) || spoken(el.title)).replace(/\s+/g, " ").trim();
    return text.length > NAME_MAX ? `${text.slice(0, NAME_MAX)}…` : text;
  }
  const acted = (name = "") => { last = { at: performance.now(), name }; };

  window.addEventListener("click", (e) => {
    if (held()) letGoIn(0); // after the click's own handlers
    const target = e.target.closest?.(PRESSABLE);
    if (!target) return;
    // A label passes its click on to its checkbox: that is still the same press.
    if (target.matches("input") && target.closest("label") && performance.now() - last.at < 50) return;
    ring(target);
    acted(nameOf(target));
  }, true);
  window.addEventListener("change", () => acted(), true);
  window.addEventListener("keydown", (e) => {
    const typing = e.target.closest?.("input, textarea, select, [contenteditable]");
    if (!typing || ((e.ctrlKey || e.metaKey) && !e.isComposing)) acted();
  }, true);

  // ------------------------------------------------------------ the line for open requests
  const open = new Set();
  let status = null, slowTimer = null, doneTimer = null, failTimer = null, settledAt = -Infinity, failure = null;
  const named = (say, name) => say(name ? L.name(name) : "");

  function line() {
    if (status) return status;
    const make = (cls, role) => {
      const el = document.createElement("div");
      el.className = cls;
      el.setAttribute("role", role);
      el.hidden = true;
      return el;
    };
    status = { root: make("press-status", "presentation"), work: make("press-work", "status"), fail: make("press-fail", "alert") };
    status.root.hidden = false;
    status.root.append(status.work, status.fail);
    return status;
  }
  function show(part, ...content) {
    const s = line();
    s[part].replaceChildren(...content);
    s[part].hidden = false;
    if (s.root.isConnected) raise(s.root); else overlay(s.root);
  }
  function hide(part) {
    if (!status) return;
    status[part].hidden = true;
    if (status.work.hidden && status.fail.hidden) status.root.remove();
  }
  function clearFailure() { clearTimeout(failTimer); failure = null; hide("fail"); }

  /** Follow one request. Returns null when no press started it (a poll, a background write). */
  function track() {
    const now = performance.now();
    // A press can send several requests one after another (finishing a family).
    if (!open.size && now - last.at > ACT_MS && now - settledAt > ACT_MS / 4) return null;
    const job = { name: last.name };
    if (!open.size) clearFailure();
    open.add(job);
    clearTimeout(doneTimer);
    clearTimeout(slowTimer);
    show("work", named(L.work, job.name));
    slowTimer = setTimeout(() => show("work", named(L.slow, job.name)), SLOW_MS);
    const settle = () => {
      open.delete(job);
      settledAt = performance.now();
      if (!open.size) clearTimeout(slowTimer);
      return !open.size;
    };
    return {
      ok() {
        if (!settle()) return;
        show("work", named(L.done, job.name));
        doneTimer = setTimeout(() => hide("work"), DONE_MS);
      },
      fail(reason) {
        if (settle()) hide("work");
        failure = { reason, at: performance.now() };
        const what = document.createElement("span");
        what.textContent = `${named(L.fail, job.name)}: ${reason}`;
        const x = document.createElement("button");
        x.type = "button";
        x.textContent = "✕";
        x.title = L.dismiss;
        x.setAttribute("aria-label", L.dismiss);
        x.addEventListener("click", clearFailure);
        show("fail", what, x);
        clearTimeout(failTimer);
        failTimer = setTimeout(clearFailure, FAIL_MS);
      },
    };
  }
  /** Whether the line has just said this, so a toast need not repeat it. */
  const saidFailure = (msg) => Boolean(failure && failure.reason === msg && performance.now() - failure.at < 1000);

  return { held, released, track, saidFailure };
})();
