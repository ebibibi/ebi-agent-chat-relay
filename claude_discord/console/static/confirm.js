// Confirming completion candidates one at a time (#2350): the agent says 🏁, the person reads
// how the conversation ended and finishes it, and the next one is already on screen.
// Route: #confirm. Opened from the buttons beside "Complete all candidates" (bulk.js).
//
// A card is a candidate together with the candidate children that finish with it; the rule for
// what may be finished is bulk.js candidateTargets(), the finish itself is finish.js. Completing
// moves on at once and is saved in the background, in order; one that fails comes back at the
// end of the queue with its error. The Workspace handoff that finish.js asks about in a dialog
// is shown on the card instead, so nothing interrupts the run.
// Loaded before app.js, which calls onBoard() from refresh() and asks isOpen() for the address.
"use strict";

window.ConsoleConfirm = (() => {
  const HASH = "#confirm";
  const FIRST_PAGE = 12, MORE = 50, AHEAD = 2;
  const SETTLE_MS = 15_000; // our own finish or reply landing is not news about the thread
  const GUARD_MS = 350; // a double click must not finish the card that just appeared
  const SWIPE_PX = 90;
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    heading: "🏁 完了の確認", close: "閉じる", progress: (left, done) => `残り ${left}件 ・ 完了 ${done}件`,
    saving: (n) => `保存中 ${n}件`, complete: "完了にする", family: (n) => `親子${n}件を完了`, later: "あとで", keep: "まだ続ける",
    undo: "1つ戻す", asked: "依頼", loading: "読み込み中…", failed: "会話を読み込めませんでした", retry: "再読み込み",
    empty: "（会話の本文がありません）", earlier: "これより前のやり取りを表示", open: "スレッドを開く",
    asks: "❓ 最後に質問やお願いが残っているかもしれません",
    todos: (n) => `☐ 関連する未完了のTODOが${n}件あります`, children: (n) => `一緒に完了する子スレッド ${n}件`,
    error: (e) => `⚠️ 完了にできませんでした: ${e}`, gone: "このスレッドは完了候補ではなくなりました",
    keep_ph: "足りないこと・次にしてほしいこと（空なら「続けてください」）", send: "AIに送る", cancel: "やめる",
    keep_text: (note) => `まだ完了ではありません。${note || "続けてください。"}`,
    sent: "送りました。AIが続きを進めます", undone: "完了を取り消しました",
    finished: "🎉 確認が終わりました", none: "確認する完了候補はありません",
    result: (c) => `完了 ${c.complete}件 ・ まだ続ける ${c.keep}件 ・ あとで ${c.later}件`,
    blocked: (n) => `子スレッドが作業中・判断待ちの${n}件は、ここには出していません。`, again: (n) => `「あとで」の${n}件をもう一度見る`,
    keys: "→ 完了 ・ ↓ あとで ・ ← まだ続ける ・ Z 1つ戻す ・ O 開く ・ Esc 閉じる", start: "🃏 1件ずつ確認して完了",
  } : {
    heading: "🏁 Confirm finished work", close: "Close", progress: (left, done) => `${left} left · ${done} completed`,
    saving: (n) => `saving ${n}`, complete: "Complete", family: (n) => `Complete family (${n})`, later: "Later", keep: "Keep going",
    undo: "Undo", asked: "You asked", loading: "Loading…", failed: "Could not read the conversation", retry: "Try again",
    empty: "(no text in this conversation)", earlier: "Show earlier messages", open: "Open thread",
    asks: "❓ The end may still ask you something",
    todos: (n) => `☐ ${n} linked TODO${n === 1 ? "" : "s"} still open`, children: (n) => `Child threads that finish with it: ${n}`,
    error: (e) => `⚠️ Could not complete: ${e}`, gone: "This thread is no longer a completion candidate",
    keep_ph: "What is missing or comes next (empty: “Please continue.”)", send: "Send to the agent", cancel: "Cancel",
    keep_text: (note) => `Not finished yet. ${note || "Please continue."}`,
    sent: "Sent — the agent carries on", undone: "Completion undone",
    finished: "🎉 All confirmed", none: "No completion candidates to confirm",
    result: (c) => `${c.complete} completed · ${c.keep} kept going · ${c.later} for later`,
    blocked: (n) => `Not shown here because a child is still working or waiting: ${n}`, again: (n) => `Look at the ${n} left for later`,
    keys: "→ complete · ↓ later · ← keep going · Z undo · O open · Esc close", start: "🃏 Confirm one by one",
  };

  let opened = location.hash === HASH;
  let panel = null, current = null, shownAt = 0, sheet = false;
  let scope = null; // ids the person was looking at; null: every candidate
  let order = []; // cards in the order they joined
  let decisions = []; // this run's, for Undo and the totals
  let saving = 0, chain = Promise.resolve();
  const decided = new Map(); // id -> {kind, at}
  const reverted = new Map(); // id -> ids: undone, shown again though no longer marked 🏁
  const errors = new Map(); // id -> why the finish failed
  const pages = new Map(); // id -> {key, messages, error, limit}
  const handoffs = new Map(); // id -> report, or null while unread or unknown

  // -- which cards ----------------------------------------------------------------------------
  // Pure, tested without a browser: one card per candidate whose parent does not finish with it.
  function cardsOf(items, ids) {
    const { ids: targets, skipped } = window.ConsoleBulk.candidateTargets(items, ids);
    const all = new Set(targets);
    const byId = new Map(items.map((i) => [i.id, i]));
    const when = (id) => byId.get(id)?.last_activity_at || "";
    const cards = targets.filter((id) => !all.has(byId.get(id)?.parent_id))
      .sort((a, b) => when(b).localeCompare(when(a)));
    return { cards, skipped };
  }
  // Pure: do the closing lines ask the person for something? A hint, never a verdict.
  function asksSomething(text) {
    const lines = String(text || "").replace(/```[\s\S]*?```/g, "").split("\n").map((l) => l.trim()).filter(Boolean).slice(-6);
    return lines.some((l) => /[?？][)）」*_\s]*$/.test(l) ||
      /(してください|お願いします|教えてください|しましょうか|ますか)[。！!*_\s]*$/.test(l) ||
      /\b(please (confirm|check|review)|let me know|shall i|should i|would you like)\b/i.test(l));
  }
  const candidateIds = () => state.items.filter((i) => i.bucket === "candidate").map((i) => i.id);
  const board = () => cardsOf(state.items, scope || candidateIds());
  // Not decided yet, or the conversation moved on after the decision.
  function undecided(id) {
    const d = decided.get(id);
    if (!d) return true;
    const last = new Date(state.byId.get(id)?.last_activity_at || 0).getTime();
    return d.kind !== "saving" && last > d.at + SETTLE_MS;
  }
  function queue() {
    const live = new Set([...board().cards, ...reverted.keys()].filter(undecided));
    const known = new Set(order);
    order = [...order.filter((id) => live.has(id)), ...[...live].filter((id) => !known.has(id))];
    return order;
  }
  function targetsOf(id) {
    const item = state.byId.get(id);
    if (reverted.has(id)) return item?.running || item?.queued ? [] : reverted.get(id);
    return window.ConsoleBulk.candidateTargets(state.items, [id]).ids;
  }

  // -- what a card shows ------------------------------------------------------------------------
  const pageKey = (id) => state.byId.get(id)?.last_activity_at || "";
  function load(id, limit = FIRST_PAGE) {
    const had = pages.get(id);
    if (had && had.key === pageKey(id) && had.limit >= limit && !had.error) return;
    const page = { key: pageKey(id), limit, messages: null, error: null };
    pages.set(id, page);
    api(`/items/${encodeURIComponent(id)}/messages?limit=${limit}`)
      .then((data) => { page.messages = (data.messages || []).filter((m) => m.kind !== "activity"); })
      .catch((err) => { page.error = err.message; })
      .finally(() => { if (pages.get(id) === page && opened && panel && id === current) paintCard(); });
  }
  function loadHandoffs() {
    const wanted = candidateIds().filter((id) => !handoffs.has(id));
    if (!wanted.length || (!window.ConsoleWorkspace?.available() && !wanted.some((id) => state.byId.get(id)?.workspace_path))) return;
    for (const id of wanted) handoffs.set(id, null);
    api("/workspace/handoff", { method: "POST", quiet: true, body: { ids: wanted } })
      .then((reports) => {
        for (const id of wanted) handoffs.set(id, reports?.[id] || null);
        if (opened && current) panel?.querySelector(".confirm-flags")?.replaceChildren(...flags());
      })
      .catch((err) => { console.warn("confirm: linked TODOs not read", err); });
  }

  // -- deciding ---------------------------------------------------------------------------------
  // Only a card that has been on screen with its conversation can be finished.
  const ready = () => Boolean(current && !sheet && pages.get(current)?.messages && Date.now() - shownAt > GUARD_MS);
  function decide(kind, ids = []) {
    decided.set(current, { kind: kind === "complete" ? "saving" : kind, at: Date.now() });
    decisions.push({ id: current, kind, ids });
    errors.delete(current);
    next();
  }
  function complete() {
    if (!ready()) return;
    const id = current, ids = targetsOf(id), before = reverted.get(id);
    reverted.delete(id);
    if (!ids.length) { toast(L().gone); next(); return; }
    decide("complete", ids);
    save(async () => {
      const result = await window.ConsoleFinish.completeMany(ids, undefined, { reviewed: true });
      if (result.errors.size) throw new Error([...new Set(result.errors.values())].join(" · "));
      if (decided.has(id)) decided.set(id, { kind: "complete", at: Date.now() });
    }, (err) => {
      decided.delete(id);
      if (before) reverted.set(id, before);
      decisions = decisions.filter((d) => d.id !== id);
      errors.set(id, err.message);
      order = order.filter((other) => other !== id);
      toast(`${state.byId.get(id)?.title || id}: ${err.message}`);
    });
  }
  // Saved one after another, so an Undo never overtakes the completion it takes back.
  function save(work, failed) {
    saving += 1;
    chain = chain.then(work).catch(failed).then(async () => {
      saving -= 1;
      if (!saving) await refresh();
      if (!opened) return;
      if (current) paintHead(); else next();
    });
    paintHead();
  }
  function later() { if (current && !sheet) decide("later"); }
  async function keep(note, button) {
    const id = current;
    button.disabled = true;
    try {
      await api(`/items/${encodeURIComponent(id)}/reply`, { method: "POST", body: { text: L().keep_text(note) } });
    } catch (err) { toast(err.message); button.disabled = false; return; }
    toast(L().sent);
    reverted.delete(id);
    if (current === id) decide("keep");
    await refresh();
  }
  // A sent reply cannot be taken back; a completion and a "later" can.
  const undoable = () => decisions.length > 0 && decisions.at(-1).kind !== "keep";
  function undo() {
    if (!undoable() || sheet) return;
    const last = decisions.pop();
    decided.delete(last.id);
    order = [last.id, ...order.filter((id) => id !== last.id)];
    if (last.kind === "complete") {
      reverted.set(last.id, last.ids);
      save(async () => {
        for (const id of last.ids) await api(`/items/${encodeURIComponent(id)}/reopen`, { method: "POST", body: {} });
        toast(L().undone);
      }, (err) => toast(err.message));
    }
    show(last.id);
  }
  function next() { show(queue()[0] || null); }
  function show(id) {
    current = id; sheet = false; shownAt = Date.now();
    if (id) load(id);
    for (const ahead of order.filter((other) => other !== id).slice(0, AHEAD)) load(ahead);
    paint();
  }

  // -- drawing ----------------------------------------------------------------------------------
  function ensurePanel() {
    if (panel) return;
    panel = h("section", { id: "confirm-panel", class: "confirm-panel", role: "dialog", "aria-modal": "true", tabindex: "-1" },
      h("header", { class: "confirm-head" }), h("div", { class: "confirm-card" }), h("footer", { class: "confirm-foot" }));
    panel.addEventListener("click", onLink);
    swipeable(panel.children[1]);
    document.body.append(panel);
  }
  function paint() {
    if (!opened) return;
    ensurePanel();
    panel.hidden = false;
    panel.setAttribute("aria-label", L().heading);
    document.body.classList.add("confirm-open");
    paintHead(); paintCard(); paintFoot();
    if (sheet) panel.querySelector(".confirm-note")?.focus({ preventScroll: true });
    else panel.focus({ preventScroll: true });
  }
  const count = (kind) => decisions.filter((d) => d.kind === kind).length;
  function paintHead() {
    if (!panel) return;
    panel.children[0].replaceChildren(
      h("button", { type: "button", class: "icon-btn confirm-close", "aria-label": L().close, text: "✕", onclick: close }),
      h("strong", { text: L().heading }),
      h("span", { class: "dim confirm-progress", role: "status",
        text: L().progress(order.filter(undecided).length, count("complete")) + (saving ? ` ・ ${L().saving(saving)}` : "") }));
  }
  function flags() {
    const reports = targetsOf(current).map((id) => handoffs.get(id)).filter(Boolean);
    const todos = reports.flatMap((r) => r.tasks.filter((t) => !t.done));
    const last = pages.get(current)?.messages?.at(-1);
    return [
      errors.has(current) ? h("p", { class: "confirm-flag is-error", text: L().error(errors.get(current)) }) : null,
      last?.kind === "agent" && asksSomething(last.content) ? h("p", { class: "confirm-flag is-asking", text: L().asks }) : null,
      todos.length ? h("details", { class: "confirm-flag is-todo" }, h("summary", { text: L().todos(todos.length) }),
        h("ul", {}, todos.map((t) => h("li", { text: t.text + (t.due ? ` (${t.due})` : "") })))) : null,
    ].filter(Boolean);
  }
  function paintCard() {
    const box = panel.children[1];
    if (!current) { box.replaceChildren(summary()); return; }
    const item = state.byId.get(current) || { id: current };
    const page = pages.get(current);
    const children = targetsOf(current).filter((id) => id !== current);
    const where = [item.workspace_path || item.project, item.last_activity_at ? rel(item.last_activity_at) : null].filter(Boolean).join(" · ");
    box.replaceChildren(
      h("div", { class: "confirm-title" }, h("h2", { text: item.title || item.thread_name || current }),
        h("div", { class: "confirm-meta" }, h("span", { class: "dim", text: where }),
          h("button", { type: "button", class: "guide-link confirm-thread", text: `↗ ${L().open}`, onclick: openThread })),
        h("div", { class: "confirm-flags" }, ...flags())),
      ...(children.length ? [h("details", { class: "confirm-children" }, h("summary", { text: L().children(children.length) }),
        ...children.map(childView))] : []),
      page?.error ? h("div", { class: "confirm-state" }, h("p", { text: `${L().failed}: ${page.error}` }),
        h("button", { type: "button", class: "btn", text: L().retry, onclick: () => { load(current, page.limit); paintCard(); } }))
        : page?.messages ? conversation(page) : h("p", { class: "confirm-state dim", text: L().loading }));
    paintFoot();
    // The end of the conversation is what the decision rests on. Earlier messages load above
    // the line being read, which stays where it was.
    box.scrollTop = box.scrollHeight - (page?.messages && page.fromEnd ? page.fromEnd : 0);
  }
  // The buttons of a message act on the thread open behind this screen, so they are left out.
  const node = (m) => messageNode({ ...m, actions: [] });
  // From the last request on; what came before is one tap away.
  function conversation(page) {
    const all = page.messages;
    if (!all.length) return h("p", { class: "confirm-state dim", text: L().empty });
    const whole = page.limit > FIRST_PAGE;
    const from = whole ? 0 : Math.max(all.findLastIndex((m) => m.kind === "human"), 0);
    const list = h("div", { class: "confirm-messages" });
    if (!whole && (from > 0 || all.length >= page.limit)) {
      list.append(h("button", { type: "button", class: "guide-link confirm-earlier", text: `↑ ${L().earlier}`,
        onclick: () => {
          const box = panel.children[1], fromEnd = box.scrollHeight - box.scrollTop;
          load(current, MORE);
          pages.get(current).fromEnd = fromEnd;
          paintCard();
        } }));
    }
    all.slice(from).forEach((m, i) => {
      const long = !whole && i === 0 && m.kind === "human" && (m.content || "").length > 160;
      list.append(long ? h("details", { class: "confirm-asked" },
        h("summary", { text: `🧑 ${L().asked}: ${m.content.replace(/\s+/g, " ").slice(0, 120)}…` }), node(m)) : node(m));
    });
    return list;
  }
  // A child finishes with its parent; its own last words are one tap away.
  function childView(id) {
    const body = h("div", { class: "confirm-child-body", text: L().loading });
    const box = h("details", { class: "confirm-child" }, h("summary", { text: `🏁 ${state.byId.get(id)?.title || id}` }), body);
    box.addEventListener("toggle", async () => {
      if (!box.open || box.dataset.read) return;
      box.dataset.read = "1";
      try {
        const data = await api(`/items/${encodeURIComponent(id)}/messages?limit=6`);
        const last = (data.messages || []).findLast((m) => m.kind === "agent");
        body.replaceChildren(last ? node(last) : L().empty);
      } catch (err) { delete box.dataset.read; body.textContent = `${L().failed}: ${err.message}`; }
    });
    return box;
  }
  function paintFoot() {
    const foot = panel.children[2];
    const undoButton = h("button", { type: "button", class: "btn confirm-undo", text: `↩ ${L().undo}`, disabled: !undoable(), onclick: undo });
    if (!current) { foot.replaceChildren(undoButton); return; }
    // A note being written survives a redraw of the card above it.
    if (sheet) { if (!foot.querySelector(".confirm-note")) foot.replaceChildren(noteForm()); return; }
    const n = targetsOf(current).length;
    foot.replaceChildren(
      h("button", { type: "button", class: "btn confirm-keep", text: `✎ ${L().keep}`, onclick: openSheet }),
      undoButton,
      h("button", { type: "button", class: "btn confirm-later", text: `⏭ ${L().later}`, onclick: later }),
      h("button", { type: "button", class: "btn primary confirm-complete", disabled: !pages.get(current)?.messages,
        text: `✅ ${n > 1 ? L().family(n) : L().complete}`, onclick: complete }),
      h("p", { class: "dim confirm-keys", text: L().keys }));
  }
  function openSheet() {
    if (!current) return;
    sheet = true;
    paintFoot();
    panel.querySelector(".confirm-note").focus({ preventScroll: true });
  }
  function closeSheet() { sheet = false; paintFoot(); panel.focus({ preventScroll: true }); }
  function noteForm() {
    const note = h("textarea", { class: "confirm-note", rows: "3", maxlength: "4000", placeholder: L().keep_ph, "aria-label": L().keep });
    const send = h("button", { type: "submit", class: "btn primary", text: L().send });
    const form = h("form", { class: "confirm-form", onsubmit: (e) => { e.preventDefault(); if (!send.disabled) keep(note.value.trim(), send); } }, note,
      h("div", { class: "confirm-form-actions" }, h("button", { type: "button", class: "btn", text: L().cancel, onclick: closeSheet }), send));
    note.addEventListener("keydown", (e) => { if (isSendKey(e)) { e.preventDefault(); form.requestSubmit(); } });
    return form;
  }
  function summary() {
    const totals = { complete: count("complete"), keep: count("keep"), later: count("later") };
    const { skipped } = board();
    return h("div", { class: "confirm-state" }, h("h2", { text: decisions.length ? L().finished : L().none }),
      decisions.length ? h("p", { class: "confirm-result", text: L().result(totals) }) : null,
      skipped.length ? h("p", { class: "dim confirm-blocked", text: L().blocked(skipped.length) }) : null,
      totals.later ? h("button", { type: "button", class: "btn confirm-again", text: L().again(totals.later), onclick: again }) : null,
      h("button", { type: "button", class: "btn primary confirm-end", text: L().close, onclick: close }));
  }
  function again() {
    for (const d of decisions) if (d.kind === "later") decided.delete(d.id);
    decisions = decisions.filter((d) => d.kind !== "later");
    next();
  }

  // -- input ------------------------------------------------------------------------------------
  // Touch only: a mouse drag over the text selects it. Right finishes, left leaves it for later.
  function swipeable(el) {
    let start = null;
    const reset = () => { start = null; el.style.transform = ""; el.classList.remove("going-ok", "going-later"); };
    el.addEventListener("pointerdown", (e) => {
      if (e.pointerType !== "touch" || !e.isPrimary || !current || sheet || e.target.closest("button, pre, table")) return;
      start = { x: e.clientX, y: e.clientY, id: e.pointerId, moved: false };
    });
    el.addEventListener("pointermove", (e) => {
      if (!start || e.pointerId !== start.id) return;
      const dx = e.clientX - start.x;
      if (!start.moved && (Math.abs(dx) < 12 || Math.abs(dx) < 1.5 * Math.abs(e.clientY - start.y))) return;
      start.moved = true;
      el.style.transform = `translateX(${dx}px)`;
      el.classList.toggle("going-ok", dx > SWIPE_PX);
      el.classList.toggle("going-later", dx < -SWIPE_PX);
    });
    el.addEventListener("pointerup", (e) => {
      if (!start || e.pointerId !== start.id) return;
      const dx = start.moved ? e.clientX - start.x : 0;
      reset();
      if (dx > SWIPE_PX) complete(); else if (dx < -SWIPE_PX) later();
    });
    el.addEventListener("pointercancel", reset);
  }
  // Capture phase on the document: with this screen up, the list's own keys ("e" finishes the
  // selected row) must not reach the list hidden behind it, wherever the focus went.
  document.addEventListener("keydown", (e) => {
    if (!opened || !panel || panel.hidden || e.isComposing || e.keyCode === 229) return;
    if (document.querySelector(".lightbox, .pv-shade, .note-viewer:not([hidden])")) return; // above this screen
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); if (sheet) closeSheet(); else close(); return; }
    if (e.target.matches("textarea, input") || e.ctrlKey || e.metaKey || e.altKey) return;
    e.stopPropagation();
    if (e.repeat || sheet || singleKeyDisabled(e)) return;
    const act = { ArrowRight: complete, e: complete, ArrowDown: later, n: later, ArrowLeft: openSheet, r: openSheet,
      z: undo, o: openThread }[e.key];
    if (act) { e.preventDefault(); act(); }
  }, true);
  // A link to another conversation inside an answer: step aside, links.js then opens it.
  function onLink(e) {
    const a = e.target.closest("a[href]");
    if (a && !e.ctrlKey && !e.metaKey && !e.shiftKey && window.ConsoleLinks.route(a.href)) hide();
  }

  // -- opening and closing ----------------------------------------------------------------------
  // `ids`: the candidates the person was looking at; none: every candidate.
  function open(ids = null) {
    // Children folded under a listed parent belong too: one may need its own card later.
    scope = ids && [...new Set([...ids, ...window.ConsoleBulk.candidateTargets(state.items, ids).ids])];
    order = []; decisions = []; errors.clear(); reverted.clear();
    for (const [id, d] of decided) if (d.kind !== "saving") decided.delete(id);
    opened = true;
    if (location.hash !== HASH) history.pushState(null, "", HASH);
    begin();
  }
  function begin() { loadHandoffs(); next(); }
  function hide() {
    opened = false; sheet = false;
    if (panel) panel.hidden = true;
    document.body.classList.remove("confirm-open");
  }
  function close() { hide(); history.replaceState(null, "", viewHash()); }
  // The browser's Back returns here, to the same card.
  function openThread() {
    const id = current;
    if (!id) return;
    hide();
    history.pushState(null, "", `#${state.view}/${id}`);
    openItem(id);
  }
  function route() {
    if (location.hash === HASH) { if (!opened) { opened = true; begin(); } }
    else if (opened && !location.hash.startsWith("#note/")) hide();
  }
  window.addEventListener("hashchange", route);
  window.addEventListener("beforeunload", (e) => { if (saving) e.preventDefault(); });

  // A poll never redraws a card that did not change: the person is reading it.
  function onBoard() {
    if (!opened) return;
    if (!panel) { begin(); return; }
    const cards = queue();
    loadHandoffs();
    if (sheet) return;
    if (!current || !cards.includes(current)) { if (current || cards.length) next(); return; }
    if (pages.get(current)?.key !== pageKey(current)) { load(current); paintCard(); }
    paintHead();
  }

  function button(ids) {
    return h("button", { type: "button", class: "btn primary bulk-review", text: L().start,
      onclick: (e) => { e.stopPropagation(); open(ids); } });
  }
  return { open, button, onBoard, cardsOf, asksSomething, isOpen: () => opened };
})();
