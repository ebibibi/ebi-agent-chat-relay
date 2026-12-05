// The goals dashboard (ADR-0036): the Console's first screen. On top the share of recent work
// that serves a goal at all; below it every active goal as one line with how much work it got
// lately and how that reads (worked on / little / not at all). A tapped goal opens: its parent
// conversations first, then what can be done (goaltasks.js), then the note's side (done-when,
// why, due, counts, the dashboards the note embeds for it). The numbers come from GET /goals (goals.py
// _progress, focus_rate); goals.js owns the data and calls paint().
//
// It draws into its own box (#goals-dash), not the thread list, and keeps each embedded
// dashboard's frame in place across redraws: a frame moved or rebuilt reloads its page, and the
// board refreshes every few seconds.
// Loaded before goals.js and app.js.
"use strict";

window.ConsoleGoalsDash = (() => {
  const STR = {
    en: {
      rate: "Work serving a goal", days: (n) => `last ${n} d`, none_yet: "no work yet",
      unlinked: (n, d) => `${n} threads in ${d} d served no goal →`, all_linked: "every thread served a goal",
      level: { good: "🟢 Worked on", low: "🟡 Little", none: "🔴 Not worked on at all" },
      level_hint: { good: "3 or more threads active in the last 7 days", low: "some work in the last 30 days, under 3 this week", none: "no thread in the last 30 days" },
      started: (a, b) => `Started ${a} (7 d) · ${b} (30 d)`, done: (n) => `✅ Finished ${n} (30 d)`,
      running: (n) => `⚡ Running ${n}`, yours: (n) => `🙋 Waiting on you ${n}`, touched: (a, b) => `Active ${a} (7 d) · ${b} (30 d)`,
      done_when: "Done when", why: "Why", due: (d) => `Due ${d}`, no_due: "No due date",
      open: "↗ Open", not_allowed: (o) => `Not embedded: add "frame: ${o}" to the goals config file (or CCDB_CONSOLE_FRAME_ORIGINS) to show it here.`,
      fallback: "Blank? Open it in a new tab.", others: (n) => `${n} paused or done`, title: "🧭 Goals",
      source: "Goals note:", tree_all: "🌳 All threads by goal",
      open_goal: "Show this goal's conversations", close: "Close", touched_short: (a, b) => `${a} / ${b} active (7 d / 30 d)`,
      touched_hint: "Conversations active in the last 7 and 30 days", threads: (n) => `🧵 Conversations (${n})`,
      tree_short: "🌳 As a tree", open_thread: "Open this conversation", kids: (n) => `↳ ${n}`,
      kids_hint: "Conversations started from this one", no_threads: "No conversation works toward this goal yet.",
      no_open: "Nothing open right now.", show_done: (n) => `✅ Show ${n} finished`, hide_done: (n) => `✅ Hide ${n} finished`,
      obsidian: "📝 In the goals note", open_note: "Open the note ↗",
    },
    ja: {
      rate: "目標に紐づいた仕事の率", days: (n) => `直近${n}日`, none_yet: "まだ仕事なし",
      unlinked: (n, d) => `直近${d}日で目標に紐づかない仕事 ${n}件 →`, all_linked: "すべての仕事が目標に紐づいています",
      level: { good: "🟢 ちゃんとやっている", low: "🟡 少ない", none: "🔴 全然取り組めていない" },
      level_hint: { good: "直近7日に動いたスレッドが3件以上", low: "直近30日に動きはあるが、今週は3件未満", none: "直近30日に動いたスレッドなし" },
      started: (a, b) => `始めた ${a}件（7日）· ${b}件（30日）`, done: (n) => `✅ 完了 ${n}件（30日）`,
      running: (n) => `⚡ 実行中 ${n}`, yours: (n) => `🙋 あなた待ち ${n}`, touched: (a, b) => `動いた ${a}件（7日）· ${b}件（30日）`,
      done_when: "達成の定義", why: "なぜ", due: (d) => `期限 ${d}`, no_due: "期限なし",
      open: "↗ 開く", not_allowed: (o) => `埋め込みは許可されていません。目標の設定ファイルに「frame: ${o}」を足すと（または CCDB_CONSOLE_FRAME_ORIGINS）ここに表示されます。`,
      fallback: "表示されないときは新しいタブで開いてください。", others: (n) => `止めた・達成した目標 ${n}件`, title: "🧭 目標",
      source: "正本:", tree_all: "🌳 目標ごとのスレッド一覧",
      open_goal: "この目標のスレッドを見る", close: "閉じる", touched_short: (a, b) => `動いた ${a}件/7日 · ${b}件/30日`,
      touched_hint: "直近7日・30日に動いたスレッドの数", threads: (n) => `🧵 スレッド（${n}件）`,
      tree_short: "🌳 木で見る", open_thread: "このスレッドを開く", kids: (n) => `↳ 子 ${n}`,
      kids_hint: "このスレッドから始まったスレッドの数", no_threads: "この目標に紐づくスレッドはまだありません。",
      no_open: "いま開いているスレッドはありません。", show_done: (n) => `✅ 完了 ${n}件を表示`, hide_done: (n) => `✅ 完了 ${n}件を隠す`,
      obsidian: "📝 目標ノート（Obsidian）", open_note: "ノートを開く ↗",
    },
  };
  const L = () => STR[document.documentElement.lang === "ja" ? "ja" : "en"];
  const box = () => document.getElementById("goals-dash");
  // goal id -> {section, info, embeds, embedSig}
  const cards = new Map();
  let topNode = null;

  function hide() {
    const el = box();
    if (el) el.hidden = true;
  }

  // -- the top line ---------------------------------------------------------------------
  function rateTile(r) {
    const l = L();
    const pct = r.percent;
    const tone = pct === null ? "" : pct >= 70 ? " good" : pct >= 40 ? " low" : " none";
    return h("div", { class: "gd-rate" + tone },
      h("div", { class: "gd-rate-label", text: `${l.rate} · ${l.days(r.days)}` }),
      h("div", { class: "gd-rate-value", text: pct === null ? "—" : `${pct}%` }),
      h("div", { class: "gd-bar", role: "img", "aria-label": pct === null ? l.none_yet : `${pct}%` },
        h("i", { style: { width: `${pct || 0}%` } })),
      h("div", { class: "dim gd-rate-sub", text: pct === null ? l.none_yet : `${r.linked} / ${r.total}` }));
  }

  function top(data, actions) {
    const l = L();
    const rate = data.focus_rate || {};
    const week = rate["7"];
    const unlinked = week && week.unlinked
      ? h("button", { type: "button", class: "gd-unlinked", onclick: () => actions.showUnlinked(), text: l.unlinked(week.unlinked, week.days) })
      : h("span", { class: "dim gd-unlinked-ok", text: week && week.total ? l.all_linked : "" });
    const note = data.note?.path;
    return h("div", { class: "gd-top" },
      h("div", { class: "gd-rates" }, ...["7", "30"].filter((k) => rate[k]).map((k) => rateTile(rate[k]))),
      h("div", { class: "gd-top-side" }, unlinked,
        h("button", { type: "button", class: "btn ghost gd-tree-all", onclick: () => actions.showTree(null), text: l.tree_all }),
        note ? h("div", { class: "dim gd-source" }, `${l.source} `, h("a", { href: `#note/${encodeURI(note)}`, text: note })) : null));
  }

  // -- one goal: the row ---------------------------------------------------------------
  // Every active goal is one line, so the whole list and how much each goal is worked on fit
  // the first screen; a tap opens the goal: its conversations first, then the note's side.
  function row(goal, isOpen) {
    const l = L();
    const p = goal.progress || { level: "none" };
    return h("button", { type: "button", class: "gd-row", "aria-expanded": isOpen ? "true" : "false",
      title: isOpen ? l.close : l.open_goal, onclick: () => toggle(goal.id) },
      h("span", { class: "gd-caret", "aria-hidden": "true", text: isOpen ? "▾" : "▸" }),
      h("span", { class: "gd-num", text: goal.number || "🧭" }),
      h("h2", { class: "gd-title", text: goal.title }),
      h("span", { class: "gd-row-side" },
        h("span", { class: `gd-level ${p.level}`, title: l.level_hint[p.level], text: l.level[p.level] }),
        h("span", { class: "gd-row-num", title: l.touched_hint, text: l.touched_short(p.touched_7 || 0, p.touched_30 || 0) }),
        p.running ? h("span", { class: "gd-chip run", text: l.running(p.running) }) : null,
        p.yours ? h("span", { class: "gd-chip you", text: l.yours(p.yours) }) : null,
        goal.due ? h("span", { class: "gd-chip", text: l.due(goal.due) }) : null));
  }

  // -- one goal opened: its conversations (parents only) --------------------------------
  // A conversation started from another one is reached from its parent: here only the
  // threads whose parent is not in this goal, each with how many it spawned.
  const isRunning = (i) => i.running || i.status === "running";
  const rank = (i) => (i.pinned_at && i.bucket !== "done" ? 0 : i.bucket === "me" ? 1 : i.bucket === "done" ? 4 : isRunning(i) ? 2 : 3);
  function parents(goal) {
    const byId = state.byId;
    const members = new Set(goal.items);
    const kids = new Map();
    for (const i of state.items) {
      if (!i.parent_id || i.parent_id === i.id) continue;
      if (!kids.has(i.parent_id)) kids.set(i.parent_id, []);
      kids.get(i.parent_id).push(i.id);
    }
    // Every conversation below one, however deep; a parent loop is counted once.
    const below = (id) => {
      const seen = new Set([id]);
      const stack = [...(kids.get(id) || [])];
      while (stack.length) {
        const next = stack.pop();
        if (seen.has(next)) continue;
        seen.add(next);
        stack.push(...(kids.get(next) || []));
      }
      return seen.size - 1;
    };
    return goal.items.map((id) => byId.get(id)).filter((i) => i && !(i.parent_id && members.has(i.parent_id)))
      .sort((a, b) => rank(a) - rank(b) || (b.last_activity_at || "").localeCompare(a.last_activity_at || ""))
      .map((item) => ({ item, children: below(item.id) }));
  }

  function threadRow({ item, children }) {
    const l = L();
    const cls = "gd-thread" + (isRunning(item) ? " run" : item.bucket === "me" ? " you" : "") + (item.bucket === "done" ? " done" : "") +
      (state.selected === item.id ? " sel" : "");
    return h("li", { class: cls, "data-item-id": item.id },
      h("button", { type: "button", class: "gd-thread-go", title: l.open_thread, onclick: () => openItem(item.id) },
        h("span", { class: "gd-thread-st", title: T.st?.[item.status] || "", text: STATUS_ICON[item.status] || "·" }),
        h("span", { class: "gd-thread-title", text: item.title || item.id }),
        children ? h("span", { class: "gd-kids", title: l.kids_hint, text: l.kids(children) }) : null,
        h("span", { class: "dim gd-thread-at", text: item.last_activity_at ? rel(item.last_activity_at) : "" })));
  }

  function threadsSig(goal) {
    const list = parents(goal);
    return JSON.stringify([document.documentElement.lang, doneShown.has(goal.id), state.selected,
      list.map(({ item, children }) => [item.id, item.title, item.status, item.bucket, isRunning(item), item.last_activity_at, children])]);
  }

  function threads(goal, actions) {
    const l = L();
    const list = parents(goal);
    const finished = list.filter((r) => r.item.bucket === "done");
    const showDone = doneShown.has(goal.id);
    const shown = showDone ? list : list.filter((r) => r.item.bucket !== "done");
    const open = list.length - finished.length;
    return h("div", { class: "gd-threads" },
      h("div", { class: "gd-sub-head" },
        h("h3", { class: "gd-sub", text: l.threads(open) }),
        h("button", { type: "button", class: "btn ghost gd-tree", onclick: () => actions.showTree(goal.id), text: l.tree_short })),
      shown.length ? h("ul", { class: "gd-thread-list" }, ...shown.map(threadRow))
        : h("p", { class: "dim gd-none", text: finished.length ? l.no_open : l.no_threads }),
      finished.length ? h("button", { type: "button", class: "btn ghost gd-done-toggle", "aria-pressed": showDone ? "true" : "false",
        onclick: () => { flip(doneShown, "goalsDashDoneShown", goal.id); }, text: showDone ? l.hide_done(finished.length) : l.show_done(finished.length) }) : null);
  }

  // -- one goal opened: what the goals note says ----------------------------------------
  function info(goal, note) {
    const l = L();
    const p = goal.progress || { level: "none" };
    const at = note ? `#note/${encodeURI(note)}` : null;
    return h("div", { class: "gd-info" },
      h("div", { class: "gd-sub-head" },
        h("h3", { class: "gd-sub", text: l.obsidian }),
        at ? h("a", { class: "gd-note-link", href: at, text: l.open_note }) : null),
      goal.done_when ? h("p", { class: "gd-line" }, h("span", { class: "dim", text: `${l.done_when}: ` }), goal.done_when) : null,
      goal.why ? h("p", { class: "gd-line" }, h("span", { class: "dim", text: `${l.why}: ` }), goal.why) : null,
      h("div", { class: "gd-stats" },
        h("span", { class: "gd-chip", text: goal.due ? l.due(goal.due) : l.no_due }),
        h("span", { class: "gd-chip", text: l.started(p.started_7 || 0, p.started_30 || 0) }),
        h("span", { class: "gd-chip", text: l.done(p.done_30 || 0) }),
        h("span", { class: "gd-chip" + (p.running ? " run" : ""), text: l.running(p.running || 0) }),
        h("span", { class: "gd-chip" + (p.yours ? " you" : ""), text: l.yours(p.yours || 0) }),
        h("span", { class: "gd-chip", text: l.touched(p.touched_7 || 0, p.touched_30 || 0) })));
  }

  // Only a dashboard the operator allowed is framed. The page runs its scripts but is kept in
  // its own origin (never the Console's), sends no referrer, and may open links in a new tab.
  function frame(d) {
    const l = L();
    const origin = new URL(d.url).origin;
    const sandbox = "allow-scripts allow-popups allow-popups-to-escape-sandbox" +
      (origin === location.origin ? "" : " allow-same-origin");
    const head = h("div", { class: "gd-embed-head" },
      h("span", { class: "gd-embed-title", text: d.title }),
      h("a", { href: d.url, target: "_blank", rel: "noopener noreferrer", text: l.open }));
    if (!d.allowed) {
      return h("figure", { class: "gd-embed blocked" }, head, h("p", { class: "dim", text: l.not_allowed(origin) }));
    }
    return h("figure", { class: "gd-embed" }, head,
      h("iframe", { src: d.url, title: d.title, sandbox, referrerpolicy: "no-referrer", loading: "lazy" }),
      h("figcaption", { class: "dim", text: l.fallback }));
  }

  function embeds(goal) {
    const list = goal.dashboards || [];
    return h("div", { class: "gd-embeds" + (list.length ? "" : " empty") }, ...list.map(frame));
  }

  // -- drawing --------------------------------------------------------------------------
  // Which goals are open, and which show their finished conversations: per browser.
  const stored = (name) => {
    try { return new Set(JSON.parse(localStorage.getItem(name) || "[]")); } catch { return new Set(); }
  };
  const openGoals = stored("goalsDashOpen");
  const doneShown = stored("goalsDashDoneShown");
  function flip(set, name, key) {
    if (set.has(key)) set.delete(key); else set.add(key);
    localStorage.setItem(name, JSON.stringify([...set]));
    render();
  }
  const toggle = (id) => flip(openGoals, "goalsDashOpen", id);

  // A part is replaced only when what it shows changed: a redraw every few seconds must not
  // take the keyboard focus, a box being typed in, or an embedded page's state with it.
  function place(c, key, sig, make, after) {
    if (sig === c.sigs[key] && c[key]) return;
    const next = make();
    if (c[key]) c[key].replaceWith(next); else if (after) after.after(next); else c.detail.append(next);
    c[key] = next;
    c.sigs[key] = sig;
  }

  function drop(c, key) {
    if (c[key]) c[key].remove();
    c[key] = null;
    delete c.sigs[key];
  }

  function paint(data, actions) {
    const el = box();
    if (!el) return;
    el.hidden = false;
    const fresh = top(data, actions);
    if (topNode && topNode.isConnected) topNode.replaceWith(fresh); else el.prepend(fresh);
    topNode = fresh;
    let grid = el.querySelector(":scope > .gd-grid");
    if (!grid) { grid = h("div", { class: "gd-grid" }); el.append(grid); }
    const active = data.goals.filter((g) => g.state === "active");
    const wanted = new Set(active.map((g) => g.id));
    for (const [id, c] of cards) if (!wanted.has(id)) { c.section.remove(); cards.delete(id); }
    const lang = document.documentElement.lang;
    active.forEach((goal, index) => {
      let c = cards.get(goal.id);
      if (!c) {
        c = { section: h("section", { "data-goal-id": goal.id }), row: null, detail: null, sigs: {} };
        cards.set(goal.id, c);
      }
      const isOpen = openGoals.has(goal.id);
      const rowSig = JSON.stringify([lang, isOpen, goal.number, goal.title, goal.due, goal.progress]);
      if (rowSig !== c.sigs.row || !c.row) {
        const next = row(goal, isOpen);
        if (c.row) c.row.replaceWith(next); else c.section.prepend(next);
        c.row = next;
        c.sigs.row = rowSig;
      }
      if (isOpen) {
        if (!c.detail) { c.detail = h("div", { class: "gd-detail" }); c.row.after(c.detail); }
        // Conversations first, then what can be done (goaltasks.js), then the note's side.
        place(c, "threads", threadsSig(goal), () => threads(goal, actions));
        const tasks = window.ConsoleGoalTasks;
        const typing = c.acts && c.acts.contains(document.activeElement) && document.activeElement.matches("textarea, input, select");
        if (!typing) place(c, "acts", tasks.signature(goal), () => h("div", { class: "gd-acts" }, tasks.block(goal)), c.threads);
        place(c, "info", JSON.stringify([lang, goal.done_when, goal.why, goal.due, goal.progress, data.note?.path]),
          () => info(goal, data.note?.path), c.acts);
        // The frames are rebuilt only when the goal's dashboards change.
        place(c, "embeds", JSON.stringify([goal.dashboards || [], lang]), () => embeds(goal), c.info);
      } else if (c.detail) {
        for (const key of ["threads", "acts", "info", "embeds"]) drop(c, key);
        c.detail.remove();
        c.detail = null;
      }
      c.section.className = `gd-card level-${goal.progress?.level || "none"}` + (isOpen ? " open" : "");
      // Moving a section reloads its frames: move only what is out of place.
      if (grid.children[index] !== c.section) grid.insertBefore(c.section, grid.children[index] || null);
    });
    let foot = el.querySelector(":scope > .gd-foot");
    const others = data.goals.length - active.length;
    const nextFoot = others ? h("div", { class: "gd-foot dim", text: L().others(others) }) : null;
    if (foot) foot.remove();
    if (nextFoot) el.append(nextFoot);
  }

  return { paint, hide, strings: L };
})();
