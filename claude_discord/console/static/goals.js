// The "Goals" view: what the person is working toward, each goal with the threads that work
// toward it. The goals are ### headings in one Markdown note in the Ebi Workspace vault
// (GET /goals); this view only shows them and sends a person's edits back (POST /goals),
// which the server writes into the note with a revision check. Threads are the board's own
// rows, so opening, replying and finishing work as in every other list. Which goal a thread
// belongs to is worked out on the server (a person's choice, the thread's Workspace project,
// its parent); a person changes it with the 🧭 chip under the row, stored as a goal:<id> tag.
// Loaded before app.js, which calls rows() from viewRows() and note() from rowNode().
"use strict";

window.ConsoleGoals = (() => {
  const VIEW = "goals";
  const RELOAD_MS = 15000;
  const STR = {
    en: {
      title: "🧭 Goals", source: "Source:", active: (n, l) => (l ? `${n} of ${l} active` : `${n} active`),
      add: "＋ Write a goal", show_paused: "Show paused and done", hide_paused: "Hide paused and done",
      done_when: "Done when:", no_due: "no due date", due: (d, x) => `due ${d}${x}`, left: (n) => ` · ${n} d left`,
      overdue: (n) => ` · ${n} d over`, running: "⚡ running", yours: "🙋 yours", done7: "✅ done in 7 d",
      quiet: "⚠ quiet for 14 days", milestones: "Milestones", next: "next:", project_add: "＋ project",
      none_yet: "No thread works toward this goal yet.", outside: "Projects moving outside your goals",
      unlinked: "Not linked to a goal", deliverables: "📦", edit: "✏️ Edit", save: "Save", cancel: "Cancel",
      pause: "⏸ Pause", complete: "✅ Done", resume: "▶ Resume", up: "↑", down: "↓",
      f_title: "Goal", f_done: "Done when (how you will know)", f_due: "Due (YYYY-MM-DD or YYYY-MM)",
      over_limit: (l) => `This makes more than ${l} active goals. Pause one first?`,
      conflict: "The note changed elsewhere; reloaded. Try again.", saved: "Saved to the note",
      setup: "Choose the Markdown note that holds your goals (vault path, e.g. 02_Contexts/Me/goals.md). Each ### heading under ## Goals is a goal.",
      setup_save: "Use this note", no_workspace: "Goals need an Ebi Workspace vault.",
      missing: (p) => `The goals note ${p} is missing or hidden.`, loading: "Loading goals…",
      pick: "Goal", pick_auto: "Automatic", pick_none: "No goal", placed: { chosen: "your choice", project: "from the project", parent: "from the parent", context: "from the context" },
      context_hint: "Threads bound to this context, or to a project in it that no goal links, go under this goal",
      project_pick: "Link a Workspace project", state: { paused: "⏸ paused", done: "✅ done" },
      start: "＋ Start work on this goal", start_ph: "What should the AI do for this goal? First line = title. Ctrl+Enter sends",
      start_send: "Start", started: "Started under the goal", into_goal: "Put under a goal ▾", into_pick: "Put this project under",
      yours_total: (n) => `🙋 ${n} waiting on you`, nothing_yours: "Nothing waits on you", jump: (g, n) => `${g} ${n}`,
      section: (t, n) => `${t} (${n})`, header_pick: "🧭 Goal:", header_none: "🧭 Choose a goal",
      fold: "Fold this goal's threads", unfold: "Show this goal's threads",
      show_done: (n) => `✅ Show ${n} finished`, hide_done: (n) => `✅ Hide ${n} finished`,
      live: (r, y) => [r ? `⚡ ${r} running` : "", y ? `🙋 ${y} yours` : ""].filter(Boolean).join(" · "),
      idle_now: "nothing moving now", unlinked_branch: "🚫 No goal", to_dashboard: "📊 Dashboard",
      undefined: "🎯 done-when not written", undefined_hint: "Write the goal / done-when section of this project's overview.md",
      outside_goals: "Projects outside your focus (each is a goal of its own)", unlink: "Unlink from this goal",
      activity: (a) => `Work outside every goal: ${a.unplaced} of ${a.started} threads started in ${a.days} d` +
        (a.started ? ` (${Math.round((a.unplaced * 100) / a.started)}%)` : "") + ` · the ${a.days} d before: ${a.previous_unplaced}`,
      activity_warn: () => " ⚠ more than usual: give them a goal or a project",
    },
    ja: {
      title: "🧭 目標", source: "正本:", active: (n, l) => (l ? `進行中 ${n} / 上限 ${l}` : `進行中 ${n}`),
      add: "＋ 目標を書く", show_paused: "止めた・達成した目標も表示", hide_paused: "止めた・達成した目標を隠す",
      done_when: "達成の定義:", no_due: "期限なし", due: (d, x) => `期限 ${d}${x}`, left: (n) => ` · あと${n}日`,
      overdue: (n) => ` · ${n}日超過`, running: "⚡ 実行中", yours: "🙋 あなた待ち", done7: "✅ 7日で完了",
      quiet: "⚠ 14日動きなし", milestones: "マイルストーン", next: "次:", project_add: "＋ プロジェクト",
      none_yet: "この目標に紐づくスレッドはまだありません。", outside: "注力の外で動いているプロジェクト",
      unlinked: "どの目標にも紐づかない", deliverables: "📦", edit: "✏️ 直す", save: "保存", cancel: "やめる",
      pause: "⏸ 止める", complete: "✅ 達成", resume: "▶ 再開", up: "↑", down: "↓",
      f_title: "目標", f_done: "達成の定義（何をもって達成とするか）", f_due: "期限（YYYY-MM-DD か YYYY-MM）",
      over_limit: (l) => `進行中の目標が上限 ${l} を超えます。先にどれかを止めますか？`,
      conflict: "ノートが別の場所で更新されたので読み直しました。もう一度操作してください。", saved: "ノートに保存しました",
      setup: "目標を書いた Markdown ノートを選んでください（ボールト内のパス。例: 02_Contexts/自分/目標.md）。## 目標 の下の ### 見出しが1つずつ目標になります。",
      setup_save: "このノートを使う", no_workspace: "目標を使うには Ebi Workspace のボールトが必要です。",
      missing: (p) => `目標のノート ${p} が見つからないか、非表示に設定されています。`, loading: "目標を読み込み中…",
      pick: "目標", pick_auto: "自動", pick_none: "目標なし", placed: { chosen: "あなたが選択", project: "プロジェクトから", parent: "親スレッドから", context: "コンテキストから" },
      context_hint: "このコンテキストと、その配下でどの目標にも紐付いていないプロジェクトのスレッドを、この目標の下に置きます",
      project_pick: "Workspace のプロジェクトを紐づける", state: { paused: "⏸ 止めている", done: "✅ 達成" },
      start: "＋ この目標で仕事を始める", start_ph: "この目標のために AI に何をしてほしいか。1行目が題名。Ctrl+Enter で送信",
      start_send: "始める", started: "目標の下で仕事を始めました", into_goal: "この目標に入れる ▾", into_pick: "このプロジェクトを入れる目標",
      yours_total: (n) => `🙋 あなた待ち ${n}件`, nothing_yours: "あなた待ちはありません", jump: (g, n) => `${g} ${n}件`,
      section: (t, n) => `${t}（${n}）`, header_pick: "🧭 目標:", header_none: "🧭 目標を選ぶ",
      fold: "この目標のスレッドを畳む", unfold: "この目標のスレッドを開く",
      show_done: (n) => `✅ 完了 ${n}件を表示`, hide_done: (n) => `✅ 完了 ${n}件を隠す`,
      live: (r, y) => [r ? `⚡ 実行中 ${r}` : "", y ? `🙋 あなた待ち ${y}` : ""].filter(Boolean).join(" · "),
      idle_now: "いま動いているものなし", unlinked_branch: "🚫 目標なし", to_dashboard: "📊 ダッシュボードに戻る",
      undefined: "🎯 完了条件が未定義", undefined_hint: "このプロジェクトの overview.md に「ゴール・完了条件」を書く",
      outside_goals: "注力の外のプロジェクト（それぞれが目標）", unlink: "この目標から外す",
      activity: (a) => `目標に紐づかない活動: 直近${a.days}日に始めた ${a.started}件中 ${a.unplaced}件` +
        (a.started ? `（${Math.round((a.unplaced * 100) / a.started)}%）` : "") + ` · その前の${a.days}日 ${a.previous_unplaced}件`,
      activity_warn: () => " ⚠ 増えています。目標かプロジェクトに入れましょう",
    },
  };
  const L = () => STR[document.documentElement.lang === "ja" ? "ja" : "en"];

  let data = null;
  let loadedAt = 0;
  let loading = null;
  let editing = null; // a goal id, "new", or null
  let showPaused = localStorage.getItem("goalsShowPaused") === "1";
  // The view opens as the dashboard (goalsdash.js, ADR-0036); the tree is one tap away.
  let mode = "dashboard";
  const dashboardOn = () => mode === "dashboard" && Boolean(data && data.available);
  let starting = null; // the goal whose "start work" box is open
  // The list is redrawn on every board change and every goals reload. What is being typed
  // must not go with it: the text lives here, keyed by form, until it is saved or dropped,
  // and the part being typed in is marked data-keep so the redraw leaves that very node in
  // place (focus, caret and an IME composition included; see ConsoleSecretary.replaceContent).
  const drafts = new Map();
  const focusOnOpen = new Set(); // forms opened since the last draw: focused once, not on every redraw
  const draft = (key, field, fallback) => drafts.get(key)?.[field] ?? fallback;
  const remember = (key, field, el) => el.addEventListener("input", () => {
    drafts.set(key, { ...drafts.get(key), [field]: el.value });
  });
  const openForm = (key) => { focusOnOpen.add(key); };
  function closeEdit() { if (editing) drafts.delete(`form:${editing}`); editing = null; }
  function closeStart() { if (starting) drafts.delete(`start:${starting}`); starting = null; }
  // Folded sections ("outside", "unlinked"): folded unless opened, remembered per browser.
  const opened = new Set(JSON.parse(localStorage.getItem("goalsOpenSections") || "[]"));
  // A remembered set of keys, toggled by a tap and redrawn.
  const stored = (name) => {
    let set;
    try { set = new Set(JSON.parse(localStorage.getItem(name) || "[]")); } catch { set = new Set(); }
    set.flip = (key) => {
      if (set.has(key)) set.delete(key); else set.add(key);
      localStorage.setItem(name, JSON.stringify([...set]));
      render();
    };
    return set;
  };
  const toggleSection = (key) => {
    if (opened.has(key)) opened.delete(key); else opened.add(key);
    localStorage.setItem("goalsOpenSections", JSON.stringify([...opened]));
    render();
  };
  // Each goal is a branch of the tree: its threads hang under it, folded on request, and its
  // finished threads stay hidden until asked for. Both remembered per browser.
  const folded = stored("goalsFoldedBranches");
  const doneShown = stored("goalsDoneShownBranches");

  const isView = () => typeof state !== "undefined" && state.view === VIEW;

  let dataSig = "";
  async function load(force = false) {
    if (loading) return loading;
    if (!force && data && Date.now() - loadedAt < RELOAD_MS) return null;
    loading = (async () => {
      // The server answers "unchanged" to the signature of what is already held.
      const since = data && data.sig ? `?since=${encodeURIComponent(data.sig)}` : "";
      try {
        const got = await api(`/goals${since}`);
        if (got && got.unchanged && data && data.sig === got.sig) return;
        data = got;
      }
      catch (err) { data = { available: false, reason: "error", error: err.message }; }
      finally { loadedAt = Date.now(); loading = null; }
      // An unchanged reload draws nothing: every 15 s it would rebuild the whole view.
      const sig = JSON.stringify(data);
      if (sig === dataSig) return;
      dataSig = sig;
      if (isView()) render();
    })();
    return loading;
  }

  // The board moved: the goals' threads may have, too.
  // Outside the view the goals feed only the thread header's goal chip, so they refresh slower.
  let lastQuiet = 0;
  function onBoard() {
    if (isView()) { load(); return; }
    if (!window.ConsoleWorkspace?.available() || Date.now() - lastQuiet < 60000) return;
    lastQuiet = Date.now();
    load();
  }

  // -- writing ---------------------------------------------------------------------------
  async function send(action, { quiet = false } = {}) {
    try {
      await api("/goals", { method: "POST", body: { ...action, revision: data?.note?.revision } });
      if (!quiet) toast(L().saved);
      closeEdit();
    } catch (err) {
      toast(err.status === 409 ? L().conflict : err.message);
    }
    await load(true);
  }

  async function chooseGoal(item, goalId) {
    const tags = (item.tags || []).filter((t) => !t.startsWith("goal:"));
    if (goalId) tags.push(`goal:${goalId}`);
    await patch(item.id, { tags: tags.sort() });
    await load(true);
  }

  // -- small pieces ----------------------------------------------------------------------
  function daysUntil(iso) {
    const today = new Date(); today.setHours(0, 0, 0, 0);
    return Math.round((new Date(`${iso}T00:00:00`) - today) / 86400000);
  }

  function dueChip(goal) {
    const l = L();
    if (!goal.due) return h("span", { class: "goal-chip", text: l.no_due });
    const n = daysUntil(goal.due);
    const extra = goal.state !== "active" ? "" : n < 0 ? l.overdue(-n) : l.left(n);
    return h("span", { class: "goal-chip due" + (n < 0 && goal.state === "active" ? " over" : ""), text: l.due(goal.due, extra) });
  }

  function progress(project) {
    const m = project.milestones;
    if (!m || !m.total) return null;
    const l = L();
    const pct = Math.round((m.done / m.total) * 100);
    return h("div", { class: "goal-progress" },
      h("span", { class: "dim", text: `${l.milestones} · ${project.name}` }),
      h("span", { class: "goal-bar", role: "img", "aria-label": `${m.done}/${m.total}` },
        h("i", { style: { width: `${pct}%` } })),
      h("span", { text: `${m.done}/${m.total}` }),
      m.next ? h("span", { class: "dim", text: `${l.next} ${m.next.name}${m.next.date ? ` 📅${m.next.date.slice(5)}` : ""}` }) : null);
  }

  function counts(c, quiet) {
    const l = L();
    // Running and waiting on you are on the title line (liveChip); here what is left.
    if (!c.done && !quiet) return null;
    return h("div", { class: "goal-counts" },
      c.done ? h("span", { class: "c-done", text: `${l.done7} ${c.done}` }) : null,
      quiet ? h("span", { class: "c-quiet", text: l.quiet }) : null);
  }

  const SHOWN_DELIVERABLES = 5;
  // Only web links and links inside the Console; anything else is shown as text.
  const safeUrl = (url) => typeof url === "string" && (/^https?:\/\//i.test(url) || url.startsWith("/#"));
  function deliverables(list) {
    if (!list || !list.length) return null;
    const more = list.length - SHOWN_DELIVERABLES;
    return h("div", { class: "goal-deliverables" }, h("span", { text: L().deliverables }),
      more > 0 ? h("span", { class: "dim goal-more", text: `+${more}` }) : null,
      ...list.slice(0, SHOWN_DELIVERABLES).map((d) => safeUrl(d.url)
        ? h("a", { href: d.url, target: d.url.startsWith("/#") ? null : "_blank", rel: "noopener", text: d.title || d.url })
        : h("span", { class: "dim", text: d.title || d.file })));
  }

  function projectLinks(goal, withChips = true) {
    const l = L();
    const chips = !withChips ? [] : goal.projects.map((p) => h("span", { class: "goal-project" },
      h("a", { href: `#note/${encodeURI(`02_Contexts/${p.path}/status.md`)}`, text: `🗂️ ${p.path}` }),
      h("button", { type: "button", class: "goal-x", title: "✕", "aria-label": "✕",
        onclick: () => send({ op: "unlink", id: goal.id, project: p.path }) }, "✕")));
    const add = h("button", { type: "button", class: "btn ghost goal-add-project", text: l.project_add,
      onclick: (e) => projectPicker(goal, e.currentTarget) });
    // ADR-0034: contexts written on the goal's projects line; edited in the note, not here.
    const contexts = (goal.contexts || []).map((c) => h("span", { class: "goal-project goal-context", title: l.context_hint },
      h("a", { href: `#note/${encodeURI(`02_Contexts/${c.path}/single-actions.md`)}`, text: `🗃️ ${c.path}` })));
    return h("div", { class: "goal-projects", "data-keep": `projects:${goal.id}` }, ...chips, ...contexts, add);
  }

  function popup(anchor, label, options) {
    document.querySelector(".ws-bind-pop")?.remove();
    const input = h("input", { type: "search", class: "ws-bind-search", placeholder: label, "aria-label": label });
    const list = h("div", { class: "ws-bind-list", role: "listbox" });
    const close = () => { pop.remove(); document.removeEventListener("mousedown", outside, true); };
    const draw = () => {
      const q = input.value.trim().toLowerCase();
      list.replaceChildren(...options.filter((o) => !q || o.label.toLowerCase().includes(q)).map((o) =>
        h("button", { type: "button", role: "option", class: "ws-bind-option" + (o.on ? " on" : ""),
          "aria-selected": o.on ? "true" : "false", onclick: async () => { close(); await o.run(); }, text: o.label })));
    };
    input.addEventListener("input", draw);
    input.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } });
    const pop = h("div", { class: "ws-bind-pop goal-pop", role: "dialog", "aria-label": label }, input, list);
    const outside = (e) => { if (!pop.contains(e.target) && e.target !== anchor) close(); };
    document.addEventListener("mousedown", outside, true);
    anchor.after(pop);
    draw();
    input.focus();
  }

  function projectPicker(goal, anchor) {
    const linked = new Set(goal.projects.map((p) => p.path));
    const entries = (window.ConsoleWorkspace?.entries() || []).filter((e) => e.kind === "project" && !linked.has(e.path));
    popup(anchor, L().project_pick, entries.map((e) => ({ label: `📁 ${e.path}`,
      run: () => send({ op: "link", id: goal.id, project: e.path }) })));
  }

  // Link a project that moves outside every goal to one of them: all its threads follow.
  function intoGoal(project, anchor) {
    const goals = (data?.goals || []).filter((g) => g.state === "active");
    popup(anchor, L().into_pick, goals.map((g) => ({ label: `${g.number || "🧭"} ${g.title}`,
      run: () => send({ op: "link", id: g.id, project: project.path }) })));
  }

  function goalPicker(item, anchor) {
    const l = L();
    const chosen = (item.tags || []).find((t) => t.startsWith("goal:"))?.slice(5) || null;
    const goals = (data?.goals || []).filter((g) => g.state === "active" || g.id === chosen);
    popup(anchor, l.pick, [
      { label: l.pick_auto, on: !chosen, run: () => chooseGoal(item, null) },
      { label: `🚫 ${l.pick_none}`, on: chosen === "none", run: () => chooseGoal(item, "none") },
      ...goals.map((g) => ({ label: `${g.number || "🧭"} ${g.title}`, on: chosen === g.id, run: () => chooseGoal(item, g.id) })),
    ]);
  }

  // -- starting work from a goal --------------------------------------------------------
  // A new conversation tagged with the goal and bound to its first project, so the agent
  // gets that project's Workspace context and working folder. Same route as the capture box.
  async function startWork(goal, text) {
    const [first, ...rest] = text.trim().split("\n");
    const body = { title: first.trim().slice(0, 200), start: true, tags: [`goal:${goal.id}`] };
    const note = first.trim().length > 200 ? text.trim() : rest.join("\n").trim();
    if (note) body.note = note;
    if (goal.projects.length) body.workspace_path = goal.projects[0].path;
    const data = await api("/items", { method: "POST", body });
    closeStart();
    toast(data.start_error || L().started);
    await refresh();
    await load(true);
    if (data.item?.id) openItem(data.item.id);
  }

  function startBox(goal) {
    const l = L();
    if (starting !== goal.id) {
      return h("button", { type: "button", class: "btn primary goal-start", text: l.start,
        onclick: () => { closeStart(); starting = goal.id; openForm(`start:${goal.id}`); render(); } });
    }
    const key = `start:${goal.id}`;
    const box = h("textarea", { class: "goal-in goal-start-text", rows: 3, placeholder: l.start_ph, "aria-label": l.start });
    box.value = draft(key, "text", "");
    remember(key, "text", box);
    let busy = false;
    const go = async () => {
      if (busy || !box.value.trim()) { box.focus(); return; }
      busy = true;
      try { await startWork(goal, box.value); } catch (err) { toast(err.message); busy = false; }
    };
    box.addEventListener("keydown", (e) => {
      if (isSendKey(e)) { e.preventDefault(); go(); }
      if (e.key === "Escape") { closeStart(); render(); }
    });
    if (focusOnOpen.delete(key)) setTimeout(() => box.focus(), 0);
    return h("div", { class: "goal-form goal-start-form", "data-keep": key }, box,
      h("div", { class: "goal-form-buttons" },
        h("button", { type: "button", class: "btn primary", text: l.start_send, onclick: go }),
        h("button", { type: "button", class: "btn ghost", text: l.cancel, onclick: () => { closeStart(); render(); } })));
  }

  // -- the form that writes or edits a goal ----------------------------------------------
  function form(goal) {
    const l = L();
    const key = `form:${goal ? goal.id : "new"}`;
    const title = h("input", { type: "text", class: "goal-in", "aria-label": l.f_title, placeholder: l.f_title });
    const done = h("textarea", { class: "goal-in", rows: 2, "aria-label": l.f_done, placeholder: l.f_done });
    const due = h("input", { type: "text", class: "goal-in due", "aria-label": l.f_due, placeholder: l.f_due });
    title.value = draft(key, "title", goal?.title || "");
    done.value = draft(key, "done", goal?.done_when || "");
    due.value = draft(key, "due", goal?.due || "");
    remember(key, "title", title);
    remember(key, "done", done);
    remember(key, "due", due);
    const save = async () => {
      if (!title.value.trim()) { title.focus(); return; }
      if (!goal) {
        if (data.limit && data.active >= data.limit && !confirm(l.over_limit(data.limit))) return;
        await send({ op: "add", title: title.value, done_when: done.value, due: due.value });
        return;
      }
      const change = { op: "update", id: goal.id };
      if (title.value.trim() !== goal.title) change.title = title.value;
      if (done.value.trim() !== (goal.done_when || "")) change.done_when = done.value;
      if (due.value.trim() !== (goal.due || "")) change.due = due.value;
      if (Object.keys(change).length === 2) { closeEdit(); render(); return; }
      await send(change);
    };
    const keys = (e) => { if (isSendKey(e)) { e.preventDefault(); save(); } if (e.key === "Escape") { closeEdit(); render(); } };
    for (const el of [title, done, due]) el.addEventListener("keydown", keys);
    if (focusOnOpen.delete(key)) setTimeout(() => title.focus(), 0);
    return h("div", { class: "goal-form", "data-keep": key }, title, done, due,
      h("div", { class: "goal-form-buttons" },
        h("button", { type: "button", class: "btn primary", text: l.save, onclick: save }),
        h("button", { type: "button", class: "btn ghost", text: l.cancel, onclick: () => { closeEdit(); render(); } })));
  }

  // The goal's own line says what moves under it now, so a folded branch still tells.
  function liveChip(c) {
    const text = L().live(c.running, c.yours);
    return h("span", { class: "goal-live" + (c.running ? " run" : "") + (c.yours ? " you" : ""),
      text: text || L().idle_now });
  }

  function twisty(key, n) {
    if (!n) return h("span", { class: "goal-tw empty" });
    const shut = folded.has(key);
    return h("button", { type: "button", class: "goal-tw", "aria-expanded": shut ? "false" : "true",
      title: shut ? L().unfold : L().fold, "aria-label": shut ? L().unfold : L().fold,
      onclick: () => folded.flip(key), text: shut ? "▸" : "▾" });
  }

  function card(goal, index, total) {
    const l = L();
    if (editing === goal.id) return h("li", { class: "goal-card editing", "data-goal-id": goal.id }, form(goal));
    const stateButtons = goal.state === "active"
      ? [h("button", { type: "button", class: "btn ghost", text: l.pause, onclick: () => send({ op: "state", id: goal.id, state: "paused" }) }),
        h("button", { type: "button", class: "btn ghost", text: l.complete, onclick: () => send({ op: "state", id: goal.id, state: "done" }) })]
      : [h("button", { type: "button", class: "btn ghost", text: l.resume, onclick: () => send({ op: "state", id: goal.id, state: "active" }) })];
    const tools = h("details", { class: "goal-tools" }, h("summary", { text: "•••", "aria-label": l.edit }),
      h("div", { class: "goal-tools-body" },
        h("button", { type: "button", class: "btn ghost", text: l.edit, onclick: () => { closeEdit(); editing = goal.id; openForm(`form:${goal.id}`); render(); } }),
        h("button", { type: "button", class: "btn ghost", text: l.up, disabled: index === 0,
          onclick: () => send({ op: "move", id: goal.id, index: index - 1 }, { quiet: true }) }),
        h("button", { type: "button", class: "btn ghost", text: l.down, disabled: index === total - 1,
          onclick: () => send({ op: "move", id: goal.id, index: index + 1 }, { quiet: true }) }),
        ...stateButtons));
    const asks = asksFor(goal.items);
    const empty = !goal.items.length && !goal.projects.length;
    const start = goal.state === "active" ? startBox(goal) : null;
    if (empty) {
      return h("li", { class: `goal-card compact state-${goal.state}`, "data-goal-id": goal.id },
        h("div", { class: "goal-head" },
          h("span", { class: "goal-num", text: goal.number || (goal.state === "active" ? "🧭" : "") }),
          h("span", { class: "goal-title", text: goal.title }),
          goal.state !== "active" ? h("span", { class: "goal-chip", text: l.state[goal.state] }) : null,
          dueChip(goal), tools),
        goal.done_when ? h("div", { class: "goal-done" }, h("span", { class: "dim", text: `${l.done_when} ` }), goal.done_when) : null,
        h("div", { class: "goal-actions" }, start, projectLinks(goal)));
    }
    return h("li", { class: `goal-card state-${goal.state}` + (folded.has(goal.id) ? " folded" : ""), "data-goal-id": goal.id },
      h("div", { class: "goal-head" },
        twisty(goal.id, goal.items.length + goal.projects.length),
        h("span", { class: "goal-num", text: goal.number || (goal.state === "active" ? "🧭" : "") }),
        h("span", { class: "goal-title", text: goal.title }),
        goal.state !== "active" ? h("span", { class: "goal-chip", text: l.state[goal.state] }) : null,
        liveChip(goal.counts), dueChip(goal), tools),
      goal.done_when ? h("div", { class: "goal-done" }, h("span", { class: "dim", text: `${l.done_when} ` }), goal.done_when) : null,
      // One line under the title, so the goal's projects and threads start right below it.
      h("div", { class: "goal-actions" }, start, projectLinks(goal, false), counts(goal.counts, goal.quiet),
        deliverables(goal.deliverables)),
      asks.length ? h("div", { class: "goal-asks" }, ...asks) : null,
      goal.items.length ? null : h("div", { class: "dim goal-empty", text: l.none_yet }));
  }

  // The open decision cards of these threads, answered in place like on the secretary home.
  function asksFor(ids) {
    const threads = new Set(ids.map((id) => state.byId.get(id)?.thread_id).filter(Boolean));
    return window.ConsoleSecretary.cardsFor(threads).map((c) => window.ConsoleSecretary.card(c));
  }

  function outsideCard(project) {
    const asks = asksFor(project.items);
    return h("li", { class: "goal-card outside", "data-project": project.path },
      h("div", { class: "goal-head", "data-keep": `outside:${project.path}` },
        twisty(`project:${project.path}`, project.items.length),
        h("span", { class: "goal-num", text: "🗂️" }),
        h("a", { class: "goal-title", href: `#note/${encodeURI(`02_Contexts/${project.path}/status.md`)}`, text: project.path }),
        liveChip(project.counts),
        h("button", { type: "button", class: "btn ghost goal-into", text: L().into_goal,
          onclick: (e) => intoGoal(project, e.currentTarget) })),
      doneLine(project),
      progress(project),
      counts(project.counts, false),
      asks.length ? h("div", { class: "goal-asks" }, ...asks) : null,
      deliverables(project.deliverables));
  }

  function header() {
    const l = L();
    const note = data.note.path;
    return h("li", { class: "goal-header" },
      h("div", { class: "goal-source" }, h("span", { class: "dim", text: `${l.source} ` }),
        h("a", { href: `#note/${encodeURI(note)}`, text: note }),
        h("span", { class: "dim", text: ` · ${l.active(data.active, data.limit)}` })),
      h("div", { class: "goal-bar-buttons" },
        h("button", { type: "button", class: "btn goal-to-dash", text: l.to_dashboard, onclick: () => { mode = "dashboard"; render(); } }),
        h("button", { type: "button", class: "btn primary goal-add", text: l.add, onclick: () => { closeEdit(); editing = "new"; openForm("form:new"); render(); } }),
        h("button", { type: "button", class: "btn ghost", text: showPaused ? l.hide_paused : l.show_paused,
          onclick: () => { showPaused = !showPaused; localStorage.setItem("goalsShowPaused", showPaused ? "1" : "0"); render(); } })),
      yours(),
      activityLine(),
      editing === "new" ? form(null) : null);
  }

  // How much new work no goal holds (ADR-0033): a warning when it grows, one tap to see it.
  function activityLine() {
    const a = data.activity;
    if (!a || !a.started) return null;
    const l = L();
    return h("button", { type: "button", class: "goal-activity" + (a.warn ? " warn" : ""),
      onclick: () => {
        if (!opened.has("unlinked")) toggleSection("unlinked");
        requestAnimationFrame(() => document.querySelector('[data-section="unlinked"]')?.scrollIntoView({ block: "start", behavior: "smooth" }));
      },
      text: l.activity(a) + (a.warn ? l.activity_warn(a) : "") });
  }

  // How much waits on the person, and where: one jump per goal that holds some.
  function yours() {
    const l = L();
    const holders = [...data.goals.filter((g) => g.state === "active"), ...data.outside];
    const total = holders.reduce((n, g) => n + g.counts.yours, 0) +
      data.unlinked.filter((id) => state.byId.get(id)?.bucket === "me").length;
    if (!total) return h("div", { class: "goal-yours dim", text: l.nothing_yours });
    // A jump into a folded section opens it first, then scrolls once it is drawn.
    const jump = (label, n, sel, section) => h("button", { type: "button", class: "chip goal-jump", text: l.jump(label, n),
      onclick: () => {
        if (section && !opened.has(section)) toggleSection(section);
        requestAnimationFrame(() => document.querySelector(sel)?.scrollIntoView({ block: "start", behavior: "smooth" }));
      } });
    const looseYours = data.unlinked.filter((id) => state.byId.get(id)?.bucket === "me").length;
    return h("div", { class: "goal-yours" }, h("span", { class: "goal-yours-total", text: l.yours_total(total) }),
      ...data.goals.filter((g) => g.state === "active" && g.counts.yours)
        .map((g) => jump(g.number || g.title.slice(0, 12), g.counts.yours, `[data-goal-id="${g.id}"]`)),
      ...data.outside.filter((p) => p.counts.yours)
        .map((p) => jump(`🗂️ ${p.name}`, p.counts.yours, `[data-project="${CSS.escape(p.path)}"]`, "outside")),
      looseYours ? jump(l.unlinked, looseYours, '[data-section="unlinked"]', "unlinked") : null);
  }

  // From the dashboard down to the tree: at one goal, at the threads no goal holds, or at the top.
  function showTree(goalId) {
    mode = "tree";
    if (goalId && folded.has(goalId)) folded.flip(goalId);
    render();
    const at = goalId ? `[data-goal-id="${CSS.escape(goalId)}"]` : ".goal-header";
    requestAnimationFrame(() => document.querySelector(`#list ${at}`)?.scrollIntoView({ block: "start" }));
  }

  function showUnlinked() {
    mode = "tree";
    if (!opened.has("unlinked")) toggleSection("unlinked"); else render();
    requestAnimationFrame(() => document.querySelector('[data-section="unlinked"]')?.scrollIntoView({ block: "start" }));
  }

  function sectionHead(key, title, n) {
    const open = opened.has(key);
    return h("li", { class: "goal-section", "data-section": key }, h("button", { type: "button", class: "goal-section-toggle",
      "aria-expanded": open ? "true" : "false", onclick: () => toggleSection(key),
      text: `${open ? "▾" : "▸"} ${L().section(title, n)}` }));
  }

  function setupCard() {
    const l = L();
    if (data.reason === "workspace") return h("li", { class: "goal-setup", text: l.no_workspace });
    const input = h("input", { type: "text", class: "goal-in", placeholder: "02_Contexts/…/goals.md", value: data.path || "" });
    const save = async () => {
      try { await api("/goals/config", { method: "PUT", body: { note: input.value.trim() } }); await load(true); }
      catch (err) { toast(err.message); }
    };
    return h("li", { class: "goal-setup" },
      h("p", { text: data.reason === "note" ? l.missing(data.path) : data.reason === "error" ? data.error : l.setup }),
      input, h("button", { type: "button", class: "btn primary", text: l.setup_save, onclick: save }));
  }

  // -- rows for the list -----------------------------------------------------------------
  // Pinned threads lead their goal; then whose move it is, then the newest activity.
  function ordered(ids, items) {
    const byId = new Map(items.map((i) => [i.id, i]));
    const running = (i) => i.running || i.status === "running";
    const rank = (i) => (i.pinned_at && i.bucket !== "done" ? 0 : i.bucket === "me" ? 1 : i.bucket === "done" ? 4 : running(i) ? 2 : 3);
    return ids.map((id) => byId.get(id)).filter(Boolean)
      .sort((a, b) => rank(a) - rank(b) || (b.last_activity_at || "").localeCompare(a.last_activity_at || ""));
  }

  // The threads of one branch as a tree: a thread whose parent sits in the same branch hangs
  // under it (its own ▾ folds it), the rest start the branch. Finished threads are hidden
  // behind a toggle at the end of the branch; a child of a hidden one moves up a level.
  function branch(key, ids, items, offset = 0) {
    if (folded.has(key)) return [];
    const all = ordered(ids, items);
    const finished = all.filter((i) => i.bucket === "done");
    const showDone = doneShown.has(key);
    const shown = showDone ? all : all.filter((i) => i.bucket !== "done");
    const out = treeOf(shown).map((r) => ({ ...r, depth: r.depth + offset, treeCls: "goal-branch" +
      (offset ? " in-project" : "") + (isRunning(r.item) ? " run" : r.item.bucket === "me" ? " you" : "") }));
    if (finished.length) {
      out.push({ node: h("li", { class: "goal-done-toggle" + (offset ? " in-project" : ""), "data-branch": key },
        h("button", { type: "button", class: "btn ghost", "aria-pressed": showDone ? "true" : "false",
          onclick: () => doneShown.flip(key), text: showDone ? L().hide_done(finished.length) : L().show_done(finished.length) })) });
    }
    return out;
  }

  const isRunning = (i) => i.running || i.status === "running";
  const underPath = (path, project) => !!path && (path === project || path.startsWith(`${project}/`));

  // A goal's branch: one node per linked project (the project is a goal of its own, ADR-0033)
  // with that project's threads under it, then the threads placed on the goal directly.
  // A thread follows its parent into a project when it has no project of its own.
  function goalBranch(goal, items) {
    if (folded.has(goal.id)) return [];
    const byId = new Map(items.map((i) => [i.id, i]));
    const members = new Set(goal.items);
    // Linked projects first, then the projects its linked contexts brought in (ADR-0035).
    const linked = new Set(goal.projects.map((p) => p.path));
    const nodes = [...goal.projects, ...(goal.context_projects || []).filter((p) => !linked.has(p.path))];
    const projectOf = (id, seen = new Set()) => {
      const it = byId.get(id);
      if (!it || seen.has(id)) return null;
      seen.add(id);
      const own = nodes.find((p) => underPath(it.workspace_path, p.path));
      if (own) return own.path;
      return it.parent_id && members.has(it.parent_id) ? projectOf(it.parent_id, seen) : null;
    };
    const groups = new Map(nodes.map((p) => [p.path, []]));
    const direct = [];
    for (const id of goal.items) {
      const p = projectOf(id);
      (p ? groups.get(p) : direct).push(id);
    }
    const out = [];
    for (const p of nodes) {
      const ids = groups.get(p.path);
      out.push({ node: projectNode(goal, p, ids, byId, linked.has(p.path)) });
      out.push(...branch(`project:${p.path}`, ids, items, 1));
    }
    out.push(...branch(goal.id, direct, items));
    return out;
  }

  function doneLine(project) {
    const l = L();
    const overview = `#note/${encodeURI(`02_Contexts/${project.path}/overview.md`)}`;
    return project.done_when
      ? h("div", { class: "goal-done goal-proj-done" }, h("span", { class: "dim", text: `${l.done_when} ` }), project.done_when)
      : h("div", { class: "goal-done goal-proj-done" },
        h("a", { class: "goal-chip undefined", href: overview, title: l.undefined_hint, text: l.undefined }));
  }

  function projectNode(goal, project, ids, byId, linked = true) {
    const l = L();
    const key = `project:${project.path}`;
    const open = ids.map((id) => byId.get(id)).filter((i) => i && i.bucket !== "done");
    const c = { running: open.filter(isRunning).length, yours: open.filter((i) => i.bucket === "me").length };
    const m = project.milestones;
    return h("li", { class: "goal-proj-node" + (project.done_when ? "" : " undefined") + (folded.has(key) ? " folded" : ""),
      "data-project": project.path, "data-keep": `proj:${goal.id}:${project.path}` },
      h("div", { class: "goal-proj-head" },
        twisty(key, ids.length),
        h("a", { class: "goal-proj-title", href: `#note/${encodeURI(`02_Contexts/${project.path}/status.md`)}`, text: `🗂️ ${project.name}` }),
        m && m.total ? h("span", { class: "goal-chip", title: l.milestones, text: `${m.done}/${m.total}` }) : null,
        liveChip(c),
        // A project that came in through a linked context is not on the goal's line: no ✕.
        linked ? h("button", { type: "button", class: "goal-x", title: l.unlink, "aria-label": l.unlink,
          onclick: () => send({ op: "unlink", id: goal.id, project: project.path }) }, "✕")
          : h("span", { class: "dim goal-via-context", title: l.context_hint, text: "🗃️" })),
      doneLine(project));
  }

  function treeOf(list) {
    const ids = new Set(list.map((i) => i.id));
    const kids = new Map();
    for (const i of list) {
      const p = i.parent_id && i.parent_id !== i.id && ids.has(i.parent_id) ? i.parent_id : null;
      if (!kids.has(p)) kids.set(p, []);
      kids.get(p).push(i);
    }
    const out = [];
    const seen = new Set();
    const walk = (parent, depth) => {
      const level = kids.get(parent) || [];
      level.forEach((item) => {
        if (seen.has(item.id)) return;
        seen.add(item.id);
        const children = (kids.get(item.id) || []).length;
        out.push({ item, depth, children });
        if (children && !state.collapsed.has(item.id)) walk(item.id, depth + 1);
      });
    };
    walk(null, 0);
    // A parent loop never reaches a root: start those threads at the top level all the same.
    for (const item of list) {
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      const children = (kids.get(item.id) || []).length;
      out.push({ item, depth: 0, children });
      if (children && !state.collapsed.has(item.id)) walk(item.id, 1);
    }
    return out;
  }

  function rows(items) {
    load();
    const l = L();
    if (!data) return [{ node: h("li", { class: "goal-setup dim", text: l.loading }) }];
    if (!data.available) return [{ node: setupCard() }];
    if (mode === "dashboard") {
      window.ConsoleGoalsDash.paint(data, { showTree, showUnlinked });
      return [];
    }
    const out = [{ node: header() }];
    const goals = data.goals.filter((g) => showPaused || g.state === "active");
    goals.forEach((goal) => {
      out.push({ node: card(goal, data.goals.indexOf(goal), data.goals.length) });
      out.push(...goalBranch(goal, items));
    });
    if (data.outside.length) {
      out.push({ node: sectionHead("outside", l.outside_goals, data.outside.length) });
      for (const project of opened.has("outside") ? data.outside : []) {
        out.push({ node: outsideCard(project) });
        out.push(...branch(`project:${project.path}`, project.items, items));
      }
    }
    const loose = ordered(data.unlinked, items);
    if (loose.length) {
      out.push({ node: sectionHead("unlinked", l.unlinked_branch, loose.length) });
      if (opened.has("unlinked")) out.push(...branch("unlinked", data.unlinked, items));
    }
    return out;
  }

  // Under a row: what the thread says it is doing, and the chip that moves it to another goal.
  function note(item) {
    if (!data || !data.available) return null;
    const l = L();
    const goal = data.goals.find((g) => g.items.includes(item.id));
    const why = goal?.why_placed?.[item.id];
    const doing = data.doing?.[item.id];
    const chip = h("button", { type: "button", class: "tag goal-pick",
      title: why ? l.placed[why] : l.pick,
      onclick: (e) => { e.stopPropagation(); goalPicker(item, e.currentTarget); },
      // Under its goal's branch the goal is already named above it: the chip only moves it.
      text: goal ? "🧭 ▾" : `🧭 ${l.pick} ▾`, "aria-label": goal ? `${l.pick}: ${goal.title}` : l.pick });
    return h("div", { class: "goal-note", "data-keep": `note:${item.id}` }, doing ? h("span", { class: "dim", text: doing }) : null, chip);
  }

  // In the thread header: which goal this thread serves, always visible, one tap to change.
  function headerChip(item) {
    if (!window.ConsoleWorkspace?.available() || !data || !data.available) return null;
    const l = L();
    const goal = data.goals.find((g) => g.items.includes(item.id));
    return h("button", { type: "button", class: "btn goal-head-chip" + (goal ? " on" : ""),
      title: goal ? goal.title : l.pick,
      onclick: (e) => goalPicker(item, e.currentTarget),
      text: goal ? `${l.header_pick} ${goal.number || ""} ${goal.title} ▾` : `${l.header_none} ▾` });
  }

  const count = () => (data && data.available ? data.goals.filter((g) => g.state === "active").length : 0);

  return { VIEW, rows, note, onBoard, load, count, headerChip, dashboardOn, showTree, strings: L };
})();
