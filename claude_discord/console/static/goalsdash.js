// The goals dashboard (ADR-0036): the Console's first screen. Each goal of the goals note with
// its words (title, done-when, why, due), how much work it got lately and how that reads
// (worked on / little / not at all), the dashboards the note embeds for it, and on top the share
// of recent work that serves a goal at all. The numbers come from GET /goals (goals.py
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
      tree: "🌳 Threads", open: "↗ Open", not_allowed: (o) => `Not embedded: add "frame: ${o}" to the goals config file (or CCDB_CONSOLE_FRAME_ORIGINS) to show it here.`,
      fallback: "Blank? Open it in a new tab.", others: (n) => `${n} paused or done`, title: "🧭 Goals",
      source: "Goals note:", tree_all: "🌳 All threads by goal",
    },
    ja: {
      rate: "目標に紐づいた仕事の率", days: (n) => `直近${n}日`, none_yet: "まだ仕事なし",
      unlinked: (n, d) => `直近${d}日で目標に紐づかない仕事 ${n}件 →`, all_linked: "すべての仕事が目標に紐づいています",
      level: { good: "🟢 ちゃんとやっている", low: "🟡 少ない", none: "🔴 全然取り組めていない" },
      level_hint: { good: "直近7日に動いたスレッドが3件以上", low: "直近30日に動きはあるが、今週は3件未満", none: "直近30日に動いたスレッドなし" },
      started: (a, b) => `始めた ${a}件（7日）· ${b}件（30日）`, done: (n) => `✅ 完了 ${n}件（30日）`,
      running: (n) => `⚡ 実行中 ${n}`, yours: (n) => `🙋 あなた待ち ${n}`, touched: (a, b) => `動いた ${a}件（7日）· ${b}件（30日）`,
      done_when: "達成の定義", why: "なぜ", due: (d) => `期限 ${d}`, no_due: "期限なし",
      tree: "🌳 スレッドを見る", open: "↗ 開く", not_allowed: (o) => `埋め込みは許可されていません。目標の設定ファイルに「frame: ${o}」を足すと（または CCDB_CONSOLE_FRAME_ORIGINS）ここに表示されます。`,
      fallback: "表示されないときは新しいタブで開いてください。", others: (n) => `止めた・達成した目標 ${n}件`, title: "🧭 目標",
      source: "正本:", tree_all: "🌳 目標ごとのスレッド一覧",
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

  // -- one goal -------------------------------------------------------------------------
  function info(goal, actions) {
    const l = L();
    const p = goal.progress || { level: "none" };
    return h("div", { class: "gd-info" },
      h("div", { class: "gd-head" },
        h("span", { class: "gd-num", text: goal.number || "🧭" }),
        h("h2", { class: "gd-title", text: goal.title }),
        h("span", { class: `gd-level ${p.level}`, title: l.level_hint[p.level], text: l.level[p.level] })),
      goal.done_when ? h("p", { class: "gd-line" }, h("span", { class: "dim", text: `${l.done_when}: ` }), goal.done_when) : null,
      goal.why ? h("p", { class: "gd-line" }, h("span", { class: "dim", text: `${l.why}: ` }), goal.why) : null,
      h("div", { class: "gd-stats" },
        h("span", { class: "gd-chip", text: goal.due ? l.due(goal.due) : l.no_due }),
        h("span", { class: "gd-chip", text: l.started(p.started_7 || 0, p.started_30 || 0) }),
        h("span", { class: "gd-chip", text: l.done(p.done_30 || 0) }),
        h("span", { class: "gd-chip" + (p.running ? " run" : ""), text: l.running(p.running || 0) }),
        h("span", { class: "gd-chip" + (p.yours ? " you" : ""), text: l.yours(p.yours || 0) }),
        h("span", { class: "gd-chip", text: l.touched(p.touched_7 || 0, p.touched_30 || 0) })),
      h("div", { class: "gd-actions" },
        h("button", { type: "button", class: "btn ghost gd-tree", onclick: () => actions.showTree(goal.id), text: l.tree })));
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
    active.forEach((goal, index) => {
      let c = cards.get(goal.id);
      if (!c) {
        c = { section: h("section", { class: "gd-card", "data-goal-id": goal.id }), info: null, acts: null, actSig: null, embeds: null, embedSig: null };
        cards.set(goal.id, c);
      }
      const nextInfo = info(goal, actions);
      if (c.info) c.info.replaceWith(nextInfo); else c.section.append(nextInfo);
      c.info = nextInfo;
      // What can be done for the goal (goaltasks.js): redrawn only when it changed, and never
      // under the person's fingers (a box being typed in keeps its text, focus and caret).
      const tasks = window.ConsoleGoalTasks;
      const actSig = tasks.signature(goal);
      const typing = c.acts && c.acts.contains(document.activeElement) && document.activeElement.matches("textarea, input, select");
      if (actSig !== c.actSig && !typing) {
        const next = h("div", { class: "gd-acts" }, tasks.block(goal));
        if (c.acts) c.acts.replaceWith(next); else c.info.after(next);
        c.acts = next;
        c.actSig = actSig;
      }
      if (c.acts.previousElementSibling !== c.info) c.info.after(c.acts);
      // The frames are rebuilt only when the goal's dashboards change.
      const sig = JSON.stringify([goal.dashboards || [], document.documentElement.lang]);
      if (sig !== c.embedSig) {
        const next = embeds(goal);
        if (c.embeds) c.embeds.replaceWith(next); else c.section.append(next);
        c.embeds = next;
        c.embedSig = sig;
      }
      c.section.className = `gd-card level-${goal.progress?.level || "none"}`;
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
