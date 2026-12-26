// One-tap cards on the secretary home (#1828): the things that need the person but carry no
// decision request, each turned into a card the person answers with one tap.
//   🏁 Completion candidates — "✓ Complete" / "Keep going" (with an optional note)
//   📭 Waiting without a request, ⏸ Stopped threads — "▶ Continue" / "✓ Complete" / "Later"
//      (to the end of the list) / "Hold" (until tomorrow) and a free-text instruction
//   🧭 Goals that need you now — the first section of the Goals board, drawn by its own widgets
//      and answered by its own actions (ADR-0051)
//   🎯 Goal tasks nobody started — "▶ Have AI start it" (the goals dashboard's /workspace/run),
//      "📝 Open the note" (at the task, with the AI beside it) and "✓ Complete"
// Which items get a card is decided by the server without a model (secretary.py, ADR-0024).
// The card quotes the first lines of the agent's last message verbatim — never a summary —
// read for the cards on screen only. Every button calls an endpoint the Console already has:
// the reply, the finish (finish.js), the item PATCH for Later and Hold, and /workspace/run.
// Loaded before secretary.js, which calls blocks() from its rows().
"use strict";

window.ConsoleSecretaryQuick = (() => {
  const STRINGS = {
    en: {
      windows: { overdue: "Overdue", today: "Today", week: "Next 7 days", later: "Later or undated" },
      candidates: "🏁 Finished? Confirm", unexplained: "📭 Waiting on you, without a request",
      idle: "⏸ Stopped — what next?", goals: "🎯 Goal tasks",
      unexplained_note: "The agent did not write what it needs. Its last words are below.",
      idle_note: "The agent ended its turn without saying whose move it is.",
      complete: "✓ Complete", keep: "Keep going", keep_ph: "Optional: what is still missing…",
      cont: "▶ Continue", later: "⏬ Later", hold: "⏸ Hold until tomorrow", own: "✏️ Other instruction", own_ph: "Tell the agent what to do…",
      send: "Send", start: "▶ Have AI start it", note: "📝 Open the note",
      note_hint: "Edit the note yourself, or tell the AI beside it what happened", open: "Open the thread",
      continue_text: "Please continue.", keep_text: (note) => `Not finished yet. ${note || "Please continue."}`,
      later_done: "Moved to the end of the list", hold_done: "On hold until tomorrow 9:00", started: "Started — an agent is on it",
      sent: "Sent — the agent carries on", loading: "Loading the last message…", no_text: "(no text in the last message)",
      show_more: (n) => `Show ${n} more`, goal: (t) => `Goal: ${t}`, last: "Last message:",
      status: { waiting: "❓ asked you", action: "📋 only you can do it", review: "👀 to review", error: "⚠️ failed" },
    },
    ja: {
      windows: { overdue: "期限超過", today: "今日", week: "明日から7日以内", later: "それ以降・期限なし" },
      candidates: "🏁 終わった？確認だけ", unexplained: "📭 説明のない依頼",
      idle: "⏸ 止まっているスレッド — 次はどうする？", goals: "🎯 目標のタスク",
      unexplained_note: "AIが判断依頼書を書いていません。最後の発言の冒頭を載せています。",
      idle_note: "AIが「誰の番か」を言わずに止まりました。",
      complete: "✓ 完了にする", keep: "まだ続ける", keep_ph: "一言添えるなら（足りないこと）…",
      cont: "▶ 続けて", later: "⏬ 後回し", hold: "⏸ 明日まで保留", own: "✏️ 別の指示", own_ph: "AIへの指示を書く…",
      send: "送る", start: "▶ AIに始めさせる", note: "📝 ノートを開いて直す",
      note_hint: "自分で書き直すか、横の AI に状況を伝えて直してもらえます", open: "元のスレッドを開く",
      continue_text: "続けてください。", keep_text: (note) => `まだ完了ではありません。${note || "続けてください。"}`,
      later_done: "一覧の最後に回しました", hold_done: "明日 9:00 まで保留にしました", started: "AIが始めました",
      sent: "送りました — AIが続きを進めます", loading: "最後の発言を読み込み中…", no_text: "（最後の発言に本文がありません）",
      show_more: (n) => `ほか ${n} 件を表示`, goal: (t) => `目標：${t}`, last: "最後の発言：",
      status: { waiting: "❓ AIが質問中", action: "📋 本人しかできない作業", review: "👀 確認待ち", error: "⚠️ 失敗" },
    },
  };
  const S = () => STRINGS[document.documentElement.lang === "ja" ? "ja" : "en"];
  const FIRST = 3;
  const EXCERPT_LINES = 5;
  const EXCERPT_CHARS = 400;
  const GOALS_TTL_MS = 120000;

  const showAll = new Set();
  const writing = new Set();
  const drafts = {};
  // Cards already answered here, until the board moves the item: key -> what was done.
  const done = new Map();
  const busy = new Set();

  // -- the agent's last words, verbatim ---------------------------------------------------
  const excerpts = new Map(); // `${id}|${since}` -> text | null (none) | undefined (loading)
  function cut(text) {
    const lines = String(text || "").split("\n").map((l) => l.trimEnd()).filter((l) => l.trim());
    let out = lines.slice(0, EXCERPT_LINES).join("\n");
    if (out.length > EXCERPT_CHARS) out = `${out.slice(0, EXCERPT_CHARS)}…`;
    else if (lines.length > EXCERPT_LINES) out += "\n…";
    return out;
  }
  function lastAgentText(messages) {
    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i];
      if (m.kind !== "agent") continue;
      const text = m.content || (m.embeds || []).map((e) => [e.title, e.description].filter(Boolean).join("\n")).join("\n");
      if (text && text.trim()) return text;
    }
    return null;
  }
  async function loadExcerpt(entry) {
    const key = `${entry.id}|${entry.since || ""}`;
    if (excerpts.has(key)) return;
    excerpts.set(key, undefined);
    try {
      const got = await api(`/items/${encodeURIComponent(entry.id)}/messages?limit=6`);
      const text = lastAgentText(got.messages || []);
      excerpts.set(key, text ? cut(text) : null);
    } catch (err) {
      console.warn("secretary: last message not read", err);
      excerpts.set(key, null);
    }
    render();
  }
  function excerptBlock(entry) {
    const s = S();
    const key = `${entry.id}|${entry.since || ""}`;
    if (!excerpts.has(key)) loadExcerpt(entry);
    const text = excerpts.get(key);
    return h("div", { class: "sq-excerpt" }, h("span", { class: "dim", text: s.last }),
      h("div", { class: "sq-quote" + (text ? "" : " dim"), text: text === undefined ? s.loading : text || s.no_text }));
  }

  // -- the buttons: existing endpoints only -----------------------------------------------
  async function act(key, label, work, button) {
    if (busy.has(key)) return;
    busy.add(key);
    if (button) button.disabled = true;
    // Back to the top once the card is answered (secretary.js, toTop).
    const sec = window.ConsoleSecretary;
    const scroller = sec ? sec.scrollerOf(button) : null;
    try {
      const message = await work();
      if (message === false) { if (button) button.disabled = false; return; }
      if (!key.startsWith("goal:")) done.set(key, label);
      writing.delete(key);
      delete drafts[key];
      if (message) toast(message);
      render();
      if (sec) sec.toTop(scroller);
      await refresh();
    } catch (err) {
      toast(err.message);
      if (button) button.disabled = false;
    } finally { busy.delete(key); }
  }
  const reply = (entry, text) => api(`/items/${encodeURIComponent(entry.id)}/reply`, { method: "POST", body: { text } })
    .then(() => S().sent);
  const finish = (entry) => window.ConsoleFinish.finish(entry.id);
  function tomorrowNine() {
    const d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1, 9, 0);
  }
  const hold = (entry) => api(`/items/${encodeURIComponent(entry.id)}`, { method: "PATCH",
    body: { snoozed_until: tomorrowNine().toISOString() } }).then(() => S().hold_done);
  // Later handles nothing: the card stays in its list, last, so it is not marked as done.
  async function later(entry, button) {
    button.disabled = true;
    try {
      await api(`/items/${encodeURIComponent(entry.id)}`, { method: "PATCH", body: { later: true } });
      toast(S().later_done);
      await refresh();
    } catch (err) { toast(err.message); } finally { button.disabled = false; }
  }

  function textForm(key, placeholder, submit) {
    const s = S();
    const input = h("textarea", { class: "sec-reply sq-reply", rows: "3", maxlength: "4000", placeholder, "aria-label": placeholder,
      oninput: (e) => { drafts[key] = e.target.value; } });
    input.value = drafts[key] || "";
    const send = h("button", { type: "submit", class: "btn primary", text: s.send });
    const form = h("form", { class: "sec-form", onsubmit: (e) => { e.preventDefault(); submit(input.value.trim(), send); } }, input, send);
    input.addEventListener("keydown", (e) => { if (isSendKey(e)) { e.preventDefault(); form.requestSubmit(); } });
    return form;
  }
  function toggle(key, label) {
    return h("button", { type: "button", class: "chip", "aria-expanded": writing.has(key) ? "true" : "false",
      onclick: () => { if (writing.has(key)) writing.delete(key); else writing.add(key); render(); }, text: label });
  }

  // -- one card ---------------------------------------------------------------------------
  function shell(kind, key, entry, ...children) {
    const s = S();
    const head = h("div", { class: "sec-meta" },
      entry.status ? h("span", { class: "tag", text: s.status[entry.status] || entry.status }) : null,
      entry.since ? h("span", { class: "dim", text: rel(entry.since) }) : null,
      entry.id ? h("button", { type: "button", class: "guide-link sec-thread", title: s.open, onclick: () => openItem(entry.id),
        text: `↗ ${s.open}` }) : null);
    const finished = done.get(key);
    return h("li", { class: `sec-card sq-card sq-${kind}` + (finished ? " sent" : ""), "data-keep": key, "data-item-id": entry.id || "" },
      head, ...(finished ? [h("div", { class: "sec-sent", text: `✅ ${finished}` })] : children));
  }

  function candidateCard(entry) {
    const s = S();
    const key = `candidate:${entry.id}`;
    return shell("candidate", key, entry,
      h("h3", { class: "sec-title", text: `🏁 ${entry.title || entry.id}` }), excerptBlock(entry),
      h("div", { class: "sec-buttons" },
        h("button", { type: "button", class: "btn primary sq-complete", text: s.complete,
          onclick: (e) => act(key, s.complete, () => finish(entry), e.currentTarget) }),
        toggle(key, s.keep)),
      writing.has(key) ? textForm(key, s.keep_ph, (note, b) => act(key, s.keep, () => reply(entry, s.keep_text(note)), b)) : null);
  }

  function stoppedCard(kind, entry) {
    const s = S();
    const key = `${kind}:${entry.id}`;
    return shell(kind, key, entry,
      h("h3", { class: "sec-title", text: entry.title || entry.id }), excerptBlock(entry),
      h("div", { class: "sec-buttons" },
        h("button", { type: "button", class: "btn primary sq-continue", text: s.cont,
          onclick: (e) => act(key, s.cont, () => reply(entry, s.continue_text), e.currentTarget) }),
        h("button", { type: "button", class: "btn sq-complete", text: s.complete,
          onclick: (e) => act(key, s.complete, () => finish(entry), e.currentTarget) }),
        h("button", { type: "button", class: "btn sq-later", text: s.later,
          onclick: (e) => later(entry, e.currentTarget) }),
        h("button", { type: "button", class: "btn sq-hold", text: s.hold,
          onclick: (e) => act(key, s.hold, () => hold(entry), e.currentTarget) }),
        toggle(key, s.own)),
      writing.has(key) ? textForm(key, s.own_ph, (text, b) => { if (text) act(key, s.own, () => reply(entry, text), b); }) : null);
  }

  // -- goal tasks: the goals dashboard's data and its "run" endpoint ----------------------
  let goals = null;
  let goalsAt = 0;
  let goalsLoading = false;
  async function loadGoals() {
    if (goalsLoading || Date.now() - goalsAt < GOALS_TTL_MS) return;
    goalsLoading = true;
    try {
      goals = (await api("/goals")).goals || [];
    } catch (err) {
      console.warn("secretary: goals not read", err);
      goals = [];
    } finally { goalsLoading = false; goalsAt = Date.now(); }
    render();
  }
  // -- the goals that need the person now: the Goals board's own section ------------------
  let attention = null;
  let attentionAt = "";
  let attentionLoading = false;
  async function loadAttention() {
    const lang = document.documentElement.lang;
    const due = `${lang}:${Math.floor(Date.now() / GOALS_TTL_MS)}`;
    if (attentionLoading || attentionAt === due) return;
    attentionLoading = true;
    attentionAt = due;
    try {
      attention = (await api("/goals/attention?lang=" + lang)).board;
    } catch (err) {
      console.warn("secretary: goals needing attention not read", err);
      attention = null;
    } finally { attentionLoading = false; }
    render();
  }
  async function reloadAttention() {
    attentionAt = "";
    await loadAttention();
  }
  function attentionBlock() {
    const found = attention?.sections?.[0];
    if (!found) return null;
    const ctx = {
      ...window.ConsoleBoardLive.context("goals-preview", attention.actions || []),
      filtered: new Map(), isFolded: () => false, isOpen: () => false, detailOf: () => false,
      toggle: () => {}, fold: () => {}, openDetail: () => {}, showsMore: () => false, toggleMore: () => {},
    };
    // The heading is this list's own, so the section is drawn without its title.
    const root = h("div", { class: "page-board sq-attention" });
    window.ConsoleBoards.sync(root, window.ConsoleBoardWidgets.sections([{ ...found, title: "" }], ctx));
    return h("li", { class: "sec-block sq-block sq-block-attention" },
      h("div", { class: "sec-head", text: `🧭 ${found.title}` }), root);
  }
  function goalTasks() {
    const out = [];
    const seen = new Set();
    for (const goal of goals || []) {
      if (goal.state !== "active") continue;
      for (const task of goal.tasks?.list || []) {
        const id = task.path + ":" + task.line;
        if (seen.has(id) || (task.thread && task.role !== "owner")) continue;
        seen.add(id);
        out.push({ goal, task });
      }
    }
    return out;
  }
  function goalCard({ goal, task }) {
    const s = S();
    const key = `goal:${task.path}:${task.line}:${task.revision}`;
    const label = window.ConsoleWorkspace.taskAction(task.text, s.start);
    const ref = { path: task.path, line: task.line, revision: task.revision };
    return shell("goal", key, {},
      h("h3", { class: "sec-title", text: `🎯 ${task.text.replace(/\s*<!--.*?-->/g, "")}` }),
      h("div", { class: "sec-context dim", text: [s.goal(goal.title), task.name, task.due].filter(Boolean).join(" · ") }),
      h("div", { class: "sec-buttons" },
        task.thread ? h("button", { type: "button", class: "btn", text: "🧑 " + s.open,
          onclick: () => openItem(task.thread) }) :
        h("button", { type: "button", class: "btn primary sq-start", text: label,
          onclick: (e) => act(key, label, async () => {
            await api("/workspace/run", { method: "POST", body: { ...ref, goal: goal.id } });
            goalsAt = 0;
            await loadGoals();
            return s.started;
          }, e.currentTarget) }),
        task.file ? h("button", { type: "button", class: "btn sq-note", text: s.note, title: s.note_hint,
          onclick: () => window.ConsoleNotes.open(`02_Contexts/${task.path}/${task.file}`, task.line, { text: task.text, talk: true }) }) : null,
        // Whoever's move it was, the person can know that it is already done.
        h("button", { type: "button", class: "btn sq-task-done", text: s.complete,
          onclick: (e) => act(key, s.complete, async () => {
            await api("/workspace/tasks", { method: "PATCH", body: { ...ref, done: true } });
            goalsAt = 0;
            await loadGoals();
          }, e.currentTarget) })));
  }
  // A note was edited or updated in the viewer: its tasks may be other ones now.
  window.addEventListener("console-note-changed", () => { goalsAt = 0; if (goals) loadGoals(); });

  // -- the blocks -------------------------------------------------------------------------
  // Candidates can all be finished from the heading with bulk.js's own button (confirm, then
  // complete one by one, skipping any with a working or waiting child). It covers every card
  // the server sent, folded or not; its label counts exactly what it will complete.
  // The stopped threads go to the AI instead (tidy.js): all of them, not only the recent cards.
  function headAction(kind, entries) {
    if (kind === "idle") return window.ConsoleTidy?.button(window.ConsoleTidy.idleIds()) || null;
    if (kind !== "candidates") return null;
    return window.ConsoleBulk?.candidatesButton(entries.map((e) => e.id), "sq-all", null) || null;
  }

  function cardBlock(kind, heading, entries, more, draw, note) {
    if (!entries.length) return null;
    const s = S();
    const shown = showAll.has(kind) ? entries : entries.slice(0, FIRST);
    const hidden = entries.length - shown.length + (more || 0);
    const action = headAction(kind, entries);
    const head = action ? h("div", { class: "sec-head sq-head-row" }, h("span", { text: heading }), action)
      : h("div", { class: "sec-head", text: heading });
    return h("li", { class: `sec-block sec-${kind} sq-block sq-block-${kind}` }, head,
      note ? h("div", { class: "dim sec-note", text: note }) : null,
      h("ul", { class: "sec-cards" }, ...shown.map(draw)),
      hidden ? h("button", { type: "button", class: "guide-link sq-more", onclick: () => { showAll.add(kind); render(); },
        text: s.show_more(hidden) }) : null);
  }

  // The blocks secretary.js draws: candidates first (one tap closes them), then the waits and
  // the stops, then goal work nobody has begun.
  function blocks(sum) {
    const s = S();
    loadGoals();
    loadAttention();
    // A card the person acted on stays as "sent" until the board moves the item on.
    const live = new Set([...(sum.candidates || []), ...(sum.unexplained || []), ...(sum.idle || [])].map((e) => e.id));
    for (const key of [...done.keys()]) {
      const id = key.split(":")[1];
      if (!key.startsWith("goal:") && !live.has(id)) done.delete(key);
    }
    const tasks = goalTasks();
    return [
      cardBlock("candidates", s.candidates, sum.candidates || [], sum.candidates_more, candidateCard),
      cardBlock("unexplained", s.unexplained, sum.unexplained || [], sum.unexplained_more,
        (e) => stoppedCard("unexplained", e), s.unexplained_note),
      cardBlock("idle", s.idle, sum.idle || [], sum.idle_more, (e) => stoppedCard("idle", e), s.idle_note),
      attentionBlock(),
      ...Object.entries(s.windows).map(([period, name]) =>
        cardBlock("goals-" + period, s.goals + " · " + name,
          tasks.filter(({ task }) => (task.window || "later") === period), 0, goalCard)),
    ].filter(Boolean);
  }

  const candidateIds = (sum) => new Set((sum.candidates || []).map((e) => e.id));

  return { blocks, reloadAttention, candidateIds, cut, lastAgentText, strings: () => S() };
})();
