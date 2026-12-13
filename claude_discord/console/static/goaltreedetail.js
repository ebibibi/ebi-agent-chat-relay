// The goal tree's detail panel (ADR-0042 preview): what a node's state icons mean, one tap away.
// goaltree.js turns every state icon into a button that opens this panel under its line, on
// the section the icon is about:
//   ⚡ / 🙋      → activity: the threads behind the number, the node's and its descendants'
//                 (the same rule as the server's counts, so the list matches the chip), each
//                 one tap to its thread, "waiting on you" ones to the answer
//   🏁          → milestones, per project; 100% is not the goal done, and "none" is said
//   🎯 / ➡️ …   → outcome, next step and warnings, each with a conversation that asks the
//                 person (POST /workspace/note/ask) and writes the note only once decided
// GTD findings (missing_next, missing_outcome, stalled, review_outcome) come from the tree's
// node.gtd when the server sends them and from GET /goals/tree/check (the panel's warnings).
// Loaded after goaltree.js's globals (h, api, openItem, rel, STATUS_ICON from app.js).
"use strict";

window.ConsoleGoalTreeDetail = (() => {
  // A stalled finding's idle days: evidence.idle_days from the check, days as a fallback.
  const idle = (f) => f.evidence?.idle_days ?? f.days ?? null;
  const STR = {
    en: {
      info: "ⓘ", info_hint: "Details: activity, next step, warnings, milestones",
      close: "Close", panel: (t) => `Details: ${t}`,
      activity: "Activity", next_head: "Next step", outcome_head: "Done when", metric_head: "Metric",
      warn_head: "Warnings", ms_head: "Milestones by project",
      f_yours: (n) => `🙋 Waiting on you ${n}`, f_running: (n) => `⚡ Running ${n}`, f_open: (n) => `🧵 Open ${n}`,
      list_empty: "No thread here.", missing: (n) => `${n} more are not loaded in this window yet`,
      answer: "Answer →", go: "Open →", under: (p) => `in ${p}`,
      touched: (a, b) => `You worked on it ${a}× in 7 days · ${b}× in 30 days`, ai_only: (n) => `AI alone: ${n} in 7 days`,
      last: (t) => `Last activity ${t}`, quiet: "No activity recorded",
      unset: "Not set", next_ask: "🤖 Decide the next step with an AI", outcome_ask: "🎯 Decide done-when with an AI",
      metric_ask: "🤖 Decide a metric with an AI", review_ask: "🤖 Review with an AI", stalled_ask: "🤖 Restart or park it",
      move: "🎯 Choose where it goes",
      ms_none: "No milestones set", ms_note: "100% of the milestones is not the goal achieved: \"done when\" decides that.",
      ms_total: (d, t, p) => `Total ${d}/${t} (${p}%)`, ms_next: (m) => `next: ${m.name}${m.date ? ` (${m.date})` : ""}`,
      ms_empty: "No project below.", warn_none: "Nothing to warn about here.", warn_loading: "Checking…", warn_failed: (e) => `Could not check: ${e}`,
      warn_more: (n) => `…and ${n} more (📋 Mismatches lists all)`,
      chip: { missing_next: "➡️ no next step", missing_outcome: "🎯 no done-when", stalled: "💤 stalled", review_outcome: "🔎 review" },
      chip_hint: "Open the warning and what to do about it",
      found: {
        task_open_thread_done: (f) => `☐ "${f.task}" is unchecked, but its thread is done`,
        task_done_thread_open: (f) => `☑ "${f.task}" is checked, but its thread is still open`,
        status_closed_threads_open: (f) => `status: ${f.status}, but ${f.thread_count} thread(s) are open`,
        pillar_closed_threads_open: (f) => `the goal is ${f.state}, but ${f.thread_count} thread(s) still move under it`,
        record_stale: (f) => `last updated ${f.updated}, but ${f.thread_count} thread(s) moved since`,
        stale_binding: (f) => `${f.count} thread(s) point at a folder that no longer exists${f.guess ? ` (now ${f.guess}?)` : ""}`,
        archived_binding: (f) => `archived to ${f.archive}, but ${f.thread_count} thread(s) are still open: finish them?`,
        loose_node: () => "placed nowhere in the tree",
        unknown_goal: (f) => `goal: ${f.setting} matches no goal`,
        missing_next: () => "no next step is written",
        missing_outcome: () => "done-when is not written",
        stalled: (f) => (idle(f) ? `nothing moved for ${idle(f)} days` : f.since ? `nothing moved since ${f.since}` : "nothing moved for a long time"),
        review_outcome: () => "all milestones are done: is the goal itself done? Review done-when",
      },
      prompt: {
        outcome: (w) => `"${w}" has no done-when yet. Ask me what "done" means here (one question at a time, through a decision card) and propose 2-3 candidates. Write it into the note only after I decide, and do not change anything else.`,
        next: (w) => `"${w}" has no next step. Ask me which concrete next action to take (through a decision card, with 2-3 candidates from the notes and threads). Write it as the next action in status.md only after I decide.`,
        metric: (w) => `"${w}" has no metric. Ask me how to measure it (current / target), with candidates. Write it into the goals note only after I decide.`,
        stalled: (w) => `"${w}" has not moved for a while. Look at its notes and threads, then ask me whether to restart (with the next action), park it (paused), or finish it. Change the note only after I decide.`,
        review: (w) => `All milestones of "${w}" are done. Check done-when against the facts and ask me whether the goal is achieved or what is still missing. Change the note only after I decide.`,
      },
    },
    ja: {
      info: "ⓘ", info_hint: "詳細: 活動・次の一手・警告・マイルストーン",
      close: "閉じる", panel: (t) => `詳細: ${t}`,
      activity: "活動", next_head: "次の一手", outcome_head: "完了条件", metric_head: "メトリック",
      warn_head: "警告", ms_head: "マイルストーンの内訳（プロジェクト別）",
      f_yours: (n) => `🙋 あなた待ち ${n}`, f_running: (n) => `⚡ 実行中 ${n}`, f_open: (n) => `🧵 開いている ${n}`,
      list_empty: "ここにスレッドはありません。", missing: (n) => `ほか${n}件はこの画面にまだ読み込まれていません`,
      answer: "回答する →", go: "開く →", under: (p) => `${p} の中`,
      touched: (a, b) => `あなたが手を動かした: 7日で${a}件 · 30日で${b}件`, ai_only: (n) => `AIだけで動いた: 7日で${n}件`,
      last: (t) => `最後の動き ${t}`, quiet: "動きの記録がありません",
      unset: "未設定", next_ask: "🤖 次の一手をAIと決める", outcome_ask: "🎯 完了条件をAIと決める",
      metric_ask: "🤖 メトリックをAIと決める", review_ask: "🤖 AIと見直す", stalled_ask: "🤖 再開か保留かを決める",
      move: "🎯 置き場所を選ぶ",
      ms_none: "マイルストーン未設定", ms_note: "マイルストーンが100%でも目標の達成ではありません。達成かどうかは完了条件で決めます。",
      ms_total: (d, t, p) => `合計 ${d}/${t}（${p}%）`, ms_next: (m) => `次: ${m.name}${m.date ? `（${m.date}）` : ""}`,
      ms_empty: "配下にプロジェクトがありません。", warn_none: "ここに警告はありません。", warn_loading: "確認中…", warn_failed: (e) => `確認できませんでした: ${e}`,
      warn_more: (n) => `…ほか${n}件（📋 食い違い一覧ですべて見られます）`,
      chip: { missing_next: "➡️ 次の一手なし", missing_outcome: "🎯 完了条件なし", stalled: "💤 停滞", review_outcome: "🔎 要見直し" },
      chip_hint: "警告と、その対処を開く",
      found: {
        task_open_thread_done: (f) => `☐「${f.task}」が未チェックのまま（スレッドは完了）`,
        task_done_thread_open: (f) => `☑「${f.task}」はチェック済みなのにスレッドが開いている`,
        status_closed_threads_open: (f) => `status: ${f.status} なのに開いているスレッド ${f.thread_count}件`,
        pillar_closed_threads_open: (f) => `目標は ${f.state} なのに配下でスレッド ${f.thread_count}件が動いている`,
        record_stale: (f) => `最終更新 ${f.updated} のあとにスレッド ${f.thread_count}件が動いている`,
        stale_binding: (f) => `存在しないフォルダを指すスレッド ${f.count}件${f.guess ? `（いまは ${f.guess}？）` : ""}`,
        archived_binding: (f) => `${f.archive} にアーカイブ済みなのに開いているスレッド ${f.thread_count}件（完了にしてよい？）`,
        loose_node: () => "木のどこにも入っていない",
        unknown_goal: (f) => `goal: ${f.setting} に当たる目標がない`,
        missing_next: () => "次の一手が書かれていない",
        missing_outcome: () => "完了条件が書かれていない",
        stalled: (f) => (idle(f) ? `${idle(f)}日間動きがない` : f.since ? `${f.since} から動きがない` : "長く動きがない"),
        review_outcome: () => "マイルストーンはすべて完了。目標そのものは達成？完了条件で見直す",
      },
      prompt: {
        outcome: (w) => `「${w}」の完了条件がまだ決まっていません。何をもって完了とするかを、判断カードで1問ずつ私に聞いてください（候補を2〜3個添えて）。私が決めたら、その内容だけをノートの完了条件に書いてください。決まるまでノートは変えないでください。`,
        next: (w) => `「${w}」に次の一手が書かれていません。ノートとスレッドから候補を2〜3個出し、どれにするか判断カードで私に聞いてください。決まったら status.md の次のアクションに書いてください。決まるまでノートは変えないでください。`,
        metric: (w) => `「${w}」にメトリック（いまの値と目標値）がありません。何で測るかを候補つきで私に聞き、決まったら目標ノートに書いてください。決まるまでノートは変えないでください。`,
        stalled: (w) => `「${w}」がしばらく動いていません。ノートとスレッドを見たうえで、再開する（次の一手を決める）・保留にする・完了にする のどれにするか私に聞いてください。決まるまでノートは変えないでください。`,
        review: (w) => `「${w}」のマイルストーンはすべて完了しています。完了条件と事実を突き合わせ、目標を達成したのか、まだ何が足りないのかを私に聞いてください。決まるまでノートは変えないでください。`,
      },
    },
  };
  const L = () => STR[document.documentElement.lang === "ja" ? "ja" : "en"];
  const GTD = ["missing_next", "missing_outcome", "stalled", "review_outcome"];

  // The server's rule (goals.py _counts), so a list always matches the number on its chip.
  const isDone = (i) => i.bucket === "done";
  const isRunning = (i) => !isDone(i) && (i.running || i.status === "running");
  const isYours = (i) => !isDone(i) && (i.bucket === "me" || ["waiting", "review", "action", "error"].includes(i.status));
  const FILTERS = { yours: isYours, running: isRunning, open: (i) => !isDone(i) };

  const titleOf = (n) => `${n.number ? `${n.number} ` : ""}${n.title}`;

  // Every node at or under *node*, once each (a broken parent chain must not loop).
  function subtree(nodes, node) {
    const out = [];
    const seen = new Set();
    const walk = (n) => {
      if (!n || seen.has(n.id)) return;
      seen.add(n.id);
      out.push(n);
      for (const id of n.children || []) walk(nodes[id]);
    };
    walk(node);
    return out;
  }

  // The threads behind a chip: [{item, at}] plus how many ids the board has not loaded.
  function threadsOf(nodes, node, filter) {
    const keep = FILTERS[filter] || FILTERS.open;
    const list = [];
    let missing = 0;
    for (const n of subtree(nodes, node)) {
      for (const id of n.items || []) {
        const item = state.byId.get(id);
        if (!item) { missing += 1; continue; }
        if (keep(item)) list.push({ item, at: n });
      }
    }
    list.sort((a, b) => (b.item.last_activity_at || "").localeCompare(a.item.last_activity_at || ""));
    return { list, missing };
  }

  // Milestones of every project at or under *node*; projects without any are listed too.
  function milestoneRows(nodes, node) {
    const projects = subtree(nodes, node).filter((n) => n.kind === "project");
    let done = 0;
    let total = 0;
    for (const p of projects) {
      if (p.milestones?.total) { done += p.milestones.done; total += p.milestones.total; }
    }
    return { projects, done, total };
  }

  // -- building blocks --------------------------------------------------------------------
  const head = (text) => h("h4", { class: "gtd-head", text });

  function askButton(ctx, node, kind, label) {
    const target = ctx.askTarget(node);
    if (!target) return null;
    return h("button", { type: "button", class: "btn gtd-ask", "data-ask": kind, text: label,
      onclick: () => ctx.openAsk(target, L().prompt[kind](titleOf(node))) });
  }

  function activity(ctx, node, filter) {
    const l = L();
    const c = node.counts || {};
    const tabs = [["yours", l.f_yours(c.yours || 0)], ["running", l.f_running(c.running || 0)], ["open", l.f_open(c.open || 0)]];
    const { list, missing } = threadsOf(ctx.data.nodes, node, filter);
    const p = node.progress;
    const latest = list[0]?.item.last_activity_at || threadsOf(ctx.data.nodes, node, "open").list[0]?.item.last_activity_at;
    return h("section", { class: "gtd-sec gtd-activity", "data-sec": "activity" },
      head(l.activity),
      p ? h("p", { class: "gtd-line dim" }, l.touched(p.touched_7 || 0, p.touched_30 || 0),
        p.ai_only_7 ? ` · ${l.ai_only(p.ai_only_7)}` : "") : null,
      h("p", { class: "gtd-line dim", text: latest ? l.last(rel(latest)) : l.quiet }),
      h("div", { class: "gtd-tabs", role: "group", "aria-label": l.activity }, ...tabs.map(([key, text]) =>
        h("button", { type: "button", class: "gtr-chip gtd-tab" + (key === filter ? " on" : ""), "data-filter": key,
          "aria-pressed": key === filter ? "true" : "false", text, onclick: () => ctx.show(node.id, "activity", key) }))),
      list.length ? h("ul", { class: "gtd-threads" }, ...list.map(({ item, at }) =>
        h("li", { class: "gtd-thread" + (isYours(item) ? " you" : isRunning(item) ? " run" : "") },
          h("button", { type: "button", class: "gtd-thread-go", "data-id": item.id, onclick: () => openItem(item.id) },
            h("span", { class: "gtr-thread-st", text: STATUS_ICON[item.status] || "·" }),
            h("span", { class: "gtr-thread-title", text: item.title || item.id }),
            at.id !== node.id ? h("span", { class: "dim gtd-at", text: l.under(at.title) }) : null,
            h("span", { class: "gtd-go", text: isYours(item) ? l.answer : l.go })))))
        : h("p", { class: "dim gtd-line", text: l.list_empty }),
      missing ? h("p", { class: "dim gtd-line", text: l.missing(missing) }) : null);
  }

  function nextStep(ctx, node) {
    const l = L();
    const text = node.next || node.focus;
    const clean = text ? String(text).replace(/\[\[([^\]|]*\|)?([^\]]*)\]\]/g, "$2").replace(/\*\*|`/g, "").trim() : "";
    return h("section", { class: "gtd-sec gtd-next", "data-sec": "next" },
      head(l.next_head),
      clean ? h("p", { class: "gtd-line", text: clean }) : h("p", { class: "gtd-line gtd-unset", text: l.unset }),
      clean ? null : askButton(ctx, node, "next", l.next_ask));
  }

  function outcome(ctx, node) {
    if (node.kind === "context") return null;
    const l = L();
    return h("section", { class: "gtd-sec gtd-outcome", "data-sec": "outcome" },
      head(l.outcome_head),
      node.done_when ? h("p", { class: "gtd-line", text: node.done_when }) : h("p", { class: "gtd-line gtd-unset", text: l.unset }),
      node.done_when ? null : askButton(ctx, node, "outcome", l.outcome_ask));
  }

  function metric(ctx, node) {
    if (node.kind !== "pillar") return null;
    const l = L();
    const d = window.ConsoleGoalsDash;
    const has = (node.metrics || []).length > 0;
    return h("section", { class: "gtd-sec gtd-metric", "data-sec": "metric" },
      head(l.metric_head),
      has && d ? h("div", { class: "gtd-line" }, d.metricBlock(node)) : h("p", { class: "gtd-line gtd-unset", text: l.unset }),
      has ? null : askButton(ctx, node, "metric", l.metric_ask));
  }

  function milestones(ctx, node) {
    const l = L();
    const { projects, done, total } = milestoneRows(ctx.data.nodes, node);
    const rows = projects.map((p) => {
      const m = p.milestones;
      const pct = m?.total ? Math.round((m.done / m.total) * 100) : null;
      return h("li", { class: "gtd-ms-row" + (pct === null ? " unset" : ""), "data-node": p.id },
        h("span", { class: "gtd-ms-name", text: p.title }),
        pct === null ? h("span", { class: "gtd-unset", text: l.ms_none }) : h("span", { class: "gtr-ms" },
          h("span", { class: "gtr-bar", role: "img", "aria-label": `${m.done}/${m.total}` }, h("i", { style: { width: `${pct}%` } })),
          h("span", { text: `${m.done}/${m.total} ${pct}%` })),
        m?.next ? h("span", { class: "dim gtd-ms-next", text: l.ms_next(m.next) }) : null);
    });
    return h("section", { class: "gtd-sec gtd-milestones", "data-sec": "milestones" },
      head(l.ms_head),
      rows.length ? h("ul", { class: "gtd-ms" }, ...rows) : h("p", { class: "dim gtd-line", text: l.ms_empty }),
      total ? h("p", { class: "gtd-line gtd-ms-total", text: l.ms_total(done, total, Math.round((done / total) * 100)) }) : null,
      h("p", { class: "gtd-line gtd-ms-note", text: l.ms_note }));
  }

  // The action a finding offers: a conversation that asks the person, or the move menu.
  function action(ctx, f, anchorNode) {
    const l = L();
    const node = (f.node && ctx.data.nodes[f.node]) || anchorNode;
    if (!node) return null;
    if (f.kind === "missing_next") return askButton(ctx, node, "next", l.next_ask);
    if (f.kind === "missing_outcome") return askButton(ctx, node, "outcome", l.outcome_ask);
    if (f.kind === "stalled") return askButton(ctx, node, "stalled", l.stalled_ask);
    if (f.kind === "review_outcome") return askButton(ctx, node, "review", l.review_ask);
    if (f.kind === "unknown_goal" && node.kind !== "pillar") {
      return h("button", { type: "button", class: "btn gtd-move", text: l.move, onclick: (e) => ctx.picker(node, e.currentTarget) });
    }
    return null;
  }

  function describe(f) {
    const say = L().found[f.kind];
    return say ? say(f) : f.kind;
  }

  // Warnings: what the tree already says (node.gtd, an unknown goal:) and, once fetched, what
  // the rules find in this branch.
  const fetched = new Map();
  function warnings(ctx, node) {
    const l = L();
    const own = [...(node.gtd || [])];
    if (node.unknown) own.push({ kind: "unknown_goal", node: node.id, setting: node.setting });
    const key = `${node.id}|${ctx.data.sig || ""}`;
    let got = fetched.get(key);
    if (!got) {
      got = { loading: true };
      fetched.set(key, got);
      // Only the warnings are replaced when the answer comes: focus and scroll stay put.
      const refresh = () => {
        const old = document.querySelector(`.gtd-panel[data-node="${CSS.escape(node.id)}"] .gtd-warnings`);
        if (old) old.replaceWith(warnings(ctx, node));
      };
      api(`/goals/tree/check?node=${encodeURIComponent(node.id)}`).then((r) => {
        fetched.set(key, { report: r });
        refresh();
      }, (err) => { fetched.set(key, { error: err.message }); refresh(); });
    }
    const seen = new Set(own.map((f) => `${f.kind}|${f.node || ""}`));
    const more = (got.report?.findings || []).filter((f) => !seen.has(`${f.kind}|${f.node || ""}`));
    const all = [...own, ...more];
    const hidden = got.report ? Math.max(0, (got.report.total || 0) - (got.report.findings || []).length) : 0;
    return h("section", { class: "gtd-sec gtd-warnings", "data-sec": "warnings" },
      head(l.warn_head),
      all.length ? h("ul", { class: "gtd-warn-list" }, ...all.map((f) => h("li", { class: "gtd-warn", "data-kind": f.kind },
        f.node && f.node !== node.id ? h("span", { class: "dim gtd-at", text: ctx.data.nodes[f.node]?.title || f.path || "" }) : null,
        h("span", { class: "gtd-warn-text", text: describe(f) }),
        action(ctx, f, node))))
        : h("p", { class: "dim gtd-line", text: got.loading ? l.warn_loading : got.error ? l.warn_failed(got.error) : l.warn_none }),
      hidden ? h("p", { class: "dim gtd-line", text: l.warn_more(hidden) }) : null);
  }

  // -- the panel --------------------------------------------------------------------------
  // ctx: {data, show(id, section, filter), close(), askTarget(node), openAsk(target, text),
  //       picker(node, anchor)}  — goaltree.js owns which panel is open.
  function panel(ctx, node, section, filter) {
    const l = L();
    const parts = {
      activity: () => activity(ctx, node, filter || "yours"),
      next: () => nextStep(ctx, node),
      outcome: () => outcome(ctx, node),
      metric: () => metric(ctx, node),
      warnings: () => warnings(ctx, node),
      milestones: () => milestones(ctx, node),
    };
    // The section the icon was about comes first; the rest follow in a fixed order.
    const order = [section, ...Object.keys(parts).filter((k) => k !== section)].filter((k) => parts[k]);
    // title "" keeps the line's "why" tooltip off the whole panel.
    const el = h("div", { class: "gtd-panel", role: "region", "aria-label": l.panel(titleOf(node)), "data-node": node.id, title: "",
      "data-sec": section, tabindex: "-1" },
      h("div", { class: "gtd-bar" },
        h("strong", { class: "gtd-title", text: l.panel(titleOf(node)) }),
        h("button", { type: "button", class: "btn ghost gtd-close", text: l.close, onclick: () => ctx.close() })),
      ...order.map((k) => parts[k]()));
    el.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); ctx.close(); } });
    return el;
  }

  // The GTD chips on a line (node.gtd from the server), each opening the warnings.
  function chips(node, open) {
    const l = L();
    const kinds = [...new Set((node.gtd || []).map((f) => f.kind).filter((k) => GTD.includes(k)))];
    return kinds.map((k) => h("button", { type: "button", class: `gtr-chip gtd-chip ${k}`, "data-kind": k,
      title: l.chip_hint, text: l.chip[k], onclick: () => open(node, "warnings") }));
  }

  const infoButton = (node, open) => h("button", { type: "button", class: "btn ghost gtr-info", title: L().info_hint,
    "aria-label": L().info_hint, text: L().info, onclick: () => open(node, "activity") });

  return { panel, chips, infoButton, action, describe, strings: L, GTD, threadsOf, milestoneRows };
})();
