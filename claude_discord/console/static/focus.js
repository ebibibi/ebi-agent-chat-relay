// The "Focus" view: what the human can do now, one ranking across every list. Three axes
// stay apart. Importance (the server's score: priority, deadline, whose move it is) orders
// the rows. Readiness decides whether a row is here at all: anything waiting (for a time, a
// person, a job) goes to "Waiting", soonest first, and comes back once its time has come.
// Place: work bound to a location or device ("home", "office", "work PC") shows a 📍 tag,
// and once the human says where they are — one place or several (home and the work PC) —
// work bound to none of them moves to its own group, so "Do this first" is always
// something that can be done here and now.
// Time: the model also estimates how long your part takes before the agent can carry on —
// ⚡ quick (a yes/no, a choice), ⏱ short (read or check something), 🧘 deep (real work).
// Each row shows it; the bar above the list narrows Focus to one bucket, and the
// "work through" button there runs that bucket one thread at a time (zen.js).
// Priority, deadline, readiness and place come from a fast model where nobody set them.
// Readiness can be overridden ("can do now" / "waiting"); on a thread the override lasts
// until the conversation moves again, then the model's fresh guess takes over.
// Below the ranking every other unfinished item is listed once (restSections): Focus never
// hides open work, it only orders it.
// Loaded before app.js, which calls rows() from visibleRows() and note() from rowNode().
"use strict";

window.ConsoleFocus = (() => {
  const ranked = (i) => i.focus !== null && i.focus !== undefined;
  const byImportance = (a, b) => b.focus - a.focus ||
    (a.due_at || "9999").localeCompare(b.due_at || "9999") ||
    (a.last_activity_at || "").localeCompare(b.last_activity_at || "");
  const readyAt = (i) => (i.ai && i.ai.ready_at) || "9999";

  // Where the human is now: any number of places, matched with OR; none means "don't filter
  // by place". Remembered per browser; an older single-place setting carries over.
  function loadHere() {
    const raw = localStorage.getItem("here") || "";
    try {
      const list = JSON.parse(raw);
      if (Array.isArray(list)) return new Set(list.filter((p) => typeof p === "string" && p));
    } catch { /* a plain place name from before */ }
    return new Set(raw ? [raw] : []);
  }
  let here = loadHere();
  const elsewhere = (i) => Boolean(here.size && i.place && !here.has(i.place));
  function saveHere(next) {
    here = next;
    localStorage.setItem("here", JSON.stringify([...here]));
    render();
  }
  const toggleHere = (place) => {
    const next = new Set(here);
    if (next.has(place)) next.delete(place); else next.add(place);
    saveHere(next);
  };

  // How long your part takes: one bucket at a time, or all. Remembered per browser.
  const EFFORTS = ["quick", "short", "deep"];
  const EFFORT_ICON = { quick: "⚡", short: "⏱", deep: "🧘" };
  let effort = EFFORTS.includes(localStorage.getItem("focusEffort")) ? localStorage.getItem("focusEffort") : "";
  const effortOk = (i) => !effort || i.effort === effort;
  const effortChosen = () => effort;
  const effortLabel = (e) => `${EFFORT_ICON[e]} ${T.effort[e]}`;
  function setEffort(next) {
    effort = next;
    localStorage.setItem("focusEffort", next);
    render();
  }

  // "⚡ 2 min" on a row: the model's estimate of the human's part.
  function effortTag(item) {
    if (!item.effort) return null;
    const minutes = item.ai && item.ai.minutes;
    return h("span", { class: `tag effort ${item.effort}`, title: T.effort_hint,
      text: `${EFFORT_ICON[item.effort]} ${minutes ? T.effort_min(minutes) : T.effort[item.effort]}` });
  }

  function effortBar(items) {
    const here = items.filter((i) => ranked(i) && i.actionable !== false && !elsewhere(i));
    const n = (e) => here.filter((i) => i.effort === e).length;
    const chip = (key, label) => h("button", { type: "button", class: "chip" + (effort === key ? " on" : ""),
      "aria-pressed": effort === key ? "true" : "false", onclick: () => setEffort(key), text: label });
    return h("li", { class: "effort-bar" }, h("span", { class: "dim", text: T.effort_bar, title: T.effort_hint }),
      chip("", T.effort_all),
      ...EFFORTS.map((e) => chip(e, `${effortLabel(e)} ${n(e)}`)),
      window.ConsoleZen ? window.ConsoleZen.startButton() : null);
  }

  function placeBar() {
    const known = window.ConsolePlaces.names();
    for (const p of here) if (!known.includes(p)) known.push(p);
    const chip = (on, label, onclick) => h("button", { type: "button", class: "chip" + (on ? " on" : ""),
      "aria-pressed": on ? "true" : "false", onclick, text: label });
    return h("li", { class: "place-bar" }, h("span", { class: "dim", text: T.here, title: T.here_hint }),
      chip(!here.size, T.anywhere, () => saveHere(new Set())),
      ...known.map((p) => chip(here.has(p), `📍 ${p}`, () => toggleHere(p))),
      h("button", { type: "button", class: "chip ghost", title: T.place_manage,
        onclick: () => window.ConsolePlaces.manage(), text: `⚙ ${T.place_manage}` }));
  }

  // The guide card above the list (server: guide.py): the next move and why, decisions to
  // take together, a plain "nothing needs you" when that is true, and — only with an Ebi
  // Workspace — finished work whose records were not updated. Without a Workspace the
  // server sends drift: null and that part simply does not exist.
  let guide = null;
  const setGuide = (next) => { guide = next; };
  const link = (id, label, cls) => h("button", { type: "button", class: "guide-link" + (cls ? " " + cls : ""),
    onclick: () => openItem(id, { keepScroll: true }), text: label });

  function nextMove(g, byId) {
    // Re-check the latest board: a candidate may have acquired a parent.
    const direct = g.next.filter((n) => {
      const item = byId.get(n.id);
      return item && !item.parent_id && item.actionable === true && item.focus != null &&
        item.needs_human !== false && !item.running && !item.queued;
    });
    const calm = g.calm || !direct.length;
    const pick = direct.find((n) => !elsewhere(byId.get(n.id) || n));
    if (!pick) {
      const counts = T.guide_counts(g.counts);
      return [
        h("div", { class: "guide-calm", text: calm ? T.guide_calm : T.guide_elsewhere(direct.length) }),
        counts ? h("div", { class: "dim", text: counts }) : null,
        calm && (g.counts.running || g.counts.waiting) ? h("div", { class: "dim", text: T.guide_calm_more }) : null,
      ];
    }
    const reasons = pick.reasons.map((r) => T.guide_reasons[r]).filter(Boolean);
    return [
      link(pick.id, pick.title || T.guide_open, "guide-next"),
      reasons.length ? h("div", { class: "guide-reasons" },
        ...reasons.map((r) => h("span", { class: "tag", text: r }))) : null,
      pick.next_step ? h("div", { class: "next", text: `→ ${pick.next_step}` }) : null,
      pick.why ? h("div", { class: "dim", text: pick.why }) : null,
      pick.unblocks ? h("div", { class: "guide-unblocks", text: T.guide_unblocks }) : null,
    ];
  }

  function section(title, entries) {
    if (!entries.length) return null;
    return h("div", { class: "guide-section" }, h("div", { class: "guide-head", text: title }),
      h("ul", { class: "guide-list" }, ...entries.map((e) => h("li", {}, e))));
  }

  // Keep disclosures open through board refreshes and multi-select filter changes.
  let filtersOpen = false;
  let guideOpen = false;
  function disclosure(cls, label, open, setOpen) {
    return h("button", { type: "button", class: "btn " + cls, text: label,
      "aria-expanded": String(open), onclick: (e) => {
        open = !open;
        setOpen(open);
        e.currentTarget.setAttribute("aria-expanded", String(open));
      } });
  }

  function filters() {
    const count = [window.ConsoleWsFilter.active(), window.ConsoleStatusFilter.active(), here.size, effort]
      .filter(Boolean).length;
    const label = document.documentElement.lang === "ja" ? "絞り込み・連続処理" : "Filters & queue";
    return h("li", { class: "focus-tools" },
      disclosure("focus-filters", label + (count ? ` (${count})` : ""), filtersOpen, v => { filtersOpen = v; }));
  }

  function card(items) {
    if (!guide || !Array.isArray(guide.next)) return null;
    const byId = new Map(items.map((i) => [i.id, i]));
    const batches = (guide.batches || []).map((b) => link(b.root_id, T.guide_batch(b.title || b.root_id, b.items.length)));
    const drift = (guide.drift || []).map((d) => h("span", {}, link(d.id, d.title || d.id),
      h("span", { class: "dim", text: ` — ${d.kind === "task_open" ? T.guide_task_open(d.task) : T.guide_record_stale}` })));
    const [headline, ...details] = nextMove(guide, byId);
    const extra = batches.length + drift.length;
    const label = document.documentElement.lang === "ja" ? "詳細" : "Details";
    return h("li", { class: "guide-card" },
      h("div", { class: "guide-head", text: T.guide_title },
        (extra || details.some(Boolean)) ? disclosure("guide-toggle", label + (extra ? ` (+${extra})` : ""),
          guideOpen, v => { guideOpen = v; }) : null),
      headline, ...details,
      section(T.guide_batches, batches),
      section(T.guide_drift, drift));
  }

  // Below the ranking, everything else that is still open, so Focus never hides a thread
  // that is not finished. Each unfinished item lands in exactly one place: the ranked groups
  // above, or one of these. Agents' work and items the model does not see as the human's
  // move are listed open; completion candidates and items a filter hid are folded behind a
  // count, one tap away. The text lives here so app.js (shared with other work) is untouched.
  const REST_TEXT = {
    en: { other: "📂 Other open items", agents: "🤖 Agents working", candidates: "🏁 Completion candidates",
      filtered: "🔍 Hidden by filters", show: "Show", hide: "Hide",
      hint: "Everything not finished is listed somewhere in Focus. Ranked work stays on top." },
    ja: { other: "📂 その他の未完了", agents: "🤖 AIが作業中", candidates: "🏁 完了候補",
      filtered: "🔍 絞り込みで非表示", show: "表示", hide: "畳む",
      hint: "完了していないものは、すべて今やることのどこかに出ます。上の並びは今やること順です。" },
  };
  const restText = () => REST_TEXT[document.documentElement.lang === "ja" ? "ja" : "en"];
  // Which lower sections are open. Candidates and filtered items start folded: there can be
  // hundreds of candidates, and a filter was chosen on purpose.
  const REST_DEFAULT_OPEN = { other: true, agents: true, candidates: false, filtered: false };
  const REST_KEY = "focusRestOpen";
  const restOpen = (() => {
    try { return { ...REST_DEFAULT_OPEN, ...JSON.parse(localStorage.getItem(REST_KEY) || "{}") }; }
    catch { return { ...REST_DEFAULT_OPEN }; }
  })();
  function toggleRest(key) {
    restOpen[key] = !restOpen[key];
    localStorage.setItem(REST_KEY, JSON.stringify(restOpen));
    render();
  }
  const isOpen = (i) => i.bucket !== "done" && i.bucket !== "standing";
  const HUMAN_MARKS = ["error", "action", "review", "waiting"];
  const humanMark = (i) => { const n = HUMAN_MARKS.indexOf(i.status); return n < 0 ? HUMAN_MARKS.length : n; };
  const byRecent = (a, b) => (b.last_activity_at || b.created_at || "").localeCompare(a.last_activity_at || a.created_at || "");
  const agentWork = (i) => Boolean(i.running || i.queued || i.bucket === "ai");

  // The open items Focus has not listed above, split into the four lower sections.
  function restSections(items, listed) {
    const rest = items.filter((i) => isOpen(i) && !listed.has(i.id));
    // Items a list filter (status chips, Workspace chips, a saved view or a search) kept out
    // of `items` altogether; pinned ones are already on top of the view.
    const passed = new Set(items.map((i) => i.id));
    const all = (typeof state !== "undefined" && Array.isArray(state.items)) ? state.items : items;
    const filteredOut = all.filter((i) => isOpen(i) && !passed.has(i.id) && !(i.pinned_at));
    const byEffort = rest.filter((i) => ranked(i) && !effortOk(i));
    const left = rest.filter((i) => !(ranked(i) && !effortOk(i)));
    return [
      { key: "other", list: left.filter((i) => !agentWork(i) && i.bucket !== "candidate")
        .sort((a, b) => humanMark(a) - humanMark(b) || byRecent(a, b)) },
      { key: "agents", list: left.filter(agentWork).sort(byRecent) },
      { key: "candidates", list: left.filter((i) => !agentWork(i) && i.bucket === "candidate").sort(byRecent) },
      { key: "filtered", list: [...byEffort.sort(byImportance), ...filteredOut.sort(byRecent)] },
    ];
  }

  function restHeader(key, list) {
    const n = list.length;
    const open = restOpen[key];
    const t = restText();
    // Candidates can be finished all at once from here, folded or not (bulk.js).
    const all = key === "candidates" ? window.ConsoleBulk?.candidatesButton(list.map((i) => i.id), "focus-rest-all") : null;
    return h("li", { class: `group focus-rest focus-rest-${key}` + (all ? " has-all" : "") },
      h("button", { type: "button", class: "focus-rest-toggle", "aria-expanded": open ? "true" : "false",
        title: t.hint, onclick: () => toggleRest(key) },
        h("span", { class: "focus-rest-caret", text: open ? "▾" : "▸" }),
        h("span", { class: "focus-rest-label", text: t[key] }),
        h("span", { class: "focus-rest-count", text: String(n) }),
        h("span", { class: "focus-rest-action dim", text: open ? t.hide : t.show })), all);
  }

  // The rows under the ranking: each lower section with its count, open or folded.
  function restRows(items, above) {
    const out = [];
    // A thread family is drawn once, where its first member appears (family.js groupRows);
    // a child whose family is already on screen above is reached through it, not counted here.
    const byId = (typeof state !== "undefined" && state.byId) || new Map(items.map((i) => [i.id, i]));
    const rootOf = (i) => {
      const seen = new Set();
      while (i.parent_id && byId.has(i.parent_id) && !seen.has(i.id)) { seen.add(i.id); i = byId.get(i.parent_id); }
      return i.id;
    };
    const placed = new Set([...byId.values()].filter((i) => i.pinned_at && isOpen(i)).map(rootOf));
    for (const i of above) placed.add(rootOf(i));
    for (const section of restSections(items, new Set(above.map((i) => i.id)))) {
      // Members of one family within a section share its card there, so they still count.
      const list = section.list.filter((i) => !placed.has(rootOf(i)));
      const { key } = section;
      // Only a section that is open draws its families; a folded one leaves them to later ones.
      if (restOpen[key]) list.forEach((i) => placed.add(rootOf(i)));
      if (!list.length) continue;
      out.push({ node: restHeader(key, list) });
      if (restOpen[key]) out.push(...list.map((item) => ({ item, depth: 0 })));
    }
    return out;
  }

  function rows(items) {
    const live = items.filter((i) => ranked(i) && effortOk(i));
    const now = live.filter((i) => i.actionable !== false && !elsewhere(i)).sort(byImportance);
    const away = live.filter((i) => i.actionable !== false && elsewhere(i)).sort(byImportance);
    const later = live.filter((i) => i.actionable === false)
      .sort((a, b) => readyAt(a).localeCompare(readyAt(b)) || byImportance(a, b));
    const out = [];
    out.push({ node: placeBar() });
    out.push({ node: effortBar(items) });
    // Ebi Workspace (focusws.js): today's plan, its ranked next actions after the AI work
    // that is ready here, and its waiting-for list beside the waiting threads.
    const ws = window.ConsoleFocusWorkspace;
    const node = (n) => { if (n) out.push({ node: n }); };
    node(ws?.planCard());
    const add = (label, list) => {
      if (list.length) out.push({ group: label }, ...list.map((item) => ({ item, depth: 0 })));
    };
    add(T.focus_first, now.slice(0, 1));
    add(T.focus_next, now.slice(1));
    node(ws?.toldCard());
    node(ws?.tasksCard());
    node(ws?.stalledCard());
    add(T.focus_elsewhere, away);
    add(T.focus_waiting, later);
    node(ws?.waitingCard());
    out.push(...restRows(items, [...now, ...away, ...later]));
    return out;
  }

  function count(items) {
    return items.filter((i) => ranked(i) && i.actionable !== false && !elsewhere(i)).length;
  }

  function waitText(ai) {
    const when = ai.ready_at ? T.focus_from(shortDate(ai.ready_at)) : "";
    return `⏳ ${[when, ai.waiting_for].filter(Boolean).join(" · ") || T.focus_waiting}`;
  }

  const yours = (item) => item.readiness_by === "you";
  const setReadiness = (item, readiness) => patch(item.id, { readiness });

  // The ⏳/▶ button in the detail header: what Focus believes, one click to flip it.
  // Dashed like the 📍 button while it is the model's guess. Only for the human's own work.
  function readyToggle(item) {
    if (!ranked(item)) return null;
    const waiting = item.actionable === false;
    return h("button", { class: "btn d-ready" + (yours(item) ? " on" : " ai"), type: "button",
      title: yours(item) ? T.ready_yours : T.ready_hint, "aria-pressed": waiting ? "true" : "false",
      onclick: () => setReadiness(item, waiting ? "now" : "waiting"),
      text: waiting ? `⏳ ${T.ready_wait}` : `▶ ${T.ready_now}` });
  }

  // The 📍 tag on a row's meta line, in every list.
  function placeTag(item) {
    if (!item.place) return null;
    return h("span", { class: "tag place" + (item.place_by === "ai" ? " ai" : "") + (elsewhere(item) ? " away" : ""),
      title: item.place_by === "ai" ? T.ai_set : T.place, text: `📍 ${item.place}` });
  }

  // Under the row's meta line: what it waits for, or the next step and why it ranks.
  // A waiting row carries a "can do now" button, for when the model misread the wait.
  function note(item) {
    const ai = item.ai || (yours(item) ? {} : null);
    if (!ai) return null;
    const waiting = item.actionable === false;
    const wait = yours(item) ? `⏳ ${T.ready_wait} 👤` : waitText(ai);
    return h("div", { class: "ai-note" + (waiting ? " waiting" : "") },
      waiting ? h("span", { class: "wait", title: yours(item) ? T.ready_yours : "", text: wait }) : null,
      waiting ? h("button", { type: "button", class: "chip ready-now", title: T.ready_hint,
        onclick: (e) => { e.stopPropagation(); setReadiness(item, "now"); }, text: `▶ ${T.ready_now}` }) : null,
      ai.next_step ? h("span", { class: "next", text: `→ ${ai.next_step}` }) : null,
      ai.reason ? h("span", { class: "why", text: ai.reason }) : null);
  }

  // In the detail drawer: what the model guessed, including fields a human overrode.
  function drawerLine(item) {
    const ai = item.ai;
    if (!ai) return null;
    const bits = [`P${ai.priority}`];
    if (ai.due_at) bits.push(`${T.due} ${shortDate(ai.due_at)}`);
    bits.push(ai.ready === false ? waitText(ai) : `▶ ${T.focus_ready}`);
    if (ai.place) bits.push(`📍 ${ai.place}`);
    if (ai.minutes) bits.push(`${EFFORT_ICON[item.effort] || "⏱"} ${T.effort_min(ai.minutes)}`);
    return h("div", { class: "controls ai-line" },
      h("span", { class: "dim", text: `🤖 ${T.ai_guess}` }),
      h("span", { text: bits.join(" · ") }),
      ai.reason ? h("span", { class: "dim", text: ai.reason }) : null,
      ai.next_step ? h("span", { text: `→ ${ai.next_step}` }) : null,
      yours(item) ? h("button", { type: "button", class: "btn", title: T.ready_yours,
        onclick: () => setReadiness(item, null), text: `🤖 ${T.ready_back_ai}` }) : null);
  }

  return { rows, card, filters, count, note, drawerLine, placeTag, setGuide, readyToggle,
    elsewhere, byImportance, effortOk, effortChosen, effortLabel, effortTag };
})();
