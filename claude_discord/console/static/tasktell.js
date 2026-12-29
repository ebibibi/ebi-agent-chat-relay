// "Tell the AI" on a Workspace task in Focus (focusws.js): one line about what should become of
// the task ("not my job, take it off my list"), with files if needed. The words start a thread
// about the note the task is written in (POST /workspace/note/ask with "task": true), and the
// agent updates the notes or answers. The person stays in the list: what they said, what the
// agent is doing and its answer show in a card of their own, because a task that was dealt with
// leaves the list. Loaded before focusws.js, which places these nodes.
"use strict";

window.ConsoleTaskTell = (() => {
  const L = () => document.documentElement.lang === "ja" ? {
    tell: "🤖 AIに伝える", hint: "このタスクをどうするか、AIに一言で指示する（ファイルも付けられます）",
    placeholder: "例：これは私の仕事ではないので、私のタスクから外して（Ctrl+Enter で送信）",
    send: "送信", sending: "送信中…", cancel: "やめる", empty: "AIに伝える内容を書いてください",
    uploading: "ファイルを送っています。少し待ってください", sent: "AIに伝えました。結果は「🤖 AIに伝えたこと」に出ます",
    head: "🤖 AIに伝えたこと", working: "● 作業中…", asked: "❓ あなたの返事を待っています", finished: "返事が届きました", failed: "⚠️ 途中で止まりました。会話を開いて確認してください",
    open: "💬 会話を開く", hide: "一覧から消す（会話は残ります）", files: "（添付ファイル）", no_next: "次のアクションが未設定",
  } : {
    tell: "🤖 Tell the AI", hint: "Say in a line what should become of this task (files can be attached)",
    placeholder: "For example: this is not my job, take it off my tasks (Ctrl+Enter sends)",
    send: "Send", sending: "Sending…", cancel: "Cancel", empty: "Write what the AI should do",
    uploading: "Still uploading the files. Try again in a moment", sent: "Sent. The result shows under \"🤖 Told the AI\"",
    head: "🤖 Told the AI", working: "● Working…", asked: "❓ Waiting for your answer", finished: "Answered", failed: "⚠️ It stopped with an error. Open the conversation to see why",
    open: "💬 Open conversation", hide: "Remove from this list (the conversation stays)", files: "(attached files)", no_next: "No next action yet",
  };
  const STORE = "wsTold", MAX_TOLD = 8, ANSWER_CHARS = 400, ASKED = new Set(["waiting", "action", "review"]);

  const open = new Set(); // rows whose box is open
  const drafts = new Map(); // row key -> unsent text
  const sending = new Set();
  const trayId = (key) => `task:${key}`;
  const redraw = () => { if (state.view === "focus") render(); };

  // -- the box on a row -----------------------------------------------------------------------
  // *task*: {where, path, file, text, raw, revision}. The key leaves the line number out: it
  // moves when the note is edited above the task, and the unsent words must not go with it.
  const keyOf = (task) => [task.where, task.path, task.file, task.raw || task.text || ""].join("|");

  function button(task) {
    const key = keyOf(task);
    return h("button", { type: "button", class: "btn ws-tell-btn", text: L().tell, title: L().hint,
      "aria-expanded": open.has(key) ? "true" : "false", onclick: () => {
        if (open.delete(key)) { redraw(); return; }
        open.add(key);
        redraw();
        [...document.querySelectorAll(".ws-tell")].find((f) => f.dataset.keep === `tell:${key}`)
          ?.querySelector("textarea").focus({ preventScroll: true });
      } });
  }

  function form(task) {
    const key = keyOf(task);
    if (!open.has(key)) return null;
    const l = L();
    const busy = sending.has(key);
    const area = h("textarea", { class: "ws-tell-text", rows: "3", placeholder: l.placeholder, "aria-label": l.hint,
      oninput: (e) => drafts.set(key, e.target.value),
      onkeydown: (e) => { if (isSendKey(e)) { e.preventDefault(); send(task, area, submit); } } });
    area.value = drafts.get(key) || "";
    area.readOnly = busy;
    const tray = h("div", { class: "paste-tray", hidden: true });
    const submit = h("button", { type: "submit", class: "btn primary", disabled: busy, text: busy ? l.sending : l.send });
    const node = h("form", { class: "ws-tell", "data-keep": `tell:${key}`,
      onsubmit: (e) => { e.preventDefault(); send(task, area, submit); } },
      tray, area, h("div", { class: "ws-tell-actions" }, window.ConsolePaste.button(trayId(key)),
        h("button", { type: "button", class: "btn ghost", text: l.cancel, onclick: () => { open.delete(key); redraw(); } }), submit));
    window.ConsolePaste.attach(area, trayId(key), tray);
    return node;
  }

  async function send(task, area, submit) {
    const l = L();
    const key = keyOf(task);
    if (sending.has(key)) return;
    const text = area.value.trim();
    const files = window.ConsolePaste.ready(trayId(key));
    if (files === null) { toast(l.uploading); return; }
    if (!text && !files.length) { toast(l.empty); area.focus(); return; }
    sending.add(key);
    submit.disabled = true;
    submit.textContent = l.sending;
    area.readOnly = true;
    try {
      const post = await window.ConsolePaste.prepareText(text, files);
      const about = task.raw || task.text;
      const result = await api("/workspace/note/ask", { method: "POST", body: {
        path: `02_Contexts/${task.path}/${task.file}`, text: post.text, task: true,
        ...(about ? { about } : {}), ...(task.revision ? { revision: task.revision } : {}),
        ...(post.files.length ? { files: post.files } : {}) } });
      open.delete(key);
      drafts.delete(key);
      window.ConsolePaste.clear(trayId(key));
      save([{ id: result.item.id, task: task.label || l.no_next, said: text || l.files }, ...told]);
      toast(l.sent);
      refresh();
    } catch (err) {
      toast(err.message); // the box keeps the words
    } finally {
      sending.delete(key);
      submit.disabled = false;
      submit.textContent = l.send;
      area.readOnly = false;
      redraw();
    }
  }

  // -- what was told, and what came of it -----------------------------------------------------
  // Kept for this browser tab, so a reload does not lose sight of it.
  let told = [];
  try {
    const kept = JSON.parse(sessionStorage.getItem(STORE) || "[]");
    if (Array.isArray(kept)) told = kept.filter((t) => t && typeof t.id === "string");
  } catch { /* unreadable: start empty */ }
  function save(next) {
    told = next.slice(0, MAX_TOLD);
    try { sessionStorage.setItem(STORE, JSON.stringify(told)); } catch { /* full or blocked: this page still has it */ }
  }
  const update = (id, fields) => save(told.map((t) => t.id === id ? { ...t, ...fields } : t));

  // The turn ended (or the thread moved again): read its answer, and the list the notes now give.
  async function follow(entry, sig) {
    update(entry.id, { sig });
    window.ConsoleFocusWorkspace.load(true);
    try {
      const data = await api(`/items/${encodeURIComponent(entry.id)}/messages?limit=6`);
      const answer = window.ConsoleSecretaryQuick.lastAgentText(data.messages || []);
      if (answer) update(entry.id, { answer: answer.trim().slice(0, ANSWER_CHARS) });
    } catch (err) {
      // Not retried here (every redraw would ask again): the conversation is one click away.
      console.warn("tasktell: answer not read", err);
    }
    redraw();
  }

  function toldNode(entry) {
    const l = L();
    const item = state.items.find((i) => i.id === entry.id);
    const working = item ? Boolean(item.running || item.queued) : !entry.sig;
    if (item && !working) {
      const sig = `${item.status}:${item.last_activity_at || ""}`;
      if (sig !== entry.sig) follow(entry, sig);
    }
    const asked = !working && item && ASKED.has(item.status);
    return h("li", { class: "ws-focus-item ws-told", "data-item": entry.id },
      h("div", { class: "ws-told-task dim", text: entry.task }),
      h("div", { class: "ws-focus-text", text: `「${entry.said}」` }),
      h("div", { class: "ws-told-state" + (asked ? " asked" : ""), role: "status", text: working ? l.working : asked ? l.asked : item?.status === "error" ? l.failed : l.finished }),
      !working && entry.answer ? h("div", { class: "ws-told-answer", text: entry.answer }) : null,
      h("div", { class: "ws-focus-actions" },
        h("button", { type: "button", class: "btn", text: l.open, onclick: () => openItem(entry.id) }),
        h("button", { type: "button", class: "btn ghost", text: "✕", title: l.hide, "aria-label": l.hide,
          onclick: () => { save(told.filter((t) => t.id !== entry.id)); redraw(); } })));
  }

  function card() {
    if (!told.length) return null;
    return h("li", { class: "ws-focus ws-focus-told" },
      h("div", { class: "group ws-focus-head", text: L().head }),
      h("ul", { class: "ws-focus-list" }, ...told.map(toldNode)));
  }

  return { button, form, card };
})();
