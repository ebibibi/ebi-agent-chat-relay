// 🤖 "Let the AI check and complete" (#2515): one press hands the stopped threads or the
// completion candidates on screen to a model, which reads how each one ended. The server
// (console/tidy.py) completes the ones with nothing left and says what is left in the others;
// this file is the button, the progress and the result.
// The button sits beside a list of candidates (bulk.js) and on the stopped threads (bulk.js in
// the list, secquick.js on the secretary home). It is hidden where no model can be asked.
// Loaded before app.js, which calls onBoard() from refresh().
"use strict";

window.ConsoleTidy = (() => {
  const POLL_MS = 2000;
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    start: (n) => `🤖 AIが確認して完了（${n}件）`, working: (d, n) => `🤖 確認中 ${d}/${n}`, last: (n) => `📋 AIの指摘 ${n}件`,
    ask: (n) => `🤖 AIが${n}件の終わり方を読みます。\n\n・やり残しが無いものは完了にします（あとで戻せます）\n・やり残しがありそうなものは、完了にせず理由を一覧にします\n・迷ったものは完了にしません`,
    heading: "🤖 AIの確認結果", close: "閉じる", stop: "ここで止める", stopping: "止めています…",
    progress: (d, n) => `${n}件中 ${d}件を確認`, running: "閉じても裏で続きます。",
    stopped: "途中で止めました。残りは確認していません。", interrupted: "再起動などで途中で終わりました。残りは確認していません。",
    attention: "👀 やり残しがありそう", unsure: "❔ 判断できなかった", blocked: "⏳ まだ完了にできない", closed: "✅ 完了にした",
    next: "次の一手", cont: "▶ AIに続けさせる", done: "✓ 完了にする", undo: "↩ 戻す", undo_all: "↩ すべて戻す",
    undo_ask: (n) => `完了にした${n}件をすべて元に戻しますか？`, sent: "送りました。AIが続きを進めます",
    clean: "🎉 指摘はありません", cont_text: (left) => `続けてください。${left ? `残っていること：${left}` : ""}`,
    codes: { running: "AIが作業中", decision: "回答待ちの判断・確認がある", wait: "自動再開を待っている", children: "終わっていない子スレッドがある",
      notes: "ノートの変更がまだ保存先に入っていない", reply_draft: "顧客への返信の下書き（完了は本人だけ）", pinned: "ピン留めしている",
      changed: "確認中に動きがあった", empty: "読める会話がない", no_answer: "AIから回答がなかった", failed: "確認中にエラーが起きた" },
  } : {
    start: (n) => `🤖 Let the AI check and complete (${n})`, working: (d, n) => `🤖 Checking ${d}/${n}`, last: (n) => `📋 ${n} noted by the AI`,
    ask: (n) => `🤖 The AI reads how ${n} thread${n === 1 ? "" : "s"} ended.\n\n- Nothing left: completed (you can reopen it)\n- Something left: kept open and listed with the reason\n- In doubt: kept open`,
    heading: "🤖 What the AI found", close: "Close", stop: "Stop here", stopping: "Stopping…",
    progress: (d, n) => `${d} of ${n} checked`, running: "It carries on when you close this.",
    stopped: "Stopped early. The rest was not checked.", interrupted: "Ended early, for example by a restart. The rest was not checked.",
    attention: "👀 Something may be left", unsure: "❔ Could not tell", blocked: "⏳ Cannot be completed yet", closed: "✅ Completed",
    next: "Next", cont: "▶ Let the agent continue", done: "✓ Complete", undo: "↩ Reopen", undo_all: "↩ Reopen all",
    undo_ask: (n) => `Reopen all ${n} completed threads?`, sent: "Sent — the agent carries on",
    clean: "🎉 Nothing to point out", cont_text: (left) => `Please continue.${left ? ` Still left: ${left}` : ""}`,
    codes: { running: "the agent is working", decision: "a decision or review waits for you", wait: "waiting to resume automatically", children: "a child thread is not finished",
      notes: "its note changes are not in the notes folder yet", reply_draft: "a customer reply draft (only you complete it)", pinned: "pinned",
      changed: "something happened while it was read", empty: "no conversation to read", no_answer: "the AI gave no answer", failed: "an error occurred while checking" },
  };

  let available = false, run = null, asked = false, starting = false, stopping = false;
  let dialog = null, painted = "", timer = null;
  const handled = new Set(); // rows acted on here, until the next run
  const unfolded = new Set();

  const isOpen = (id) => ["idle", "candidate"].includes(state.byId.get(id)?.bucket);
  const running = () => run?.state === "running";
  const checked = () => run.threads.filter((t) => t.outcome !== "pending").length;
  // Pure apart from the board: what of a run still belongs in each section.
  function sections(threads, open = isOpen) {
    const left = (kind) => threads.filter((t) => t.outcome === kind && !handled.has(t.id) && open(t.id));
    return { attention: left("attention"), unsure: left("unsure"), blocked: left("blocked"),
      closed: threads.filter((t) => t.outcome === "closed" && !handled.has(t.id)) };
  }

  // -- the run --------------------------------------------------------------------------------
  function take(data) {
    const was = running();
    available = Boolean(data.available);
    run = data.run || null;
    if (!running()) stopping = false;
    clearTimeout(timer);
    if (running()) timer = setTimeout(poll, POLL_MS);
    paint();
    if (was && !running()) backgroundRefresh();
    else if (running()) window.ConsoleBulk?.toolbar();
  }
  async function poll() {
    try { take(await api("/tidy", { quiet: true })); }
    catch (err) {
      console.warn("tidy: progress not read", err);
      if (running()) { clearTimeout(timer); timer = setTimeout(poll, POLL_MS * 5); }
    }
  }
  async function start(ids) {
    if (starting) return;
    if (running()) { show(); return; }
    if (!window.confirm(L().ask(ids.length))) return;
    starting = true;
    try {
      const data = await api("/tidy", { method: "POST", body: { ids, lang: ja() ? "ja" : "en" } });
      handled.clear(); unfolded.clear();
      take(data);
      show();
      render();
    } catch (err) {
      toast(err.message);
      poll(); // another tab may have started one
    } finally { starting = false; }
  }
  async function stop() {
    stopping = true; paint(true);
    try { take(await api("/tidy", { method: "DELETE" })); }
    catch (err) { stopping = false; toast(err.message); paint(true); }
  }

  // -- acting on a result ---------------------------------------------------------------------
  async function act(rows, button, work) {
    button.disabled = true;
    try {
      for (const row of rows) { if (await work(row) === false) return; handled.add(row.id); }
    } catch (err) { toast(err.message); }
    finally { button.disabled = false; paint(true); await refresh(); paint(true); }
  }
  const item = (row) => `/items/${encodeURIComponent(row.id)}`;
  const reopen = (row) => api(`${item(row)}/reopen`, { method: "POST", body: {} });
  const proceed = (row) => api(`${item(row)}/reply`, { method: "POST", body: { text: L().cont_text(row.left) } })
    .then(() => toast(L().sent));
  const complete = (row) => window.ConsoleFinish.finish(row.id);

  // -- drawing --------------------------------------------------------------------------------
  const press = (text, cls, onclick) => h("button", { type: "button", class: `btn ${cls}`.trim(), text, onclick });
  function rowView(row) {
    const l = L(), why = row.left || (row.code && l.codes[row.code]) || row.reason;
    const on = (work) => (e) => act([row], e.currentTarget, work);
    return h("li", { class: `tidy-row is-${row.outcome}`, "data-item-id": row.id },
      h("button", { type: "button", class: "guide-link tidy-title", text: row.title, onclick: () => { hide(); openItem(row.id); } }),
      why ? h("p", { class: "tidy-why", text: why }) : null,
      row.next ? h("p", { class: "tidy-next", text: `${l.next}: ${row.next}` }) : null,
      h("div", { class: "tidy-actions" },
        row.outcome === "attention" ? press(l.cont, "primary tidy-continue", on(proceed)) : null,
        row.outcome === "attention" || row.outcome === "unsure" ? press(l.done, "tidy-complete", on(complete)) : null,
        row.outcome === "closed" ? press(l.undo, "tidy-reopen", on(reopen)) : null));
  }
  // What needs the person is open; what does not is one tap away.
  function section(kind, rows) {
    if (!rows.length) return null;
    const box = h("details", { class: `tidy-section tidy-${kind}`, open: kind === "attention" || unfolded.has(kind) },
      h("summary", { text: `${L()[kind]} (${rows.length})` }),
      kind === "closed" && rows.length > 1 ? press(L().undo_all, "tidy-reopen-all", (e) => {
        if (window.confirm(L().undo_ask(rows.length))) act(rows, e.currentTarget, reopen);
      }) : null,
      h("ul", {}, rows.map(rowView)));
    box.addEventListener("toggle", () => { box.open ? unfolded.add(kind) : unfolded.delete(kind); });
    return box;
  }
  function paint(force = false) {
    if (!dialog || !run) return;
    const l = L(), parts = sections(run.threads);
    const key = JSON.stringify([run.id, run.state, stopping, ja(), checked(), Object.values(parts).map((p) => p.map((t) => t.id))]);
    if (!force && key === painted) return; // a poll must not redraw what is being read
    painted = key;
    const top = dialog.scrollTop;
    const note = running() ? l.running : l[run.state];
    dialog.setAttribute("aria-label", l.heading);
    dialog.replaceChildren(...[
      h("button", { type: "button", class: "btn", text: l.close, onclick: hide }),
      h("h2", { text: l.heading }),
      h("p", { class: "tidy-progress", role: "status", text: l.progress(checked(), run.threads.length) }),
      running() ? h("progress", { max: run.threads.length, value: checked(), "aria-label": l.heading }) : null,
      typeof note === "string" ? h("p", { class: "dim tidy-note", text: note }) : null,
      running() ? h("button", { type: "button", class: "btn tidy-stop", disabled: stopping, text: stopping ? l.stopping : l.stop, onclick: stop }) : null,
      !running() && !parts.attention.length ? h("p", { class: "tidy-clean", text: l.clean }) : null,
      ...["attention", "unsure", "blocked", "closed"].map((kind) => section(kind, parts[kind])),
    ].filter(Boolean));
    dialog.scrollTop = top;
  }
  function show() {
    if (!run) return;
    if (!dialog) {
      dialog = h("dialog", { class: "handoff-dialog tidy-dialog" });
      // The list's own keys ("e" finishes the selected row) must not act behind the dialog.
      dialog.addEventListener("keydown", (e) => { if (e.key !== "Escape") e.stopPropagation(); });
      document.body.append(dialog);
    }
    paint(true);
    if (!dialog.open) dialog.showModal();
  }
  function hide() { dialog?.close(); }

  // `ids`: the threads that list shows. Null where there is nothing to press.
  function button(ids) {
    if (!available || !ids.length) return null;
    if (running()) return press(L().working(checked(), run.threads.length), "bulk-tidy", (e) => { e.stopPropagation(); show(); });
    const noted = run ? sections(run.threads).attention.length : 0;
    return h("span", { class: "tidy-buttons" },
      press(L().start(ids.length), "bulk-tidy", (e) => { e.stopPropagation(); start(ids); }),
      noted ? press(L().last(noted), "bulk-tidy-last", (e) => { e.stopPropagation(); show(); }) : null);
  }
  const idleIds = () => state.items.filter((i) => i.bucket === "idle" && i.thread_id && !i.running && !i.queued).map((i) => i.id);

  function onBoard() {
    if (!asked) { asked = true; poll().then(() => { if (available) render(); }); }
    if (dialog?.open) paint();
  }
  return { button, idleIds, onBoard, sections, show };
})();
