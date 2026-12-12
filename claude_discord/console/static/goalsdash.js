// The goals dashboard (ADR-0036, ADR-0039): the Console's first screen. On top the share of the
// person's recent work that serves a goal at all; below it every active goal as one line: the
// outcome it aims at (the note's 指標 line, current / target, large), how much of the person's
// time it got lately and how that reads (worked on / little / not at all), what moved without
// the person (AI only), and one line of what comes next. Goals carrying a "いまの注力" line are
// starred and listed first. A tapped goal opens: its parent conversations first, then what can
// be done (goaltasks.js), then the note's side (metrics, done-when, why, due, counts, related
// pages as plain links). The numbers come from GET /goals (goals.py _progress, focus_rate;
// goal_outcome.py; goal_tasks.next_step); goals.js owns the data and calls paint().
//
// It draws into its own box (#goals-dash), not the thread list, and replaces a part only when
// what it shows changed: the board refreshes every few seconds.
// Loaded before goals.js and app.js.
"use strict";

window.ConsoleGoalsDash = (() => {
  const STR = {
    en: {
      rate: "Work serving a goal", days: (n) => `last ${n} d`, none_yet: "no work yet",
      unlinked: (n, d) => `${n} threads in ${d} d served no goal →`, all_linked: "every thread served a goal",
      level: { good: "🟢 Worked on", low: "🟡 Little", none: "🔴 Not worked on at all" },
      level_hint: { good: "You worked in 3 or more threads in the last 7 days", low: "You worked in some in the last 30 days, under 3 this week", none: "You worked in no thread in the last 30 days" },
      level_hint_all: { good: "3 or more threads active in the last 7 days", low: "some work in the last 30 days, under 3 this week", none: "no thread in the last 30 days" },
      basis_human: "Counts only threads you wrote in; work the AI did alone is shown apart.",
      basis_all: "No record of your own messages here, so every thread is counted.",
      ai_only: (n) => `🤖 AI only ${n}`, ai_only_hint: "Threads that moved in the last 7 days without a message from you (scheduled runs, child threads)",
      metric_unset: "No metric", metric_unset_hint: "Add a line \"- **指標**: <name> <current> / <target>\" to the goal in the note",
      metric_prev: (p) => `previous ${p}`, metrics: "Metrics", focus: "Focus now", focus_short: "Focus", next: "Next", pages: "Links",
      started: (a, b) => `Started ${a} (7 d) · ${b} (30 d)`, done: (n) => `✅ Finished ${n} (30 d)`,
      running: (n) => `⚡ Running ${n}`, yours: (n) => `🙋 Waiting on you ${n}`, touched: (a, b) => `You worked in ${a} (7 d) · ${b} (30 d)`,
      done_when: "Done when", why: "Why", due: (d) => `Due ${d}`, no_due: "No due date",
      others: (n) => `${n} paused or done`, title: "🧭 Goals",
      source: "Goals note:", tree_all: "🌳 All threads by goal",
      open_goal: "Show this goal's conversations", close: "Close", touched_short: (a, b) => `You ${a} / ${b} (7 d / 30 d)`,
      touched_hint: "Conversations you wrote in during the last 7 and 30 days", threads: (n) => `🧵 Conversations (${n})`,
      tree_short: "🌳 As a tree", open_thread: "Open this conversation", kids: (n) => `↳ ${n}`,
      kids_hint: "Conversations started from this one", no_threads: "No conversation works toward this goal yet.",
      no_open: "Nothing open right now.", show_done: (n) => `✅ Show ${n} finished`, hide_done: (n) => `✅ Hide ${n} finished`,
      obsidian: "📝 In the goals note", open_note: "Open the note ↗",
      add_goal: "＋ Write a goal", add_close: "Close the form", active_count: (n, m) => (m ? `${n} of ${m} active` : `${n} active`),
      add_hint: "Add a goal to the goals note, right here",
      quick: "＋ Task", quick_hint: "Write a task for this goal, or have the AI start on it now",
    },
    ja: {
      rate: "目標に紐づいた仕事の率", days: (n) => `直近${n}日`, none_yet: "まだ仕事なし",
      unlinked: (n, d) => `直近${d}日で目標に紐づかない仕事 ${n}件 →`, all_linked: "すべての仕事が目標に紐づいています",
      level: { good: "🟢 ちゃんとやっている", low: "🟡 少ない", none: "🔴 全然取り組めていない" },
      level_hint: { good: "直近7日にあなたが発言したスレッドが3件以上", low: "直近30日にあなたの発言はあるが、今週は3件未満", none: "直近30日にあなたが発言したスレッドなし" },
      level_hint_all: { good: "直近7日に動いたスレッドが3件以上", low: "直近30日に動きはあるが、今週は3件未満", none: "直近30日に動いたスレッドなし" },
      basis_human: "数えているのは、あなたが発言したスレッドだけです（AIだけが動いたものは別に表示）。",
      basis_all: "あなたの発言の記録がないため、すべてのスレッドを数えています。",
      ai_only: (n) => `🤖 AIのみ ${n}`, ai_only_hint: "直近7日に、あなたの発言なしで動いたスレッド（定期実行・子スレッドなど）",
      metric_unset: "指標未設定", metric_unset_hint: "ノートの目標に「- **指標**: 名前 現在値 / 目標値」の行を足すと、ここに出ます",
      metric_prev: (p) => `前回 ${p}`, metrics: "指標", focus: "いまの注力", focus_short: "注力", next: "次", pages: "参考リンク",
      started: (a, b) => `始めた ${a}件（7日）· ${b}件（30日）`, done: (n) => `✅ 完了 ${n}件（30日）`,
      running: (n) => `⚡ 実行中 ${n}`, yours: (n) => `🙋 あなた待ち ${n}`, touched: (a, b) => `あなたが動かした ${a}件（7日）· ${b}件（30日）`,
      done_when: "達成の定義", why: "なぜ", due: (d) => `期限 ${d}`, no_due: "期限なし",
      others: (n) => `止めた・達成した目標 ${n}件`, title: "🧭 目標",
      source: "正本:", tree_all: "🌳 目標ごとのスレッド一覧",
      open_goal: "この目標のスレッドを見る", close: "閉じる", touched_short: (a, b) => `あなた ${a}件/7日 · ${b}件/30日`,
      touched_hint: "直近7日・30日に、あなたが発言したスレッドの数", threads: (n) => `🧵 スレッド（${n}件）`,
      tree_short: "🌳 木で見る", open_thread: "このスレッドを開く", kids: (n) => `↳ 子 ${n}`,
      kids_hint: "このスレッドから始まったスレッドの数", no_threads: "この目標に紐づくスレッドはまだありません。",
      no_open: "いま開いているスレッドはありません。", show_done: (n) => `✅ 完了 ${n}件を表示`, hide_done: (n) => `✅ 完了 ${n}件を隠す`,
      obsidian: "📝 目標ノート（Obsidian）", open_note: "ノートを開く ↗",
      add_goal: "＋ 目標を書く", add_close: "書くのをやめる", active_count: (n, m) => (m ? `進行中 ${n} / 上限 ${m}` : `進行中 ${n}`),
      add_hint: "目標ノートに目標を1つ足します（この画面のまま）",
      quick: "＋ タスク", quick_hint: "この目標のタスクを書く・いますぐAIに始めてもらう",
    },
  };
  const L = () => STR[document.documentElement.lang === "ja" ? "ja" : "en"];
  const box = () => document.getElementById("goals-dash");
  // goal id -> {section, row, detail, threads, acts, info, sigs}
  const cards = new Map();
  let topNode = null;
  let addNode = null;
  let addSig = "";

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
        h("div", { class: "dim gd-basis", text: data.basis === "human" ? l.basis_human : l.basis_all }),
        note ? h("div", { class: "dim gd-source" }, `${l.source} `, h("a", { href: `#note/${encodeURI(note)}`, text: note })) : null));
  }

  // -- writing a goal, right on the dashboard ------------------------------------------
  // The form is goals.js's own (the same op "add" and limit check as in the tree); only the
  // place differs. It is replaced only when it opens or closes, never while being typed in.
  function addBar(add) {
    const l = L();
    return h("div", { class: "gd-add" },
      h("div", { class: "gd-add-head" },
        h("button", { type: "button", class: "btn gd-add-goal" + (add.open ? " ghost" : " primary"), title: l.add_hint,
          "aria-expanded": add.open ? "true" : "false", onclick: () => add.toggle(), text: add.open ? l.add_close : l.add_goal }),
        h("span", { class: "dim gd-add-count", text: l.active_count(add.active ?? 0, add.limit) })),
      add.open ? add.form() : null);
  }

  function placeAdd(el, add) {
    if (!add) { if (addNode) addNode.remove(); addNode = null; return; }
    const sig = JSON.stringify([document.documentElement.lang, add.open, add.active, add.limit]);
    const kept = addNode && addNode.isConnected;
    const typing = kept && addNode.contains(document.activeElement) && document.activeElement.matches("textarea, input, select");
    if (kept && (sig === addSig || (add.open && typing))) return;
    const next = addBar(add);
    if (kept) addNode.replaceWith(next); else topNode.after(next);
    addNode = next;
    addSig = sig;
  }

  // -- one goal: the row ---------------------------------------------------------------
  // Every active goal is one line, so the whole list fits the first screen: the outcome it aims
  // at first and large, then how much of the person's time it got, then what comes next. A tap
  // opens the goal: its conversations first, then the note's side.
  const signed = (n) => (n > 0 ? `▲${n}` : n < 0 ? `▼${-n}` : "±0");
  function metricBlock(goal) {
    const l = L();
    const m = (goal.metrics || [])[0];
    if (!m) return h("span", { class: "gd-metric unset", title: l.metric_unset_hint, text: l.metric_unset });
    const hasValue = m.current !== null || m.target !== null;
    return h("span", { class: "gd-metric", title: m.previous ? `${m.text} · ${l.metric_prev(m.previous)}` : m.text },
      m.name ? h("span", { class: "gd-metric-name", text: m.name }) : null,
      hasValue ? h("span", { class: "gd-metric-value" },
        h("b", { text: m.current ?? "—" }), m.target ? h("span", { class: "gd-metric-target", text: ` / ${m.target}` }) : null) : null,
      m.delta !== null && m.delta !== undefined
        ? h("span", { class: "gd-metric-delta " + (m.delta > 0 ? "up" : m.delta < 0 ? "down" : "flat"), text: signed(m.delta) }) : null);
  }

  // What comes next, in one line: the goal's focus (the note) and its first open next action.
  function nextLine(goal) {
    const l = L();
    const step = goal.next_step;
    if (!goal.focus && !step) return null;
    return h("span", { class: "gd-next" },
      goal.focus ? h("span", { class: "gd-focus", title: `${l.focus}: ${goal.focus}`, text: `${l.focus_short}: ${goal.focus}` }) : null,
      step ? h("span", { class: "gd-step", title: `${step.name}: ${step.text}`, text: `▶ ${l.next}: ${step.text}` }) : null);
  }

  // The row and, beside it, one tap to the goal's task box (goaltasks.js): the box opens inside
  // the goal, where it always is, so it is never drawn twice.
  function quickTask(goal) {
    if (!openGoals.has(goal.id)) {
      openGoals.add(goal.id);
      localStorage.setItem("goalsDashOpen", JSON.stringify([...openGoals]));
    }
    window.ConsoleGoalTasks.start(goal.id);
  }

  function rowLine(goal, isOpen, basis) {
    const l = L();
    const composing = window.ConsoleGoalTasks.isOpen(goal);
    return h("div", { class: "gd-row-line" }, row(goal, isOpen, basis),
      h("button", { type: "button", class: "btn gd-quick" + (composing ? " on" : ""), title: l.quick_hint,
        "aria-label": `${l.quick_hint}: ${goal.title}`, "aria-pressed": composing ? "true" : "false",
        onclick: () => quickTask(goal), text: l.quick }));
  }

  function row(goal, isOpen, basis) {
    const l = L();
    const p = goal.progress || { level: "none" };
    const hints = basis === "human" ? l.level_hint : l.level_hint_all;
    return h("button", { type: "button", class: "gd-row", "aria-expanded": isOpen ? "true" : "false",
      title: isOpen ? l.close : l.open_goal, onclick: () => toggle(goal.id) },
      h("span", { class: "gd-caret", "aria-hidden": "true", text: isOpen ? "▾" : "▸" }),
      h("span", { class: "gd-num", text: goal.number || "🧭" }),
      h("span", { class: "gd-head" },
        h("h2", { class: "gd-title" }, goal.focus ? h("span", { class: "gd-star", title: l.focus, text: "★ " }) : null, goal.title),
        nextLine(goal)),
      h("span", { class: "gd-row-side" },
        metricBlock(goal),
        h("span", { class: `gd-level ${p.level}`, title: hints[p.level], text: l.level[p.level] }),
        h("span", { class: "gd-row-num", title: l.touched_hint, text: l.touched_short(p.touched_7 || 0, p.touched_30 || 0) }),
        p.ai_only_7 ? h("span", { class: "gd-ai-only", title: l.ai_only_hint, text: l.ai_only(p.ai_only_7) }) : null,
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
  function metricLine(m) {
    const l = L();
    const value = m.current !== null || m.target !== null ? ` ${m.current ?? "—"}${m.target ? ` / ${m.target}` : ""}` : "";
    const prev = m.previous ? ` (${l.metric_prev(m.previous)}${m.delta !== null && m.delta !== undefined ? ` ${signed(m.delta)}` : ""})` : "";
    return h("li", { text: `${m.name}${value}${prev}`.trim() || m.text });
  }

  // Related pages are plain links: an embedded page was too narrow to read (ADR-0039).
  function pages(goal) {
    const l = L();
    const list = goal.pages || [];
    if (!list.length) return null;
    return h("p", { class: "gd-line gd-pages" }, h("span", { class: "dim", text: `${l.pages}: ` }),
      ...list.flatMap((pg, i) => [i ? " · " : null,
        h("a", { href: pg.url, target: "_blank", rel: "noopener noreferrer", text: `${pg.title} ↗` })]).filter(Boolean));
  }

  function info(goal, note) {
    const l = L();
    const p = goal.progress || { level: "none" };
    const at = note ? `#note/${encodeURI(note)}` : null;
    const metrics = goal.metrics || [];
    return h("div", { class: "gd-info" },
      h("div", { class: "gd-sub-head" },
        h("h3", { class: "gd-sub", text: l.obsidian }),
        at ? h("a", { class: "gd-note-link", href: at, text: l.open_note }) : null),
      metrics.length ? h("div", { class: "gd-line" }, h("span", { class: "dim", text: `${l.metrics}: ` }),
        h("ul", { class: "gd-metric-list" }, ...metrics.map(metricLine))) : null,
      goal.focus ? h("p", { class: "gd-line" }, h("span", { class: "dim", text: `${l.focus}: ` }), goal.focus) : null,
      goal.done_when ? h("p", { class: "gd-line" }, h("span", { class: "dim", text: `${l.done_when}: ` }), goal.done_when) : null,
      goal.why ? h("p", { class: "gd-line" }, h("span", { class: "dim", text: `${l.why}: ` }), goal.why) : null,
      pages(goal),
      h("div", { class: "gd-stats" },
        h("span", { class: "gd-chip", text: goal.due ? l.due(goal.due) : l.no_due }),
        h("span", { class: "gd-chip", text: l.started(p.started_7 || 0, p.started_30 || 0) }),
        h("span", { class: "gd-chip", text: l.done(p.done_30 || 0) }),
        h("span", { class: "gd-chip" + (p.running ? " run" : ""), text: l.running(p.running || 0) }),
        h("span", { class: "gd-chip" + (p.yours ? " you" : ""), text: l.yours(p.yours || 0) }),
        h("span", { class: "gd-chip", text: l.touched(p.touched_7 || 0, p.touched_30 || 0) })));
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
  // take the keyboard focus or a box being typed in with it.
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
    placeAdd(el, actions.add);
    let grid = el.querySelector(":scope > .gd-grid");
    if (!grid) { grid = h("div", { class: "gd-grid" }); el.append(grid); }
    // Goals the person is putting time into now (a "いまの注力" line) come first, starred.
    const active = data.goals.filter((g) => g.state === "active")
      .map((g, i) => [g, i]).sort((a, b) => (b[0].focus ? 1 : 0) - (a[0].focus ? 1 : 0) || a[1] - b[1]).map(([g]) => g);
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
      const rowSig = JSON.stringify([lang, isOpen, goal.number, goal.title, goal.due, goal.progress, goal.metrics,
        goal.focus, goal.next_step, data.basis, window.ConsoleGoalTasks.isOpen(goal)]);
      if (rowSig !== c.sigs.row || !c.row) {
        const next = rowLine(goal, isOpen, data.basis);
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
        place(c, "info", JSON.stringify([lang, goal.done_when, goal.why, goal.due, goal.progress, goal.metrics, goal.focus,
          goal.pages, data.note?.path]), () => info(goal, data.note?.path), c.acts);
      } else if (c.detail) {
        for (const key of ["threads", "acts", "info"]) drop(c, key);
        c.detail.remove();
        c.detail = null;
      }
      c.section.className = `gd-card level-${goal.progress?.level || "none"}` + (isOpen ? " open" : "");
      // Move only what is out of place (a moved node loses focus and scroll).
      if (grid.children[index] !== c.section) grid.insertBefore(c.section, grid.children[index] || null);
    });
    let foot = el.querySelector(":scope > .gd-foot");
    const others = data.goals.length - active.length;
    const nextFoot = others ? h("div", { class: "gd-foot dim", text: L().others(others) }) : null;
    if (foot) foot.remove();
    if (nextFoot) el.append(nextFoot);
  }

  // The goal tree (goaltree.js) shows the same numbers with the same pieces.
  return { paint, hide, strings: L, metricBlock, rateTile };
})();
