// "Ask AI" for the note open in the viewer (notes.js), and the threads that note started.
// The person writes what happened or what to change; the server starts a thread pinned to
// the Workspace entry holding the note and tells the agent which note (and which revision)
// it is about (POST /workspace/note/ask). A follow-up can go to a thread the note already
// started instead of a new one.
// While the note is open, its revision and its threads are polled (GET
// /workspace/note/threads): when the agent writes the note, the viewer reloads it — unless
// the person is editing it or typing a request, in which case it only says so.
"use strict";

window.ConsoleNoteAsk = (() => {
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    ask: "🤖 AIに頼む", title: "このノートについて AI に頼む",
    placeholder: "状況や、ノートをどう更新してほしいかを書いてください（Ctrl+Enter で送信）",
    send: "送信", cancel: "やめる", target: "送り先", fresh: "新しいスレッドで頼む", cont: "続けて頼む: ",
    sent: "AI に頼みました。ノートが書き換わったら自動で読み直します", threads: "🤖 このノートで動いたスレッド",
    running: "実行中", open: "↗ 開く", more: "追加で頼む", saveFirst: "保存していない変更があります。先に保存してから頼んでください",
    changed: "AI がこのノートを更新しました。", changedKeep: "編集中・入力中なので読み直していません。",
    reload: "読み直す", empty: "頼む内容を書いてください",
  } : {
    ask: "🤖 Ask AI", title: "Ask the AI about this note",
    placeholder: "Describe what happened or how the note should change (Ctrl+Enter sends)",
    send: "Send", cancel: "Cancel", target: "Send to", fresh: "Start a new thread", cont: "Continue: ",
    sent: "Sent to the AI. The note reloads by itself when it changes", threads: "🤖 Threads about this note",
    running: "running", open: "↗ Open", more: "Ask more", saveFirst: "You have unsaved changes. Save them before asking the AI",
    changed: "The AI updated this note.", changedKeep: "Not reloaded while you are editing or typing.",
    reload: "Reload", empty: "Write what you want done",
  };
  //: Poll quickly while a thread about the note is running (or was just asked), slowly otherwise.
  const FAST = 5000, SLOW = 30000, AFTER_SEND = 120000;

  let view = null; // {path, revision, box, list, composer, threads, timer, hot}

  // The header button. *ctx.editing()* tells whether the editor is open and dirty.
  function button(ctx) {
    return h("button", { type: "button", class: "btn note-ask-btn", text: L().ask, onclick: () => ctx.ask() });
  }

  // Called by the viewer each time it shows a note: the box above the note's content.
  function attach(note, host, ctx) {
    stop();
    const box = h("div", { class: "note-ask" });
    view = { path: note.path, revision: note.revision, box, list: h("div", { class: "note-ask-threads" }),
      composer: null, threads: [], timer: null, hot: 0, ctx, banner: null };
    box.append(view.list);
    host.prepend(box);
    poll();
    return view;
  }

  function stop() {
    if (view && view.timer) clearTimeout(view.timer);
    view = null;
  }

  function typing() {
    return Boolean(view && view.composer && view.composer.querySelector("textarea").value.trim());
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
    try {
      const data = await api(`/workspace/note/threads?path=${encodeURIComponent(mine.path)}`);
      if (view !== mine) return;
      mine.threads = data.threads || [];
      drawThreads();
      if (data.revision && data.revision !== mine.revision) changed(data.revision);
    } catch { /* the next poll tries again; the note itself is still on screen */ }
    schedule();
  }

  // The note changed on disk (the agent, or anyone else, wrote it).
  function changed(revision) {
    if (view.ctx.editing() || typing()) {
      if (view.banner) return;
      const l = L();
      if (!view.box.isConnected) {
        // The editor replaced the note (and this box): say it once; saving shows the conflict.
        view.banner = true;
        toast(`${l.changed} ${l.changedKeep}`);
        return;
      }
      view.banner = h("div", { class: "note-ask-banner", role: "status" },
        h("span", { text: `${l.changed} ${l.changedKeep}` }),
        h("button", { type: "button", class: "btn", text: l.reload, onclick: () => view.ctx.reload() }));
      view.box.prepend(view.banner);
      return;
    }
    view.revision = revision;
    view.ctx.reload();
  }

  function drawThreads() {
    const l = L();
    const threads = view.threads;
    if (!threads.length) { view.list.replaceChildren(); return; }
    view.list.replaceChildren(h("div", { class: "note-ask-head dim", text: l.threads }),
      h("ul", {}, ...threads.map((t) => h("li", { class: t.running ? "running" : "" },
        t.running ? h("span", { class: "note-ask-run", text: `● ${l.running}` }) : null,
        h("span", { class: "note-ask-title", text: t.title }),
        h("button", { type: "button", class: "btn ghost small", text: l.more, onclick: () => compose(t.id) }),
        h("a", { class: "btn ghost small", href: `#focus/${encodeURIComponent(t.id)}`, text: l.open })))));
  }

  // Open the request box (*item*: preselect a thread to continue).
  function compose(item = "") {
    if (!view) return;
    const l = L();
    if (!view.composer) {
      const area = h("textarea", { class: "note-ask-text", rows: "4", placeholder: l.placeholder, "aria-label": l.title });
      const select = h("select", { class: "note-ask-target", "aria-label": l.target });
      const send = h("button", { type: "button", class: "btn primary", text: l.send });
      const cancel = h("button", { type: "button", class: "btn", text: l.cancel, onclick: () => { view.composer.remove(); view.composer = null; } });
      view.composer = h("div", { class: "note-ask-compose" }, h("div", { class: "note-ask-head", text: l.title }), area,
        h("div", { class: "note-ask-bar" }, h("label", { class: "dim" }, `${l.target} `, select), send, cancel));
      area.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); submit(); }
      });
      send.addEventListener("click", submit);
      view.box.append(view.composer);
    }
    const select = view.composer.querySelector("select");
    select.replaceChildren(h("option", { value: "", text: l.fresh }),
      ...view.threads.map((t) => h("option", { value: t.id, text: `${l.cont}${t.title}` })));
    select.value = item;
    const area = view.composer.querySelector("textarea");
    area.focus();
    view.composer.scrollIntoView({ block: "nearest" });
  }

  async function submit() {
    const mine = view;
    if (!mine || !mine.composer) return;
    const area = mine.composer.querySelector("textarea");
    const send = mine.composer.querySelector(".btn.primary");
    const text = area.value.trim();
    if (!text) { toast(L().empty); area.focus(); return; }
    const item = mine.composer.querySelector("select").value;
    send.disabled = true;
    try {
      await api("/workspace/note/ask", { method: "POST",
        body: { path: mine.path, revision: mine.revision, text, ...(item ? { item } : {}) } });
      if (view !== mine) return;
      mine.composer.remove();
      mine.composer = null;
      mine.hot = Date.now() + AFTER_SEND;
      toast(L().sent);
      poll();
    } catch (err) {
      toast(err.message);
    } finally {
      send.disabled = false;
    }
  }

  return { button, attach, compose, stop, refresh: poll, saveFirst: () => L().saveFirst };
})();
