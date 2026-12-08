// What a goal card lets a person *do*, on the dashboard (goalsdash.js) and in the tree
// (goals.js): the open Workspace tasks of the goal's projects and contexts (GET /goals sets
// goal.tasks, goal_tasks.py), each one tap from the conversation already working on it or from
// an agent starting it; one box that writes a new task into the goal's project (status.md
// "次のアクション" / single-actions.md, the Workspace's own revision-checked write) or starts
// the work right away; and, for a goal nobody works on (goal.stalled), the next move.
// Nothing here is a second task list: every row is a line of a Workspace file.
// Loaded before goalsdash.js and goals.js, which place block() and composer() on their cards.
"use strict";

window.ConsoleGoalTasks = (() => {
  const STR = {
    en: {
      tasks: (n) => `📋 Next actions (${n})`, open_ws: "Open in Ebi Workspace", run: "▶ Hand to AI",
      run_hint: "Start a conversation that does this task (it stays under the goal)", thread: "↗ Open conversation",
      thread_hint: "A conversation is already working on this task", done: "✅", done_hint: "Mark this task done",
      more: (n) => `${n} more in Ebi Workspace →`, overdue: (d) => `📅 ${d} overdue`, due: (d) => `📅 ${d}`,
      compose: "＋ Add a task / start work", compose_ph: "What needs doing for this goal? First line = title. Ctrl+Enter adds the task",
      add: "📋 Add as a task", add_to: "to", start: "▶ Start now with AI", cancel: "Cancel",
      added: (p) => `Added to ${p}`, started: "Started under the goal", no_target: "Link a project to this goal to keep tasks for it; you can still start work now.",
      next: "💡 Next move", why_none: "No conversation for this goal in 30 days.", why_quiet: "Its conversations have been quiet for 14 days.",
      first: (t) => `▶ Start with “${t}”`, continue: (t) => `↗ Continue “${t}”`, no_task: "No next action is written for it yet.",
      write: "✍ Write one", ask: "🤖 Have AI propose next actions",
      ask_hint: "Starts one conversation (a normal agent turn) that reads the goal's projects and adds next actions",
      ask_title: (g) => `Next move: ${g}`,
      ask_note: (g, why, done, paths) => [
        `The goal "${g}" has stalled: ${why}`,
        done ? `Done when: ${done}` : "",
        paths.length ? `Its Workspace projects / contexts: ${paths.join(", ")}` : "It has no Workspace project linked yet.",
        "Read their status.md / overview.md / recent log.md and propose up to three concrete next actions that would move this goal forward,",
        "smallest first. Add them to the \"次のアクション\" section of the most fitting status.md (or single-actions.md), touching only those lines,",
        "and tell me which one to do first and why.",
      ].filter(Boolean).join("\n"),
    },
    ja: {
      tasks: (n) => `📋 次のアクション（${n}件）`, open_ws: "Ebi Workspace で開く", run: "▶ AIに任せる",
      run_hint: "このタスクをやる会話を始める（目標の下に入ります）", thread: "↗ 会話を開く",
      thread_hint: "このタスクに取り組んでいる会話があります", done: "✅", done_hint: "このタスクを完了にする",
      more: (n) => `ほか ${n} 件を Ebi Workspace で見る →`, overdue: (d) => `📅 ${d} 期限切れ`, due: (d) => `📅 ${d}`,
      compose: "＋ タスクを足す・仕事を始める", compose_ph: "この目標のために何をするか。1行目が題名。Ctrl+Enter でタスクに追加",
      add: "📋 タスクに追加", add_to: "追加先", start: "▶ いますぐAIに始めてもらう", cancel: "やめる",
      added: (p) => `${p} に追加しました`, started: "目標の下で仕事を始めました", no_target: "タスクを置くには、この目標にプロジェクトを紐づけてください。すぐ始めることはできます。",
      next: "💡 次の一手", why_none: "この30日、この目標の会話がありません。", why_quiet: "この目標の会話が14日動いていません。",
      first: (t) => `▶「${t}」から始める`, continue: (t) => `↗「${t}」の続きを開く`, no_task: "次のアクションがまだ書かれていません。",
      write: "✍ 1つ書く", ask: "🤖 AIに次の一手を洗い出してもらう",
      ask_hint: "会話を1つ始めます（通常のエージェント1回分）。目標のプロジェクトを読み、次のアクションを書き足します",
      ask_title: (g) => `次の一手: ${g}`,
      ask_note: (g, why, done, paths) => [
        `目標「${g}」が止まっています。${why}`,
        done ? `達成の定義: ${done}` : "",
        paths.length ? `紐づく Workspace: ${paths.join("、")}` : "この目標にはまだ Workspace のプロジェクトが紐づいていません。",
        "それぞれの status.md・overview.md・直近の log.md を読み、この目標を前に進める具体的な次のアクションを、小さいものから3つまで考えてください。",
        "いちばん合う status.md の「次のアクション」（または single-actions.md）に、その行だけを書き足し、",
        "最初にどれをやるべきかを理由とともに教えてください。",
      ].filter(Boolean).join("\n"),
    },
  };
  const L = () => STR[document.documentElement.lang === "ja" ? "ja" : "en"];
  const short = (text, n = 40) => (text.length > n ? `${text.slice(0, n - 1)}…` : text);

  // The goal whose box is open, and what is typed in each (kept across redraws).
  let composing = null;
  const drafts = new Map();
  const targetOf = new Map();
  let focusNext = false;
  let busy = false;
  let hooks = { reload: async () => {}, redraw: () => {} };
  function use(next) { hooks = { ...hooks, ...next }; }

  async function after(message, itemId) {
    if (message) toast(message);
    await refresh();
    await hooks.reload();
    if (itemId) openItem(itemId);
  }

  async function guarded(work) {
    if (busy) return;
    busy = true;
    try { await work(); } catch (err) { toast(err.message); await hooks.reload(); } finally { busy = false; }
  }

  // -- acting on one task -------------------------------------------------------------
  const runTask = (goal, task) => guarded(async () => {
    const got = await api("/workspace/run", { method: "POST",
      body: { path: task.path, line: task.line, revision: task.revision, goal: goal.id } });
    await after(null, got.item?.id);
  });
  const finishTask = (task) => guarded(async () => {
    await api("/workspace/tasks", { method: "PATCH",
      body: { path: task.path, line: task.line, revision: task.revision, done: true } });
    await after(T.saved);
  });
  const openWorkspace = (path) => window.ConsoleWorkspace?.open(path);
  // The conversation already on it, else an agent starts it.
  const go = (goal, task) => (task.thread ? openItem(task.thread) : runTask(goal, task));

  function dueChip(task) {
    if (!task.due) return null;
    const l = L();
    return h("span", { class: "gt-due" + (task.overdue ? " over" : ""), text: task.overdue ? l.overdue(task.due.slice(5)) : l.due(task.due.slice(5)) });
  }

  function taskRow(goal, task, multi) {
    const l = L();
    return h("li", { class: "gt-task" + (task.thread ? " has-thread" : "") },
      h("button", { type: "button", class: "gt-text", title: l.open_ws, onclick: () => openWorkspace(task.path), text: task.text }),
      multi ? h("span", { class: "gt-where dim", text: task.name }) : null,
      dueChip(task),
      h("span", { class: "gt-buttons" },
        h("button", { type: "button", class: "btn gt-go" + (task.thread ? "" : " primary"), title: task.thread ? l.thread_hint : l.run_hint,
          onclick: () => go(goal, task), text: task.thread ? l.thread : l.run }),
        h("button", { type: "button", class: "btn ghost gt-done", title: l.done_hint, "aria-label": l.done_hint,
          onclick: () => finishTask(task), text: l.done })));
  }

  function list(goal) {
    const t = goal.tasks;
    if (!t || !t.open) return null;
    const l = L();
    const multi = new Set(t.list.map((x) => x.path)).size > 1;
    const more = t.open - t.list.length;
    return h("div", { class: "gt-tasks" },
      h("div", { class: "gt-head dim", text: l.tasks(t.open) }),
      h("ul", { class: "gt-list" }, ...t.list.map((task) => taskRow(goal, task, multi))),
      more > 0 ? h("button", { type: "button", class: "gt-more", onclick: () => openWorkspace(t.list[0].path), text: l.more(more) }) : null);
  }

  // -- the next move for a goal nobody works on ----------------------------------------
  function why(goal) {
    return (goal.progress?.level === "none") ? L().why_none : L().why_quiet;
  }
  function askAI(goal) {
    const l = L();
    const paths = (goal.tasks?.targets || []).map((x) => x.path);
    return startWork(goal, l.ask_title(goal.title), l.ask_note(goal.title, why(goal), goal.done_when, paths));
  }
  function nextMove(goal) {
    if (!goal.stalled) return null;
    const l = L();
    const first = goal.tasks?.list?.[0];
    const lead = first
      ? h("button", { type: "button", class: "btn primary gt-first", onclick: () => go(goal, first),
        text: first.thread ? l.continue(short(first.text)) : l.first(short(first.text)) })
      : h("button", { type: "button", class: "btn primary gt-write", onclick: () => open(goal.id), text: l.write });
    return h("div", { class: "gt-next" },
      h("div", { class: "gt-next-head" }, h("strong", { text: l.next }), h("span", { class: "dim", text: ` ${why(goal)}` }),
        first ? null : h("span", { class: "dim", text: ` ${l.no_task}` })),
      h("div", { class: "gt-next-buttons" }, lead,
        h("button", { type: "button", class: "btn ghost gt-ask", title: l.ask_hint, onclick: () => guarded(() => askAI(goal)), text: l.ask })));
  }

  // -- one box: write a task for the goal, or start the work now ------------------------
  async function startWork(goal, title, note) {
    const body = { title: title.slice(0, 200), start: true, tags: [`goal:${goal.id}`] };
    if (note) body.note = note;
    if (goal.projects?.length) body.workspace_path = goal.projects[0].path;
    const got = await api("/items", { method: "POST", body });
    close();
    await after(got.start_error || L().started, got.item?.id);
  }
  function split(text) {
    const [first, ...rest] = text.trim().split("\n");
    const long = first.trim().length > 200;
    return { title: first.trim().slice(0, 200), note: long ? text.trim() : rest.join("\n").trim() };
  }
  function open(goalId) { composing = goalId; focusNext = true; hooks.redraw(); }
  function close() { if (composing) drafts.delete(composing); composing = null; }
  const isOpen = (goal) => composing === goal.id;

  function composer(goal, cls = "") {
    const l = L();
    if (goal.state !== "active") return null;
    if (composing !== goal.id) {
      return h("button", { type: "button", class: `btn primary goal-start ${cls}`.trim(), text: l.compose,
        onclick: () => { close(); open(goal.id); } });
    }
    const targets = goal.tasks?.targets || [];
    const box = h("textarea", { class: "goal-in goal-start-text", rows: 3, placeholder: l.compose_ph, "aria-label": l.compose });
    box.value = drafts.get(goal.id) || "";
    box.addEventListener("input", () => drafts.set(goal.id, box.value));
    const pick = targets.length > 1
      ? h("select", { class: "gt-target", "aria-label": l.add_to, onchange: (e) => targetOf.set(goal.id, e.target.value) },
        ...targets.map((x) => h("option", { value: x.path, selected: x.path === targetOf.get(goal.id), text: `${x.kind === "project" ? "📁" : "🗂️"} ${x.name}` })))
      : null;
    const target = () => targets.find((x) => x.path === (targetOf.get(goal.id) || targets[0]?.path));
    const add = () => guarded(async () => {
      const where = target();
      if (!where || !box.value.trim()) { box.focus(); return; }
      // One task is one line: the box's lines are joined, as the Workspace panel would.
      const text = box.value.trim().split("\n").map((s) => s.trim()).filter(Boolean).join(" ");
      await api("/workspace/tasks", { method: "POST", body: { path: where.path, revision: where.revision, text } });
      close();
      await after(l.added(where.name));
    });
    const start = () => guarded(async () => {
      if (!box.value.trim()) { box.focus(); return; }
      const { title, note } = split(box.value);
      await startWork(goal, title, note);
    });
    box.addEventListener("keydown", (e) => {
      if (isSendKey(e)) { e.preventDefault(); if (targets.length) add(); else start(); }
      if (e.key === "Escape") { close(); hooks.redraw(); }
    });
    if (focusNext) { focusNext = false; setTimeout(() => box.focus(), 0); }
    return h("div", { class: `goal-form goal-start-form gt-compose ${cls}`.trim(), "data-keep": `gtask:${goal.id}` }, box,
      targets.length ? null : h("p", { class: "dim gt-hint", text: l.no_target }),
      h("div", { class: "goal-form-buttons" },
        targets.length ? h("button", { type: "button", class: "btn primary gt-add", text: l.add, onclick: add }) : null,
        pick,
        h("button", { type: "button", class: "btn gt-start" + (targets.length ? "" : " primary"), text: l.start, onclick: start }),
        h("button", { type: "button", class: "btn ghost", text: l.cancel, onclick: () => { close(); hooks.redraw(); } })));
  }

  // Everything below a goal's title that acts: the next move, the tasks, the box.
  function block(goal, { withComposer = true } = {}) {
    if (goal.state !== "active") return null;
    const parts = [nextMove(goal), list(goal), withComposer ? composer(goal) : null].filter(Boolean);
    return parts.length ? h("div", { class: "gt-block" }, ...parts) : null;
  }

  // What the dashboard compares to decide whether to redraw a card's block.
  const signature = (goal) => JSON.stringify([goal.tasks, goal.stalled, goal.progress?.level, isOpen(goal),
    document.documentElement.lang]);

  // Open a goal's box from outside its card (the dashboard row): the box itself still lives in
  // block(), so it is never drawn twice; a box open for another goal drops its draft.
  function start(goalId) {
    if (composing !== goalId) close();
    open(goalId);
  }

  return { block, composer, list, nextMove, signature, use, isOpen, start, strings: L };
})();
