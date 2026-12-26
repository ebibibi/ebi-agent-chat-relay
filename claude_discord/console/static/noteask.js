// Talk to the AI beside the note open in the viewer (notes.js), and the threads it started.
// The pane is a conversation: the person writes what happened or what to change, the server
// starts a thread pinned to the Workspace entry holding the note and tells the agent which
// note (and which revision, and which line the note was opened for) it is about
// (POST /workspace/note/ask); later messages go to the same thread. The thread's messages and
// what the agent is doing now show in the pane, so nobody has to leave the note.
// While the note is open, its revision and its threads are polled (GET
// /workspace/note/threads): when anyone writes the note, the viewer redraws it — also while a
// message is being typed, since the pane is outside the note — unless the person is editing
// the note by hand, in which case it only says so.
"use strict";

window.ConsoleNoteAsk = (() => {
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    ask: "🤖 AIに頼む", title: "🤖 このノートについて AI と話す",
    placeholder: "起きたことや、直してほしいことを書く（Ctrl+Enter で送信）",
    hint: "例：「これはもう提出済み」と書くだけで、AI がタスクと状況をノートに反映します。更新された所には印が付きます。",
    send: "送信", sending: "送信中…", close: "閉じる", target: "話す相手", fresh: "✨ 新しい会話", threads: "🤖 このノートで動いたスレッド",
    running: "実行中", working: "作業中…", answer: "返事を待っています", open: "↗ 開く", more: "続けて話す",
    saveFirst: "保存していない変更があります。先に保存してから頼んでください",
    changed: "このノートが更新されました。", changedKeep: "編集中なので読み直していません。",
    reload: "読み直す", empty: "頼む内容を書いてください", uploading: "ファイルを送っています。少し待ってください",
    about: "📌 この行について", jump: "この行を表示", drop: "この行の指定を外す", loading: "読み込み中…",
  } : {
    ask: "🤖 Ask AI", title: "🤖 Talk to the AI about this note",
    placeholder: "What happened, or what should change (Ctrl+Enter sends)",
    hint: "For example, write \"this is already submitted\": the AI updates the tasks and the status in the note. Updated parts are marked.",
    send: "Send", sending: "Sending…", close: "Close", target: "Conversation", fresh: "✨ New conversation", threads: "🤖 Threads about this note",
    running: "running", working: "Working…", answer: "Waiting for your answer", open: "↗ Open", more: "Continue",
    saveFirst: "You have unsaved changes. Save them before asking the AI",
    changed: "This note was updated.", changedKeep: "Not reloaded while you are editing.",
    reload: "Reload", empty: "Write what you want done", uploading: "Still uploading the files. Try again in a moment",
    about: "📌 About this line", jump: "Show this line", drop: "Not about this line", loading: "Loading…",
  };
  // How often to look: closely while an agent works on the note (or was just asked).
  const FAST = 2500, SLOW = 30000, AFTER_SEND = 120000, AFTER_END = 8000;
  const MESSAGES = 40;
  const ASKED = new Set(["waiting", "action", "review"]);

  let view = null; // {path, revision, box, list, threads, timer, hot, ctx, banner}
  let pane = null; // the conversation beside the note; survives redraws of the note
  const chosen = new Map(); // note path -> the thread its pane shows ("" = a new conversation)
  const drafts = new Map(); // note path -> unsent text
  const noLive = new Set(); // threads without a live view (chat threads)

  const enc = encodeURIComponent;
  const isOpen = () => Boolean(pane);
  const item = () => (view && chosen.get(view.path)) || "";
  const trayId = (path) => `note:${path}`;

  // The header button. *ctx.ask()* opens or closes the pane.
  function button(ctx) {
    return h("button", { type: "button", class: "btn note-ask-btn" + (pane ? " on" : ""),
      "aria-pressed": pane ? "true" : "false", text: L().ask, onclick: () => ctx.ask() });
  }

  // Called by the viewer each time it shows a note: the box above the note's content.
  function attach(note, host, ctx) {
    const same = view && view.path === note.path ? view : null;
    if (view) clearTimeout(view.timer);
    const box = h("div", { class: "note-ask" });
    view = { path: note.path, revision: note.revision, box, list: h("div", { class: "note-ask-threads" }),
      threads: same ? same.threads : [], timer: null, hot: same ? same.hot : 0, ctx, banner: null };
    box.append(view.list);
    host.prepend(box);
    if (pane) {
      pane.banner.replaceChildren();
      if (!same) fillPane();
    }
    drawThreads();
    poll();
  }

  function stop() {
    if (view) clearTimeout(view.timer);
    closePane();
    view = null;
  }

  function schedule() {
    if (!view) return;
    clearTimeout(view.timer);
    const fast = view.threads.some((t) => t.running) || Date.now() < view.hot;
    view.timer = setTimeout(poll, fast ? FAST : SLOW);
  }

  async function poll() {
    const mine = view;
    if (!mine) return;
    if (document.hidden) { schedule(); return; }
    await Promise.all([pollNote(mine), pollThread(mine)]);
    if (view === mine) schedule();
  }

  async function pollNote(mine) {
    try {
      const data = await api(`/workspace/note/threads?path=${enc(mine.path)}`);
      if (view !== mine) return;
      const ran = mine.threads.some((t) => t.running);
      mine.threads = data.threads || [];
      // The last words and the last edit may land just after the turn is reported over.
      if (ran && !mine.threads.some((t) => t.running)) mine.hot = Math.max(mine.hot, Date.now() + AFTER_END);
      drawThreads();
      if (data.revision && data.revision !== mine.revision) await changed(mine);
    } catch { /* the next poll tries again; the note itself is still on screen */ }
  }

  // The note changed on disk (the agent, or anyone else, wrote it).
  async function changed(mine) {
    if (!mine.ctx.editing()) { await mine.ctx.reload(); return; }
    if (mine.banner) return;
    const l = L();
    mine.banner = true;
    if (!pane) { toast(`${l.changed} ${l.changedKeep}`); return; } // saving shows the conflict
    pane.banner.replaceChildren(h("div", { class: "note-ask-banner", role: "status" },
      h("span", { text: `${l.changed} ${l.changedKeep}` }),
      h("button", { type: "button", class: "btn", text: l.reload, onclick: () => mine.ctx.reload() })));
  }

  // -- the list above the note, while the pane is closed --------------------------------------
  function drawThreads() {
    const l = L();
    const threads = view.threads;
    if (pane) drawTargets();
    if (!threads.length || pane) { view.list.replaceChildren(); return; }
    view.list.replaceChildren(h("div", { class: "note-ask-head dim", text: l.threads }),
      h("ul", {}, ...threads.map((t) => h("li", { class: t.running ? "running" : "" },
        t.running ? h("span", { class: "note-ask-run", text: `● ${l.running}` }) : null,
        h("span", { class: "note-ask-title", text: t.title }),
        h("button", { type: "button", class: "btn ghost small", text: l.more, onclick: () => openPane({ item: t.id }) }),
        h("a", { class: "btn ghost small", href: `#focus/${enc(t.id)}`, text: l.open })))));
  }

  // -- the pane -------------------------------------------------------------------------------
  /** Show the conversation beside the note. *item*: the thread to continue; *about*: the line
   *  the note was opened for. */
  function openPane({ item: id, about = null } = {}) {
    if (!view) return;
    if (id !== undefined) chosen.set(view.path, id);
    if (!pane) buildPane();
    fillPane(about);
    view.ctx.paneChanged(true);
    drawThreads();
    pane.area.focus({ preventScroll: true });
    pollThread(view);
  }
  function closePane() {
    if (!pane) return;
    keepDraft();
    pane.root.remove();
    pane = null;
    if (!view) return;
    view.ctx.paneChanged(false);
    drawThreads();
  }
  const toggle = (options) => { if (pane) closePane(); else openPane(options); };
  const keepDraft = () => { if (pane && pane.path) drafts.set(pane.path, pane.area.value); };

  function buildPane() {
    const l = L();
    const select = h("select", { class: "note-ask-target", "aria-label": l.target, onchange: () => {
      chosen.set(view.path, select.value);
      showThread();
    } });
    pane = { path: null, about: null, busy: false, select,
      link: h("a", { class: "btn ghost small", text: l.open }),
      banner: h("div", {}), about_box: h("div", { class: "note-ask-about", hidden: true }),
      msgs: h("div", { class: "msgs note-ask-msgs" }), live: h("div", { class: "note-ask-live", role: "status", hidden: true }),
      form: h("div", { class: "note-ask-slot" }), area: null, send: null };
    pane.root = h("aside", { class: "note-ask-pane", "aria-label": l.title },
      h("div", { class: "note-ask-top" }, h("div", { class: "note-ask-head", text: l.title }),
        h("button", { type: "button", class: "icon-btn note-ask-close", title: l.close, "aria-label": l.close, text: "✕", onclick: closePane })),
      h("div", { class: "note-ask-bar" }, select, pane.link),
      pane.banner, pane.msgs, pane.live, pane.about_box, pane.form);
    view.ctx.host().append(pane.root);
  }

  // Point the pane at the note on screen: its conversation, its unsent text, its files.
  function fillPane(about = null) {
    const l = L();
    const path = view.path;
    if (pane.path !== path) {
      keepDraft();
      pane.path = path;
      pane.about = null;
      const area = h("textarea", { class: "note-ask-text", rows: "3", placeholder: l.placeholder, "aria-label": l.title,
        onkeydown: (e) => { if (isSendKey(e)) { e.preventDefault(); submit(); } } });
      area.value = drafts.get(path) || "";
      const tray = h("div", { class: "paste-tray", hidden: true });
      pane.area = area;
      pane.send = h("button", { type: "submit", class: "btn primary", text: l.send });
      pane.form.replaceChildren(h("form", { class: "note-ask-compose", onsubmit: (e) => { e.preventDefault(); submit(); } },
        tray, area, h("div", { class: "note-ask-actions" }, window.ConsolePaste.button(trayId(path)), pane.send)));
      window.ConsolePaste.attach(area, trayId(path), tray);
    }
    if (about) pane.about = about;
    drawTargets();
    showThread();
  }

  function drawTargets() {
    const l = L();
    // Nothing chosen yet and an agent already at work on this note: show that conversation.
    if (!chosen.has(view.path) && !pane.about) {
      const running = view.threads.find((t) => t.running);
      if (running) { chosen.set(view.path, running.id); showThread(); }
    }
    const now = item();
    const options = [["", l.fresh], ...view.threads.map((t) => [t.id, `${t.running ? "● " : ""}${t.title}`])];
    if (now && !options.some(([id]) => id === now)) options.push([now, l.loading]);
    const sig = JSON.stringify([now, options]);
    if (pane.select.dataset.sig === sig) return; // an open menu stays open over a poll
    pane.select.dataset.sig = sig;
    pane.select.replaceChildren(...options.map(([id, text]) => h("option", { value: id, text })));
    pane.select.value = now;
  }

  // Another conversation is chosen: clear the old one's messages at once.
  function showThread() {
    const l = L();
    const id = item();
    pane.link.hidden = !id;
    if (id) pane.link.setAttribute("href", `#focus/${enc(id)}`);
    if (pane.msgs.dataset.item !== id) {
      pane.msgs.dataset.item = id;
      pane.msgs.replaceChildren(h("div", { class: "empty", text: id ? l.loading : l.hint }));
      pane.live.hidden = true;
    }
    drawAbout();
    if (id) pollThread(view);
  }

  // The line a new conversation is about: named to the agent, and one click away in the note.
  function drawAbout() {
    const l = L();
    const show = Boolean(pane.about && !item());
    pane.about_box.hidden = !show;
    if (!show) { pane.about_box.replaceChildren(); return; }
    pane.about_box.replaceChildren(
      h("button", { type: "button", class: "note-ask-about-text", title: l.jump, onclick: () => view.ctx.showTarget() },
        h("span", { class: "dim", text: `${l.about}: ` }), view.ctx.plain(pane.about)),
      h("button", { type: "button", class: "icon-btn", title: l.drop, "aria-label": l.drop, text: "✕",
        onclick: () => { pane.about = null; drawAbout(); } }));
  }

  async function pollThread(mine) {
    const id = item();
    if (!pane || !id || view !== mine) return;
    try {
      const [data, live] = await Promise.all([
        api(`/items/${enc(id)}/messages?limit=${MESSAGES}`),
        noLive.has(id) ? null : api(`/items/${enc(id)}/live`).catch(() => { noLive.add(id); return null; }),
      ]);
      if (!pane || view !== mine || item() !== id) return;
      drawMessages(data.messages || []);
      drawLive(id, live);
    } catch { /* the next poll tries again */ }
  }

  function drawMessages(messages) {
    // Buttons on a message act on the conversation open in the list, so they stay there (↗).
    const shown = messages.filter((m) => m.kind !== "activity").map((m) => ({ ...m, actions: [] }));
    const box = pane.msgs;
    const end = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    box.querySelector(":scope > .empty")?.remove();
    syncMessages(box, shown, new Set());
    window.ConsoleLive?.linkFiles();
    if (end || !box.dataset.drawn || box.dataset.drawn !== box.dataset.item) box.scrollTop = box.scrollHeight;
    box.dataset.drawn = box.dataset.item;
  }

  function drawLive(id, data) {
    const l = L();
    const thread = view.threads.find((t) => t.id === id);
    const running = Boolean((data && data.running) || (thread && thread.running));
    const acts = (data && data.live && data.live.activities) || [];
    const last = acts[acts.length - 1];
    const asked = !running && thread && ASKED.has(thread.status);
    pane.live.hidden = !running && !asked;
    pane.live.classList.toggle("asked", Boolean(asked));
    pane.live.textContent = asked ? `❓ ${l.answer}`
      : `● ${l.working}${last ? ` ${last.title}${last.detail ? ` — ${last.detail}` : ""}` : ""}`;
    if (running) view.hot = Math.max(view.hot, Date.now() + AFTER_END);
  }

  async function submit() {
    const mine = view, box = pane;
    if (!mine || !box || box.busy) return;
    const l = L();
    const path = mine.path;
    const text = box.area.value.trim();
    const files = window.ConsolePaste.ready(trayId(path));
    if (files === null) { toast(l.uploading); return; }
    if (!text && !files.length) { toast(l.empty); box.area.focus(); return; }
    // The agent reads the file, so it must see what is on screen.
    if (mine.ctx.dirty()) { toast(l.saveFirst); return; }
    if (mine.ctx.editing()) mine.ctx.stopEditing();
    const id = item();
    const area = box.area;
    box.busy = true;
    box.send.disabled = true;
    box.send.textContent = l.sending;
    try {
      const post = await window.ConsolePaste.prepareText(text, files);
      const result = await api("/workspace/note/ask", { method: "POST", body: { path, revision: mine.revision, text: post.text,
        ...(id ? { item: id } : box.about ? { about: box.about } : {}), ...(post.files.length ? { files: post.files } : {}) } });
      // Words typed while it was being sent are the next message, not this one.
      if (area.value.trim() === text) area.value = "";
      drafts.delete(path);
      window.ConsolePaste.clear(trayId(path));
      const started = result && result.item && result.item.id;
      if (started) chosen.set(path, started);
      if (!view || view.path !== path) return;
      view.hot = Date.now() + AFTER_SEND;
      if (pane) { drawTargets(); showThread(); }
      poll();
    } catch (err) {
      toast(err.message);
    } finally {
      box.busy = false;
      box.send.disabled = false;
      box.send.textContent = l.send;
    }
  }

  return { button, attach, open: openPane, toggle, stop, isOpen, refresh: poll };
})();
