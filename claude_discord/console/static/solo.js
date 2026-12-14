// Pop-out: one thread in its own browser window, e.g. on a second monitor (#1965).
// The main Console opens /#solo/<item id> with a named window.open target, one window per
// thread: a second click focuses the window it already has instead of opening another.
// The popped window is the ordinary Console page with body.solo: the conversation, the
// composer and the situation panel only — no navigation, list, usage strip or secretary
// home. It polls, streams and sends like the main window, but it never leaves its thread:
// Esc and the list keys do nothing, and opening another thread (a family link, a thread
// link in a message) hands it to the main window, or a new tab when that is gone.
// It uses the same sign-in as the main window (the session cookie); the URL carries no
// query string, so nothing the main window's address holds is copied into it.
// Not offered on a phone (mobile.js layout): there a "window" is just another tab.
// Loaded before app.js, which calls active() from syncHash/closeItem/openItem/the keys,
// button() from headParts() and paint() from render().
"use strict";

window.ConsoleSolo = (() => {
  const ID = /^[A-Za-z0-9_-]+$/;
  const parse = (hash) => {
    const m = /^#solo\/(.+)$/.exec(hash || "");
    return m && ID.test(m[1]) ? m[1] : null;
  };
  const soloId = parse(location.hash);
  const active = () => soloId !== null;
  const id = () => soloId;
  const url = (itemId) => `${location.origin}/#solo/${encodeURIComponent(itemId)}`;
  const windowName = (itemId) => `ccdb-solo-${itemId}`;
  // Room for the conversation and the composer; the person can resize it freely.
  const FEATURES = "popup=yes,width=960,height=900";

  const L = () => document.documentElement.lang === "ja" ? {
    pop: "🪟 別ウインドウ", pop_hint: "このスレッドを別のウインドウで開く（もう開いていればそこへ移動）",
    blocked: "ポップアップがブロックされました。このサイトのポップアップを許可してください",
    missing: "このスレッドが見つかりません", missing_more: "完了して消えたか、リンクが間違っています。",
  } : {
    pop: "🪟 Pop out", pop_hint: "Open this thread in its own window (or go to it if it is already open)",
    blocked: "The popup was blocked. Allow popups for this site and try again",
    missing: "Thread not found", missing_more: "It may have been removed, or the link is wrong.",
  };

  if (soloId) document.body.classList.add("solo");

  // Windows this tab opened, by item id. A reloaded main window forgets them, and then the
  // named target still finds the same window instead of opening a second one.
  const windows = new Map();
  function popOut(itemId) {
    const known = windows.get(itemId);
    if (known && !known.closed) { known.focus(); return known; }
    const win = window.open(url(itemId), windowName(itemId), FEATURES);
    if (!win) { toast(L().blocked); return null; }
    windows.set(itemId, win);
    win.focus();
    return win;
  }

  const narrow = () => matchMedia("(max-width: 900px)").matches || matchMedia("(pointer: coarse)").matches;
  // The 🪟 button in the detail header: threads only, never inside a popped window or on a phone.
  function button(item) {
    if (active() || !item || !item.thread_id || narrow()) return null;
    return h("button", { type: "button", class: "btn d-popout", title: L().pop_hint,
      onclick: () => popOut(item.id), text: L().pop });
  }

  // openItem() in a popped window: its own thread stays; any other goes to the main window.
  // True when the caller must not open it here.
  function redirect(itemId) {
    if (!active() || itemId === soloId) return false;
    const target = `#focus/${encodeURIComponent(itemId)}`;
    const main = window.opener;
    try {
      if (main && !main.closed) { main.location.hash = target; main.focus(); return true; }
    } catch { /* a main window from elsewhere: fall through to a new tab */ }
    window.open(`${location.origin}/${target}`, "_blank", "noopener");
    return true;
  }

  function syncHash() {
    const target = `#solo/${soloId}`;
    if (location.hash !== target) history.replaceState(null, "", target);
  }

  // After each render: the window title names the thread, and a thread that is not on the
  // board (gone, or a wrong link) says so instead of leaving an empty window.
  function paint() {
    if (!active()) return;
    // The thread was missing from one board and is back: show it again.
    if (!state.open && state.byId.has(soloId)) { openItem(soloId); return; }
    const item = state.open && state.byId.get(state.open);
    if (item) document.title = `🪟 ${item.title || item.thread_name || item.id} — Ebi AI Console`;
    let box = $("solo-empty");
    const show = !item && state.lastSync;
    if (!show) { if (box) box.hidden = true; return; }
    if (!box) { box = h("div", { id: "solo-empty", class: "zen-empty" }); document.body.append(box); }
    box.hidden = false;
    box.replaceChildren(h("div", { class: "zen-empty-card" },
      h("div", { class: "zen-empty-title", text: L().missing }),
      h("div", { class: "dim", text: L().missing_more })));
  }

  return { parse, active, id, url, windowName, popOut, button, redirect, syncHash, paint };
})();
