// The goal tree (ADR-0042, preview behind CCDB_CONSOLE_GOAL_TREE): the Workspace folder tree
// with the goals note's pillars on top. Every top node is a card that always shows the level
// right under it (a sub-pillar, a context or a project, all alike); deeper levels open on tap.
// Each line says what moves now (running, waiting on you), the next step and milestones.
//
// A folder's place is one frontmatter key in its own file (goal: top | <pillar id> | none).
// The ⋯ menu writes it through POST /goals/tree with the file's revision; every change offers
// "undo" (the previous value, sent back the same way). A 409 means the file changed in
// Obsidian meanwhile: the tree reloads and nothing is overwritten.
//
// goals.js calls paint() instead of the dashboard when GET /goals says tree_preview.
// Loaded before goals.js and app.js; draws into its own box (#goals-tree).
"use strict";

window.ConsoleGoalTree = (() => {
  const RELOAD_MS = 15000;
  const STR = {
    en: {
      title: "🧭 Goal tree", preview: "Preview", loading: "Loading the goal tree…",
      loose: (n) => `Not placed yet (${n})`, loose_hint: "Folders with no parent in the tree. Put each under a goal with one tap.",
      unbound: (n) => `${n} open threads are bound to no folder`,
      stale: (n) => `Threads pointing at folders that no longer exist (${n})`,
      stale_hint: "The folder was moved or renamed. Rebind its threads to where it lives now.",
      rebind_to: (p) => `→ ${p}`, rebind_pick: "Choose a folder ▾", rebound: (n, p) => `Rebound ${n} threads to ${p}`,
      folder_pick: "Which folder?",
      archived: (n) => `Threads left in finished projects (${n})`,
      archived_hint: "These projects were archived (moved to _archive/), but threads in them are still open. Finish them, or open one to check first.",
      archived_at: (p) => `archived to ${p}`, finish_all: (n) => `✅ Finish all (${n})`, finish_one: "✅ Finish",
      finishing: "Finishing…", finished: (n) => `Finished ${n} thread(s)`, finish_failed: (n) => `${n} could not be finished`,
      open_thread: "↗ Open", reopened: "Reopened",
      ask: "🤖 Ask AI", ask_hint: "Ask an AI about the goals: add one, review them, talk priorities",
      ask_node_hint: "Ask an AI about this part of the tree (a thread pinned to this folder)",
      ask_title: (w) => `🤖 Ask AI: ${w}`, ask_goals: "the goals note",
      ask_placeholder: "What should the AI do? e.g. \"What is the next step here?\", \"Add a goal for…\" (Ctrl+Enter sends; paste, drop or 📎 to attach images)",
      ask_send: "Send", ask_cancel: "Cancel", ask_empty: "Write what you want done", ask_uploading: "A file is still uploading",
      ask_sent: "Sent to the AI", ask_open: "↗ Open the thread",
      out: (n) => `Taken out (${n})`, running: (n) => `⚡ ${n}`, yours: (n) => `🙋 ${n}`, running_hint: "running", yours_hint: "waiting on you",
      next: "Next:", ms: (d, t) => `🏁 ${d}/${t}`, ms_next: (n) => `next milestone: ${n}`,
      ms_pct: (d, t, p) => `🏁 ${d}/${t} ${p}%`, ms_roll_hint: (n) => `Milestones of ${n} project(s) under this goal, added up`,
      ms_roll_next: (m) => `Next milestone: ${m.name}${m.date ? ` (${m.date})` : ""} — ${m.project}`,
      done_when: "Done when:", no_done_when: "🎯 done-when not written", open: "Open", close: "Close",
      threads: (n) => `🧵 ${n}`, threads_hint: "Conversations placed here", none: "Nothing here yet.",
      menu: "Move", menu_hint: "Choose where this goes in the tree", put: "🎯 Put under a goal ▾",
      top: "⬆ At the top", under: (t) => `🧭 Under ${t}`, back: (t) => `↩ Back to its folder parent${t ? ` (${t})` : ""}`,
      remove: (n) => `✕ Take out of the tree${n ? ` (with ${n} below)` : ""}`, restore: "↩ Back into the tree",
      confirm_remove: (t, n) => `Take "${t}" out of the goal tree${n ? ` together with ${n} folder(s) below it` : ""}? (One tap undoes it.)`,
      saved: (t) => `Moved: ${t}`, removed: (t) => `Taken out: ${t}`, undo: "↩ Undo", undone: "Undone",
      conflict: "The folder's file changed in the meantime; reloaded. Try again.",
      why: { frontmatter: "set on the folder", note: "from the goals note's projects line", folder: "follows its folder", heading: "heading in the goals note" },
      unknown: (v) => `⚠ goal: ${v} matches no goal`, pick: "Where should it go?", note: "📝",
      kind: { pillar: "🧭", context: "🗃️", project: "🗂️" }, paused: "⏸", done: "✅",
      check: "🔍 Check", check_hint: "Find where the notes and the threads disagree, and have an AI fix what it can",
      check_node_hint: "Check this part of the tree", check_running: "🔍 Checking →", check_running_hint: "A check is running here: open it",
      check_list: "📋 Mismatches", check_list_hint: "List what the rules find (no AI)", whole: "the whole goal tree",
      check_title: (w) => `🔍 Goal tree check: ${w}`,
      refresh: "🔄 Update", refresh_hint: "Have an AI read the logs, threads and repositories and bring the notes of the whole tree up to date",
      refresh_node_hint: "Bring this part up to date (AI reads the records and rewrites the notes)",
      refresh_running: "🔄 Updating →", refresh_running_hint: "An update is running here: open it",
      refresh_title: (w) => `🔄 Bring up to date: ${w}`,
      refresh_confirm: (w) => `Bring ${w} up to date? An AI reads the notes, the threads bound to them, their repositories and recent daily notes, rewrites the position, milestones and next actions from that evidence, and asks you about anything that needs a decision.`,
      refresh_started: "Update started", refresh_existing: "An update is already running here",
      check_confirm: (w, n) => `Start an AI check of ${w}? The rules found ${n} mismatch(es); the AI reads from there, fixes what is obvious and asks you about the rest.`,
      check_started: "Check started", check_existing: "A check is already running here", check_fix: "🤖 Have an AI check and fix",
      check_none: "The rules found no mismatch here.", check_close: "Close", check_more: (n) => `…and ${n} more`,
      check_head: (w, n) => `${w}: ${n} mismatch(es)`,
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
        status_unknown: (f) => f.status ? `status: ${f.status} is not a known state (read as active)` : "no status: in status.md (read as active)",
      },
      st: { planning: "Planning", active: "Active", waiting: "Waiting", maintenance: "Maintenance", paused: "Paused", completed: "Completed" },
      st_hint: {
        planning: "Being planned: not worked on in earnest yet", active: "You move it forward now",
        waiting: "The ball is with someone else, or a fixed date", maintenance: "Running; you act when asked",
        paused: "Stopped by your choice", completed: "Over; waiting to be archived",
      },
      st_legacy: (r, s) => `status: ${r} is read as ${s}`,
      st_unknown: (r) => `status: ${r} is not a known state; read as Active`,
      st_unset: "No status: in status.md; read as Active",
      st_filter: "Show:", st_filter_hint: "Which project states to show. The others fold into a line you can open.",
      st_roll_hint: "Projects under this, by state",
      st_more: (parts) => `＋ ${parts} hidden — show`, st_less: "− Hide again",
      st_hidden: (names) => `Hiding ${names.join(", ")}`, st_all: "Show all",
    },
    ja: {
      title: "🧭 目標の木", preview: "プレビュー", loading: "目標の木を読み込み中…",
      loose: (n) => `どこにも入っていない（${n}）`, loose_hint: "木の中に親がないフォルダです。1タップで目標の下に入れられます。",
      unbound: (n) => `どのフォルダにも紐づかないスレッド ${n}件`,
      stale: (n) => `存在しないフォルダを指すスレッド（${n}件）`,
      stale_hint: "フォルダが移動・改名されています。いまの場所へ付け替えてください。",
      rebind_to: (p) => `→ ${p} に付け替える`, rebind_pick: "別のフォルダを選ぶ ▾", rebound: (n, p) => `${n}件を ${p} に付け替えました`,
      folder_pick: "どのフォルダ？",
      archived: (n) => `終わったプロジェクトに残っているスレッド（${n}件）`,
      archived_hint: "プロジェクトはアーカイブ済み（_archive/ へ移動）ですが、中のスレッドがまだ開いています。まとめて完了にするか、開いて確かめてから完了にしてください。",
      archived_at: (p) => `${p} にアーカイブ済み`, finish_all: (n) => `✅ まとめて完了にする（${n}件）`, finish_one: "✅ 完了にする",
      finishing: "完了処理中…", finished: (n) => `${n}件を完了にしました`, finish_failed: (n) => `${n}件は完了にできませんでした`,
      open_thread: "↗ 開く", reopened: "元に戻しました",
      ask: "🤖 AIに頼む", ask_hint: "目標についてAIに頼む（目標の追加・見直し・優先度の相談など）",
      ask_node_hint: "ここについてAIに頼む（このフォルダに固定したスレッドで）",
      ask_title: (w) => `🤖 AIに頼む: ${w}`, ask_goals: "目標ノート",
      ask_placeholder: "AIに頼みたいことを書いてください。例:「次の一手は？」「〇〇の目標を足して」（Ctrl+Enter で送信。画像は貼り付け・ドロップ・📎 で添付）",
      ask_send: "送信", ask_cancel: "やめる", ask_empty: "頼む内容を書いてください", ask_uploading: "ファイルをアップロード中です",
      ask_sent: "AIに頼みました", ask_open: "↗ スレッドを開く",
      out: (n) => `外したもの（${n}）`, running: (n) => `⚡ ${n}`, yours: (n) => `🙋 ${n}`, running_hint: "実行中", yours_hint: "あなた待ち",
      next: "次:", ms: (d, t) => `🏁 ${d}/${t}`, ms_next: (n) => `次のマイルストーン: ${n}`,
      ms_pct: (d, t, p) => `🏁 ${d}/${t} ${p}%`, ms_roll_hint: (n) => `配下のプロジェクト ${n}件のマイルストーンの合計`,
      ms_roll_next: (m) => `次のマイルストーン: ${m.name}${m.date ? `（${m.date}）` : ""} — ${m.project}`,
      done_when: "完了条件:", no_done_when: "🎯 完了条件が未定義", open: "開く", close: "閉じる",
      threads: (n) => `🧵 ${n}`, threads_hint: "ここに入っているスレッド", none: "まだ何もありません。",
      menu: "移す", menu_hint: "木のどこに置くかを選ぶ", put: "🎯 目標の木に入れる ▾",
      top: "⬆ いちばん上に置く", under: (t) => `🧭 「${t}」の下へ`, back: (t) => `↩ フォルダ上の親に戻す${t ? `（${t}）` : ""}`,
      remove: (n) => `✕ 目標の木から外す${n ? `（配下 ${n}件ごと）` : ""}`, restore: "↩ 木に戻す",
      confirm_remove: (t, n) => `「${t}」を目標の木から外しますか？${n ? `配下のフォルダ ${n}件も一緒に外れます。` : ""}（あとで1タップで戻せます）`,
      saved: (t) => `移しました: ${t}`, removed: (t) => `外しました: ${t}`, undo: "↩ 元に戻す", undone: "元に戻しました",
      conflict: "フォルダのファイルが別の場所で更新されたので読み直しました。もう一度操作してください。",
      why: { frontmatter: "フォルダに設定", note: "目標ノートのプロジェクト行から", folder: "フォルダ上の親についていく", heading: "目標ノートの見出し" },
      unknown: (v) => `⚠ goal: ${v} に当たる目標がありません`, pick: "どこに置きますか？", note: "📝",
      kind: { pillar: "🧭", context: "🗃️", project: "🗂️" }, paused: "⏸", done: "✅",
      check: "🔍 整合チェック", check_hint: "ノートの記述とスレッドの状態の食い違いを探し、AIに直せるものを直してもらう",
      check_node_hint: "この枝だけ整合チェック", check_running: "🔍 チェック中 →", check_running_hint: "ここのチェックが動いています。開く",
      check_list: "📋 食い違い一覧", check_list_hint: "ルールで見つかる食い違いを一覧する（AIは使わない）", whole: "目標の木全体",
      check_title: (w) => `🔍 整合チェック: ${w}`,
      refresh: "🔄 最新にする", refresh_hint: "AIがログ・スレッド・リポジトリを読み、目標の木全体のノートを最新の状態に書き直す",
      refresh_node_hint: "ここを最新の状態にアップデート（AIが記録を読んでノートを書き直す）",
      refresh_running: "🔄 更新中 →", refresh_running_hint: "ここのアップデートが動いています。開く",
      refresh_title: (w) => `🔄 最新にする: ${w}`,
      refresh_confirm: (w) => `「${w}」を最新の状態にアップデートしますか？AIがノート・紐づくスレッド・リポジトリ・最近のデイリーノートを読み、現在地・マイルストーン・次のアクションを根拠のある事実で書き直します。判断が要るものはまとめて聞きます。`,
      refresh_started: "アップデートを始めました", refresh_existing: "ここのアップデートはもう動いています",
      check_confirm: (w, n) => `「${w}」の整合チェックをAIで始めますか？ルールで見つかった食い違いは${n}件です。AIはそこから読み、明らかなものは直し、判断が要るものはまとめて聞きます。`,
      check_started: "整合チェックを始めました", check_existing: "ここのチェックはもう動いています", check_fix: "🤖 AIに確認して直してもらう",
      check_none: "ここではルールで見つかる食い違いはありません。", check_close: "閉じる", check_more: (n) => `…ほか${n}件`,
      check_head: (w, n) => `${w}: 食い違い ${n}件`,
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
        status_unknown: (f) => f.status ? `status: ${f.status} は決まった状態ではない（進行中として扱い中）` : "status.md に status: がない（進行中として扱い中）",
      },
      st: { planning: "計画中", active: "進行中", waiting: "相手待ち", maintenance: "保守", paused: "休止", completed: "完了" },
      st_hint: {
        planning: "構想・準備段階。まだ本格的に手を動かしていない", active: "自分が手を動かして前に進めている",
        waiting: "ボールが相手にある、または決まった日付待ち", maintenance: "運用中。依頼が来たら応える",
        paused: "自分の判断で止めている", completed: "終わった。アーカイブ待ち",
      },
      st_legacy: (r, s) => `status: ${r} は「${s}」として読んでいます`,
      st_unknown: (r) => `status: ${r} は決まった状態ではないので「進行中」として扱っています`,
      st_unset: "status.md に status: がないので「進行中」として扱っています",
      st_filter: "表示:", st_filter_hint: "表示するプロジェクトの状態。外した状態は1行にまとめて畳みます（タップで開く）",
      st_roll_hint: "配下のプロジェクトの状態の内訳",
      st_more: (parts) => `＋ ${parts} を表示`, st_less: "− たたむ",
      st_hidden: (names) => `${names.join("・")} を隠しています`, st_all: "全部表示",
    },
  };
  const L = () => STR[document.documentElement.lang === "ja" ? "ja" : "en"];
  // Project states (status.md status:, project_status.py), moving ones first.
  const STATES = ["planning", "active", "waiting", "maintenance", "paused", "completed"];
  const ST_ICON = { planning: "📝", active: "🔥", waiting: "⏳", maintenance: "🛠️", paused: "⏸️", completed: "✅" };
  const MOVING = ["planning", "active", "waiting"];
  const box = () => document.getElementById("goals-tree");

  let data = null;
  let loadedAt = 0;
  let loading = null;
  let actions = null;
  let paintedSig = "";
  let addNode = null;
  let addSig = "";

  // Which nodes are opened (deeper than the always-shown level) and which show their threads.
  const stored = (name) => {
    try { return new Set(JSON.parse(localStorage.getItem(name) || "[]")); } catch { return new Set(); }
  };
  const opened = stored("goalTreeOpen");
  const threadsShown = stored("goalTreeThreads");
  const sections = stored("goalTreeSections");
  // Which project states are shown (default: what moves) and under which nodes the hidden
  // ones were opened anyway.
  const shownStates = (() => {
    const raw = localStorage.getItem("goalTreeStates");
    if (raw === null) return new Set(MOVING);
    try { return new Set(JSON.parse(raw).filter((s) => STATES.includes(s))); } catch { return new Set(MOVING); }
  })();
  const quietOpen = stored("goalTreeQuietOpen");
  function flip(set, name, key) {
    if (set.has(key)) set.delete(key); else set.add(key);
    localStorage.setItem(name, JSON.stringify([...set]));
    draw(true);
  }

  async function load(force = false) {
    if (loading) return loading;
    if (!force && data && Date.now() - loadedAt < RELOAD_MS) return null;
    loading = (async () => {
      const since = data && data.sig ? `?since=${encodeURIComponent(data.sig)}` : "";
      try {
        const got = await api(`/goals/tree${since}`);
        if (!(got && got.unchanged && data && data.sig === got.sig)) data = got;
      } catch (err) {
        data = { available: false, reason: "error", error: err.message };
      } finally {
        loadedAt = Date.now();
        loading = null;
      }
      draw();
    })();
    return loading;
  }

  function hide() {
    const el = box();
    if (el) el.hidden = true;
  }

  // -- writing ----------------------------------------------------------------------------
  async function place(node, value, { quiet = false } = {}) {
    const l = L();
    let answer;
    try {
      answer = await api("/goals/tree", { method: "POST", body: { path: node.path, value, revision: node.revision } });
    } catch (err) {
      toast(err.status === 409 ? l.conflict : err.message);
      await load(true);
      return;
    }
    await load(true);
    if (quiet) { toast(l.undone); return; }
    undoToast(value === "none" ? l.removed(node.title) : l.saved(node.title), async () => {
      const again = { ...node, revision: answer.revision };
      await place(again, answer.previous, { quiet: true });
    });
  }

  async function rebind(from, to) {
    const l = L();
    let answer;
    try {
      answer = await api("/goals/tree/rebind", { method: "POST", body: { from, to } });
    } catch (err) {
      toast(err.message);
      await load(true);
      return;
    }
    await load(true);
    undoToast(l.rebound(answer.count, to), async () => {
      try {
        await api("/goals/tree/rebind", { method: "POST", body: { restore: answer.restore } });
        toast(l.undone);
      } catch (err) { toast(err.message); }
      await load(true);
    });
  }

  function undoToast(text, undo) {
    const l = L();
    const t = h("div", { class: "toast undo", role: "status" },
      h("span", { text }),
      h("button", { class: "btn", type: "button", text: l.undo, onclick: async () => { t.remove(); await undo(); } }));
    showToast(t);
    setTimeout(() => t.remove(), 10000);
  }

  // The ⋯ menu: the top, every pillar, back to the folder parent, or out of the tree.
  function picker(node, anchor) {
    document.querySelector(".ws-bind-pop")?.remove();
    const l = L();
    const nodes = data.nodes;
    const options = [];
    if (node.setting !== "top") options.push({ label: l.top, run: () => place(node, "top") });
    for (const p of data.pillars) {
      if (p.state !== "active" || node.setting === p.id) continue;
      const indent = "　".repeat(p.depth || 0);
      options.push({ label: indent + l.under(`${p.number ? `${p.number} ` : ""}${p.title}`), run: () => place(node, p.id) });
    }
    if (node.setting) {
      const fallback = node.default && nodes[node.default] ? nodes[node.default].title : "";
      options.push({ label: l.back(fallback), run: () => place(node, null) });
    }
    if (node.setting !== "none") {
      options.push({ label: l.remove(node.follow), danger: true, run: () => {
        if (confirm(l.confirm_remove(node.title, node.follow))) return place(node, "none");
        return null;
      } });
    }
    popup(anchor, l.pick, l.menu_hint, options);
  }

  function popup(anchor, label, title, options) {
    const input = h("input", { type: "search", class: "ws-bind-search", placeholder: label, "aria-label": label });
    const list = h("div", { class: "ws-bind-list", role: "listbox" });
    const close = () => { pop.remove(); document.removeEventListener("mousedown", outside, true); };
    const fill = () => {
      const q = input.value.trim().toLowerCase();
      list.replaceChildren(...options.filter((o) => !q || o.label.toLowerCase().includes(q)).map((o) =>
        h("button", { type: "button", role: "option", class: "ws-bind-option" + (o.danger ? " gtr-danger" : ""),
          onclick: async () => { close(); await o.run(); }, text: o.label })));
    };
    input.addEventListener("input", fill);
    input.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } });
    const pop = h("div", { class: "ws-bind-pop goal-pop gtr-pop", role: "dialog", "aria-label": title }, input, list);
    const outside = (e) => { if (!pop.contains(e.target) && e.target !== anchor) close(); };
    document.addEventListener("mousedown", outside, true);
    anchor.after(pop);
    fill();
    input.focus();
  }

  // -- the consistency check (ADR-0043) ------------------------------------------------------
  // 🔍 starts an AI check of the whole tree or one node's subtree; while one runs for that
  // scope the button opens it instead. 📋 lists what the rules find, with no AI involved.
  const scopeOf = (nodeId) => nodeId || "";
  const whereOf = (nodeId) => {
    const n = nodeId && data.nodes[nodeId];
    return n ? `${n.number ? `${n.number} ` : ""}${n.title}` : L().whole;
  };
  const checkQuery = (nodeId) => (nodeId ? `?node=${encodeURIComponent(nodeId)}` : "");

  function checkButton(nodeId, wide) {
    const l = L();
    const running = data.checks?.[scopeOf(nodeId)];
    if (running) {
      return h("button", { type: "button", class: "btn gtr-check run", title: l.check_running_hint,
        text: wide ? l.check_running : "🔍⚡", onclick: () => openItem(running.id) });
    }
    return h("button", { type: "button", class: "btn " + (wide ? "" : "ghost ") + "gtr-check",
      title: wide ? l.check_hint : l.check_node_hint, "aria-label": wide ? l.check : l.check_node_hint,
      text: wide ? l.check : "🔍", onclick: (e) => startCheck(nodeId, e.currentTarget) });
  }

  async function startCheck(nodeId, button) {
    const l = L();
    const running = data.checks?.[scopeOf(nodeId)];
    if (running) { openItem(running.id); return; }
    if (button) button.disabled = true;
    try {
      const report = await api(`/goals/tree/check${checkQuery(nodeId)}`);
      if (report.running) { openItem(report.running.id); return; }
      const where = whereOf(nodeId);
      if (!confirm(l.check_confirm(where, report.total))) return;
      const answer = await api("/goals/tree/check", { method: "POST", body: { node: nodeId, title: l.check_title(where) } });
      toast(answer.existing ? l.check_existing : l.check_started);
      document.querySelector(".gtr-check-panel")?.remove();
      await load(true);
      if (answer.item?.id) openItem(answer.item.id);
    } catch (err) {
      toast(err.message);
    } finally {
      if (button) button.disabled = false;
    }
  }

  // 🔄 has an AI bring the notes of a scope up to date from their records (ADR-0047). Like
  // 🔍, one open thread per scope: while it runs the button opens it.
  function refreshButton(nodeId, wide) {
    const l = L();
    const running = data.refreshes?.[scopeOf(nodeId)];
    if (running) {
      return h("button", { type: "button", class: "btn gtr-refresh run", title: l.refresh_running_hint,
        text: wide ? l.refresh_running : "🔄⚡", onclick: () => openItem(running.id) });
    }
    return h("button", { type: "button", class: "btn " + (wide ? "" : "ghost ") + "gtr-refresh",
      title: wide ? l.refresh_hint : l.refresh_node_hint, "aria-label": wide ? l.refresh : l.refresh_node_hint,
      text: wide ? l.refresh : "🔄", onclick: (e) => startRefresh(nodeId, e.currentTarget) });
  }

  async function startRefresh(nodeId, button) {
    const l = L();
    const running = data.refreshes?.[scopeOf(nodeId)];
    if (running) { openItem(running.id); return; }
    const where = whereOf(nodeId);
    if (!confirm(l.refresh_confirm(where))) return;
    if (button) button.disabled = true;
    try {
      const answer = await api("/goals/tree/refresh", { method: "POST", body: { node: nodeId, title: l.refresh_title(where) } });
      toast(answer.existing ? l.refresh_existing : l.refresh_started);
      await load(true);
      if (answer.item?.id) openItem(answer.item.id);
    } catch (err) {
      toast(err.message);
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function showFindings(nodeId) {
    const l = L();
    const el = box();
    el.querySelector(":scope > .gtr-check-panel")?.remove();
    let report;
    try { report = await api(`/goals/tree/check${checkQuery(nodeId)}`); } catch (err) { toast(err.message); return; }
    const where = whereOf(nodeId);
    const close = () => panel.remove();
    const rows = (report.findings || []).map((f) => {
      const say = l.found[f.kind];
      const place = f.path || whereOf(f.node);
      return h("li", { class: "gtr-finding", "data-kind": f.kind },
        h("span", { class: "gtr-finding-at dim", text: place }),
        h("span", { class: "gtr-finding-text", text: say ? say(f) : f.kind }),
        ...(f.threads || []).map((t) => h("button", { type: "button", class: "gtr-chip gtr-finding-thread", title: t.title,
          text: `${STATUS_ICON[t.status] || "·"} ${t.title}`, onclick: () => openItem(t.id) })));
    });
    const more = report.total - (report.findings || []).length;
    const panel = h("section", { class: "gtr-card gtr-check-panel", role: "region", "aria-label": l.check_list },
      h("div", { class: "gtr-main" },
        h("strong", { text: l.check_head(where, report.total) }),
        h("span", { class: "gtr-spacer" }),
        report.running
          ? h("button", { type: "button", class: "btn gtr-check run", text: l.check_running, onclick: () => openItem(report.running.id) })
          : h("button", { type: "button", class: "btn primary gtr-check-fix", text: l.check_fix, onclick: (e) => startCheck(nodeId, e.currentTarget) }),
        h("button", { type: "button", class: "btn ghost", text: l.check_close, onclick: close })),
      rows.length ? h("ul", { class: "gtr-findings" }, ...rows) : h("p", { class: "dim gtr-empty", text: l.check_none }),
      more > 0 ? h("p", { class: "dim gtr-empty", text: l.check_more(more) }) : null);
    const head = el.querySelector(":scope > .gtr-top");
    if (head) head.after(panel); else el.prepend(panel);
  }

  // -- one line ---------------------------------------------------------------------------
  const noteHref = (node) => node.kind === "pillar"
    ? (data.note ? `#note/${encodeURI(data.note.path)}` : null)
    : `#note/${encodeURI(node.file || `02_Contexts/${node.path}/AGENTS.md`)}`;

  function live(node) {
    const l = L();
    const c = node.counts || {};
    return [
      c.running ? h("span", { class: "gtr-chip run", title: l.running_hint, text: l.running(c.running) }) : null,
      c.yours ? h("span", { class: "gtr-chip you", title: l.yours_hint, text: l.yours(c.yours) }) : null,
    ];
  }

  function milestones(node) {
    const roll = node.kind === "pillar" ? node.rollup : null;
    const m = roll || node.milestones;
    if (!m || !m.total) return null;
    const l = L();
    const pct = Math.round((m.done / m.total) * 100);
    const title = roll ? [l.ms_roll_hint(roll.projects), roll.next ? l.ms_roll_next(roll.next) : ""].filter(Boolean).join("\n")
      : m.next ? l.ms_next(m.next.name) : "";
    return h("span", { class: "gtr-ms" + (roll ? " roll" : ""), title },
      h("span", { class: "gtr-bar", role: "img", "aria-label": `${m.done}/${m.total}` }, h("i", { style: { width: `${pct}%` } })),
      h("span", { text: roll ? l.ms_pct(m.done, m.total, pct) : l.ms(m.done, m.total) }));
  }

  // -- how much a goal gets done (the old dashboard's numbers, goals.py _progress) --------------
  const dash = () => window.ConsoleGoalsDash;
  function level(node) {
    const p = node.progress;
    const d = dash();
    if (node.kind !== "pillar" || !p || !d) return null;
    const s = d.strings();
    const hints = data.basis === "human" ? s.level_hint : s.level_hint_all;
    return h("span", { class: `gd-level gtr-level ${p.level}`, title: hints[p.level], text: s.level[p.level] });
  }

  // Under a goal's heading: its metric (current / target, change), the person's time on it and
  // the next milestone of its projects.
  function goalFacts(node) {
    const d = dash();
    if (node.kind !== "pillar" || !d) return null;
    const s = d.strings();
    const p = node.progress || {};
    const next = node.rollup?.next;
    return h("div", { class: "gtr-facts-line" },
      d.metricBlock(node),
      h("span", { class: "gd-row-num", title: s.touched_hint, text: s.touched_short(p.touched_7 || 0, p.touched_30 || 0) }),
      p.ai_only_7 ? h("span", { class: "gd-ai-only", title: s.ai_only_hint, text: s.ai_only(p.ai_only_7) }) : null,
      next ? h("span", { class: "dim gtr-ms-next", text: L().ms_roll_next(next) }) : null);
  }

  function nextLine(node) {
    const l = L();
    const text = node.next || node.focus || (node.milestones?.next ? l.ms_next(node.milestones.next.name) : null);
    if (!text) return null;
    // Next actions are Markdown lines: drop the markup, keep one line, the rest on hover.
    const clean = String(text).replace(/\[\[([^\]|]*\|)?([^\]]*)\]\]/g, "$2").replace(/\*\*|`/g, "").trim();
    return h("div", { class: "gtr-next dim", title: clean, text: `${l.next} ${clean}` });
  }

  // -- project states ----------------------------------------------------------------------
  function stateBadge(node) {
    if (node.kind !== "project" || !node.status) return null;
    const l = L();
    const s = node.status;
    const note = node.status_note;
    const warn = note === "unknown" || note === "unset";
    const title = [l.st_hint[s],
      note === "legacy" ? l.st_legacy(node.status_raw, l.st[s]) : note === "unknown" ? l.st_unknown(node.status_raw)
        : note === "unset" ? l.st_unset : ""].filter(Boolean).join("\n");
    return h("span", { class: `gtr-st st-${s}` + (warn ? " warn" : ""), title, "data-state": s },
      `${ST_ICON[s]} ${l.st[s]}${warn ? " ⚠" : ""}`);
  }

  // A goal's (or folder's) projects by state, as icons and numbers: 🔥3 🛠️2 ⏳1.
  function stateRoll(node) {
    const t = node.statuses;
    if (node.kind === "project" || !t || !Object.keys(t).length) return null;
    const l = L();
    const title = [l.st_roll_hint, ...STATES.filter((s) => t[s]).map((s) => `${ST_ICON[s]} ${l.st[s]}: ${t[s]}`)].join("\n");
    return h("span", { class: "gtr-sts", title, "aria-label": title },
      ...STATES.filter((s) => t[s]).map((s) => h("span", { class: `gtr-sts-i st-${s}` + (shownStates.has(s) ? "" : " off"),
        text: `${ST_ICON[s]}${t[s]}` })));
  }

  // A node is folded away when its own state is filtered out and nothing under it is shown;
  // anything running or waiting on the person stays in sight whatever its state.
  function quiet(node) {
    if (node.kind === "pillar") return false;
    const c = node.counts || {};
    if (c.running || c.yours) return false;
    if (node.kind === "project" && shownStates.has(node.status || "active")) return false;
    const below = node.statuses || {};
    if (Object.keys(below).some((s) => shownStates.has(s))) return false;
    if (node.kind !== "project") return Object.keys(below).length > 0 && !node.items.length;
    return true;
  }

  // The projects inside folded nodes, by state, for the "+ show" line.
  function quietTally(list) {
    const t = {};
    for (const n of list) {
      if (n.kind === "project" && n.status) t[n.status] = (t[n.status] || 0) + 1;
      for (const [s, k] of Object.entries(n.statuses || {})) t[s] = (t[s] || 0) + k;
    }
    return t;
  }

  function quietLine(parent, list, depth) {
    const l = L();
    const isOpen = quietOpen.has(parent.id);
    const t = quietTally(list);
    const parts = STATES.filter((s) => t[s]).map((s) => `${ST_ICON[s]}${t[s]}`).join(" ") || String(list.length);
    return h("div", { class: `gtr-line gtr-quiet-toggle depth-${Math.min(depth, 4)}` },
      h("button", { type: "button", class: "gtr-more", "aria-expanded": isOpen ? "true" : "false",
        onclick: () => flip(quietOpen, "goalTreeQuietOpen", parent.id), text: isOpen ? l.st_less : l.st_more(parts) }));
  }

  function stateFilter() {
    const l = L();
    const total = {};
    for (const n of Object.values(data.nodes)) {
      if (n.kind === "project" && n.status && n.setting !== "none") total[n.status] = (total[n.status] || 0) + 1;
    }
    if (!Object.keys(total).length) return null;
    const save = () => {
      localStorage.setItem("goalTreeStates", JSON.stringify([...shownStates]));
      draw(true);
    };
    const toggle = (s) => {
      if (shownStates.has(s)) shownStates.delete(s); else shownStates.add(s);
      save();
    };
    const showAll = () => { STATES.forEach((s) => shownStates.add(s)); save(); };
    // Only states that have projects: hiding an empty one hides nothing.
    const hidden = STATES.filter((s) => total[s] && !shownStates.has(s));
    return h("div", { class: "gtr-filter", role: "group", "aria-label": l.st_filter_hint, title: l.st_filter_hint },
      h("span", { class: "dim gtr-filter-label", text: l.st_filter }),
      ...STATES.map((s) => h("button", { type: "button", class: `gtr-chip gtr-fchip st-${s}` + (shownStates.has(s) ? " on" : ""),
        "aria-pressed": shownStates.has(s) ? "true" : "false", title: l.st_hint[s], "data-state": s, onclick: () => toggle(s),
        text: `${ST_ICON[s]} ${l.st[s]} ${total[s] || 0}` })),
      hidden.length ? h("div", { class: "gtr-hidden" },
        h("span", { text: l.st_hidden(hidden.map((s) => `${ST_ICON[s]} ${l.st[s]}`)) }),
        h("button", { type: "button", class: "btn ghost", onclick: showAll, text: l.st_all })) : null);
  }

  function line(node, depth, { head = false } = {}) {
    const l = L();
    const kids = node.children.length;
    const items = node.items.length;
    const canOpen = !head && kids > 0;
    const isOpen = opened.has(node.id);
    const title = `${node.number ? `${node.number} ` : ""}${node.title}`;
    const mark = node.state === "paused" ? l.paused : node.state === "done" ? l.done : "";
    const why = l.why[node.why] || "";
    const titleNode = canOpen
      ? h("button", { type: "button", class: "gtr-title", "aria-expanded": isOpen ? "true" : "false",
          title: isOpen ? l.close : l.open, onclick: () => flip(opened, "goalTreeOpen", node.id) },
          h("span", { class: "gtr-caret", text: isOpen ? "▾" : "▸" }), `${l.kind[node.kind] || ""} ${mark}${title}`)
      : h("span", { class: "gtr-title" + (head ? " head" : "") }, `${l.kind[node.kind] || ""} ${mark}${title}`);
    const href = noteHref(node);
    return h("div", { class: `gtr-line depth-${Math.min(depth, 4)}` + (head ? " gtr-head" : ""),
      "data-node": node.id, title: why },
      h("div", { class: "gtr-main" },
        titleNode,
        stateBadge(node),
        level(node),
        stateRoll(node),
        ...live(node),
        milestones(node),
        items ? h("button", { type: "button", class: "gtr-chip gtr-threads" + (threadsShown.has(node.id) ? " on" : ""),
          title: l.threads_hint, onclick: () => flip(threadsShown, "goalTreeThreads", node.id), text: l.threads(items) }) : null,
        node.unknown ? h("span", { class: "gtr-chip warn", text: l.unknown(node.setting) }) : null,
        node.kind === "project" && !node.done_when ? h("span", { class: "gtr-chip dim", text: l.no_done_when }) : null,
        h("span", { class: "gtr-spacer" }),
        askButton(node),
        refreshButton(node.id, false),
        checkButton(node.id, false),
        href ? h("a", { class: "gtr-note", href, title: href.slice(6), text: l.note }) : null,
        node.kind !== "pillar" ? h("button", { type: "button", class: "btn ghost gtr-menu", title: l.menu_hint, "aria-label": l.menu_hint,
          onclick: (e) => picker(node, e.currentTarget), text: "⋯" }) : null),
      head ? goalFacts(node) : null,
      head && node.done_when ? h("div", { class: "gtr-done dim", text: `${l.done_when} ${node.done_when}` }) : null,
      nextLine(node));
  }

  // Threads placed on one node: parents only (a child thread is reached from its parent).
  const isRunning = (i) => i.running || i.status === "running";
  const rank = (i) => (i.bucket === "me" ? 0 : isRunning(i) ? 1 : i.bucket === "done" ? 3 : 2);
  function threads(node, depth) {
    const byId = state.byId;
    const members = new Set(node.items);
    const list = node.items.map((id) => byId.get(id)).filter((i) => i && !(i.parent_id && members.has(i.parent_id)))
      .sort((a, b) => rank(a) - rank(b) || (b.last_activity_at || "").localeCompare(a.last_activity_at || ""));
    if (!list.length) return null;
    return h("ul", { class: `gtr-threads-list depth-${Math.min(depth, 4)}` }, ...list.map((item) =>
      h("li", { class: "gtr-thread" + (isRunning(item) ? " run" : item.bucket === "me" ? " you" : "") + (item.bucket === "done" ? " done" : "") },
        h("button", { type: "button", class: "gtr-thread-go", onclick: () => openItem(item.id) },
          h("span", { class: "gtr-thread-st", text: STATUS_ICON[item.status] || "·" }),
          h("span", { class: "gtr-thread-title", text: item.title || item.id }),
          h("span", { class: "dim gtr-thread-at", text: item.last_activity_at ? rel(item.last_activity_at) : "" })))));
  }

  // A node's children, and theirs when opened. The first level under a card is always shown.
  function placed(node, depth, out) {
    if (!threadsShown.has(node.id)) return;
    const list = threads(node, depth);
    if (list) out.push(list);
  }

  function branch(node, depth, out) {
    const folded = [];
    const show = (child) => {
      out.push(line(child, depth));
      placed(child, depth + 1, out);
      if (opened.has(child.id)) branch(child, depth + 1, out);
    };
    for (const id of node.children) {
      const child = data.nodes[id];
      if (!child) continue;
      if (quiet(child)) folded.push(child); else show(child);
    }
    if (!folded.length) return;
    // Folded projects keep one line; opened, they show under it like any other.
    out.push(quietLine(node, folded, depth));
    if (quietOpen.has(node.id)) folded.forEach(show);
  }

  function card(node) {
    const out = [line(node, 0, { head: true })];
    placed(node, 1, out);
    branch(node, 1, out);
    if (!node.children.length && !node.items.length) out.push(h("p", { class: "dim gtr-empty", text: L().none }));
    return h("section", { class: "gtr-card" + (node.state && node.state !== "active" ? " inactive" : ""), "data-node": node.id }, ...out);
  }

  function section(key, label, hint, nodes) {
    if (!nodes.length) return null;
    const l = L();
    const isOpen = sections.has(key);
    const rows = [];
    if (isOpen) {
      for (const node of nodes) {
        rows.push(h("div", { class: "gtr-line gtr-loose", "data-node": node.id },
          h("div", { class: "gtr-main" },
            h("span", { class: "gtr-title" }, `${l.kind[node.kind] || ""} ${node.path || node.title}`),
            stateBadge(node),
            ...live(node),
            node.unknown ? h("span", { class: "gtr-chip warn", text: l.unknown(node.setting) }) : null,
            h("span", { class: "gtr-spacer" }),
            key === "out"
              ? h("button", { type: "button", class: "btn ghost", text: l.restore, onclick: () => place(node, null) })
              : h("button", { type: "button", class: "btn gtr-put", text: l.put, onclick: (e) => picker(node, e.currentTarget) }))));
      }
    }
    return h("section", { class: "gtr-card gtr-section" },
      h("button", { type: "button", class: "gtr-section-head", "aria-expanded": isOpen ? "true" : "false", title: hint || "",
        onclick: () => flip(sections, "goalTreeSections", key) },
        h("span", { class: "gtr-caret", text: isOpen ? "▾" : "▸" }), label),
      ...rows);
  }

  // -- threads on folders that are gone ------------------------------------------------------
  // The server splits them: an archived project's threads are finished (the same Done as the
  // board, with undo); a folder that moved or was renamed has its threads rebound.
  async function finishThreads(ids) {
    const l = L();
    const finish = window.ConsoleFinish;
    if (!finish || !ids.length) return;
    toast(l.finishing);
    const result = await finish.completeMany(finish.targets(ids));
    await load(true);
    if (typeof refresh === "function") await refresh();
    if (result.errors.size) toast(l.finish_failed(result.errors.size));
    if (!result.completed.length) return;
    undoToast(l.finished(result.completed.length), async () => {
      for (const id of [...result.completed].reverse()) {
        try { await api(`/items/${encodeURIComponent(id)}/reopen`, { method: "POST", body: {} }); }
        catch (err) { toast(err.message); }
      }
      toast(l.reopened);
      await load(true);
      if (typeof refresh === "function") await refresh();
    });
  }

  function staleThreads(s) {
    const l = L();
    const list = s.threads || [];
    if (!list.length) return null;
    return h("ul", { class: "gtr-threads-list gtr-stale-threads" }, ...list.map((t) =>
      h("li", { class: "gtr-thread" },
        h("a", { class: "gtr-thread-go", href: `#focus/${encodeURIComponent(t.id)}`, title: l.open_thread },
          h("span", { class: "gtr-thread-st", text: STATUS_ICON[t.status] || "·" }),
          h("span", { class: "gtr-thread-title", text: t.title || t.id })),
        h("button", { type: "button", class: "btn ghost small gtr-finish-one", text: l.finish_one,
          onclick: () => finishThreads([t.id]) }))));
  }

  function staleRow(s, folders) {
    const l = L();
    const archived = Boolean(s.archive);
    const ids = (s.threads || []).map((t) => t.id);
    return h("div", { class: "gtr-line gtr-loose gtr-stale" + (archived ? " gtr-archived" : ""), "data-path": s.path },
      h("div", { class: "gtr-main" },
        h("span", { class: "gtr-title" }, `🗂️ ${s.path}`),
        h("span", { class: "gtr-chip", text: `🧵 ${s.count}` }),
        archived ? h("span", { class: "gtr-chip dim", title: s.archive, text: l.archived_at(s.archive) }) : null,
        h("span", { class: "gtr-spacer" }),
        archived
          ? h("button", { type: "button", class: "btn primary gtr-finish-all", text: l.finish_all(ids.length),
              onclick: () => finishThreads(ids) })
          : s.guess ? h("button", { type: "button", class: "btn gtr-put", text: l.rebind_to(s.guess), onclick: () => rebind(s.path, s.guess) }) : null,
        archived ? null : h("button", { type: "button", class: "btn ghost", text: l.rebind_pick, onclick: (e) => {
          document.querySelector(".ws-bind-pop")?.remove();
          popup(e.currentTarget, l.folder_pick, l.folder_pick, folders.map((p) => ({ label: p, run: () => rebind(s.path, p) })));
        } })),
      staleThreads(s));
  }

  function staleSection(key, list, label, hint) {
    if (!list.length) return null;
    const isOpen = sections.has(key);
    const folders = Object.values(data.nodes).filter((n) => n.kind !== "pillar").map((n) => n.path).sort();
    return h("section", { class: `gtr-card gtr-section gtr-section-${key}` },
      h("button", { type: "button", class: "gtr-section-head", "aria-expanded": isOpen ? "true" : "false", title: hint,
        onclick: () => flip(sections, "goalTreeSections", key) },
        h("span", { class: "gtr-caret", text: isOpen ? "▾" : "▸" }), label),
      isOpen ? h("p", { class: "dim gtr-empty", text: hint }) : null,
      ...(isOpen ? list.map((s) => staleRow(s, folders)) : []));
  }

  function staleSections() {
    const l = L();
    const all = data.stale_paths || [];
    const archived = all.filter((s) => s.archive);
    const moved = all.filter((s) => !s.archive);
    const count = (list) => list.reduce((n, s) => n + s.count, 0);
    return [
      staleSection("archived", archived, l.archived(count(archived)), l.archived_hint),
      staleSection("stale", moved, l.stale(count(moved)), l.stale_hint),
    ];
  }

  // -- asking the AI from the tree ------------------------------------------------------------
  // Reuses the note viewer's route (POST /workspace/note/ask): the note is the goals note (a
  // pillar of it) or a folder's key file, so the thread is pinned to that folder. With
  // goal_tree the server adds the goal, milestones and next step it reads itself.
  function askTarget(node) {
    if (!node) return data.note ? { path: data.note.path, revision: data.note.revision, where: L().ask_goals } : null;
    const where = `${node.number ? `${node.number} ` : ""}${node.title}`;
    if (node.kind === "pillar") {
      return data.note ? { path: data.note.path, revision: data.note.revision, pillar: node.pillar || null, where } : null;
    }
    return node.file && node.revision ? { path: node.file, revision: node.revision, where } : null;
  }

  function askButton(node) {
    const target = askTarget(node);
    if (!target) return null;
    const l = L();
    return h("button", { type: "button", class: "btn ghost gtr-ask", title: l.ask_node_hint, "aria-label": l.ask_node_hint,
      text: "🤖", onclick: () => openAsk(target) });
  }

  const ASK_FILES = "goal-tree-ask"; // ConsolePaste key of the ask panel's attachments

  function openAsk(target) {
    const l = L();
    const el = box();
    el.querySelector(":scope > .gtr-ask-panel")?.remove();
    const area = h("textarea", { class: "gtr-ask-text", rows: "3", placeholder: l.ask_placeholder, "aria-label": l.ask_title(target.where) });
    const send = h("button", { type: "button", class: "btn primary gtr-ask-send", text: l.ask_send });
    // Screenshots and files: pasted, dropped or picked with 📎, as in a thread's reply box.
    const paste = window.ConsolePaste;
    const tray = h("div", { class: "paste-tray", hidden: true });
    const close = () => { paste?.clear(ASK_FILES); panel.remove(); };
    const panel = h("section", { class: "gtr-card gtr-ask-panel", role: "region", "aria-label": l.ask_title(target.where) },
      h("strong", { class: "gtr-ask-head", text: l.ask_title(target.where) }),
      tray, area,
      h("div", { class: "gtr-ask-bar" }, send, paste ? paste.button(ASK_FILES) : null,
        h("button", { type: "button", class: "btn ghost", text: l.ask_cancel, onclick: close })));
    paste?.clear(ASK_FILES); // a panel opened again starts without the last one's files
    paste?.attach(area, ASK_FILES, tray);
    const submit = async () => {
      const text = area.value.trim();
      const files = paste ? paste.ready(ASK_FILES) : [];
      if (files === null) { toast(l.ask_uploading); return; }
      if (!text && !files.length) { toast(l.ask_empty); area.focus(); return; }
      send.disabled = true;
      try {
        const answer = await api("/workspace/note/ask", { method: "POST", body: {
          path: target.path, revision: target.revision, text, goal_tree: true,
          ...(files.length ? { files } : {}),
          ...(target.pillar ? { pillar: target.pillar } : {}) } });
        paste?.clear(ASK_FILES);
        panel.remove();
        sentToast(answer?.item?.id);
        await load(true);
      } catch (err) {
        toast(err.message);
      } finally {
        send.disabled = false;
      }
    };
    send.addEventListener("click", submit);
    area.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); submit(); }
      if (e.key === "Escape") { e.stopPropagation(); close(); }
    });
    const head = el.querySelector(":scope > .gtr-top");
    if (head) head.after(panel); else el.prepend(panel);
    panel.scrollIntoView({ block: "nearest" });
    area.focus();
  }

  function sentToast(id) {
    const l = L();
    const t = h("div", { class: "toast undo", role: "status" },
      h("span", { text: l.ask_sent }),
      id ? h("a", { class: "btn", href: `#focus/${encodeURIComponent(id)}`, text: l.ask_open, onclick: () => t.remove() }) : null);
    showToast(t);
    setTimeout(() => t.remove(), 12000);
  }

  function header() {
    const l = L();
    const facts = [];
    if (data.unbound?.length) facts.push(l.unbound(data.unbound.length));
    const d = dash();
    const rate = data.focus_rate || {};
    const tiles = d ? ["7", "30"].filter((k) => rate[k]).map((k) => d.rateTile(rate[k])) : [];
    const s = d?.strings();
    return h("div", { class: "gtr-top" },
      h("div", { class: "gtr-heading" }, h("strong", { text: l.title }), h("span", { class: "gtr-badge", text: l.preview })),
      tiles.length ? h("div", { class: "gd-rates gtr-rates", title: data.basis === "human" ? s.basis_human : s.basis_all }, ...tiles) : null,
      facts.length ? h("div", { class: "dim gtr-facts", text: facts.join(" · ") }) : null,
      h("span", { class: "gtr-spacer" }),
      stateFilter(),
      h("div", { class: "gtr-checks" },
        h("button", { type: "button", class: "btn ghost gtr-list", title: l.check_list_hint, text: l.check_list,
          onclick: () => showFindings(null) }),
        refreshButton(null, true),
        checkButton(null, true)));
  }

  function addBar(add) {
    const dash = window.ConsoleGoalsDash?.strings?.() || {};
    return h("div", { class: "gd-add gtr-add" },
      h("div", { class: "gd-add-head" },
        h("button", { type: "button", class: "btn gd-add-goal" + (add.open ? " ghost" : " primary"), title: dash.add_hint || "",
          "aria-expanded": add.open ? "true" : "false", onclick: () => add.toggle(), text: add.open ? dash.add_close : dash.add_goal }),
        askTarget(null) ? h("button", { type: "button", class: "btn gtr-ask-goals", title: L().ask_hint,
          onclick: () => openAsk(askTarget(null)), text: L().ask }) : null),
      add.open ? add.form() : null);
  }

  // -- drawing ----------------------------------------------------------------------------
  // The whole body is rebuilt only when what it shows changed; the pillar form being typed
  // in is a separate node and stays.
  function draw(force = false) {
    const el = box();
    if (!el || el.hidden) return;
    if (!data) {
      el.replaceChildren(h("p", { class: "dim gtr-loading", text: L().loading }));
      paintedSig = "";
      addNode = null;
      return;
    }
    el.querySelector(":scope > .gtr-loading")?.remove();
    const sig = JSON.stringify([document.documentElement.lang, data.sig || data, [...opened], [...threadsShown],
      [...sections], [...shownStates], [...quietOpen], state.items.length]);
    let head = el.querySelector(":scope > .gtr-top");
    let body = el.querySelector(":scope > .gtr-body");
    if (force || sig !== paintedSig || !body || !head) {
      const nextHead = data.available ? header() : h("div", { class: "gtr-top" });
      const next = h("div", { class: "gtr-body" }, ...render());
      if (head) head.replaceWith(nextHead); else el.prepend(nextHead);
      if (body) body.replaceWith(next); else el.append(next);
      head = nextHead;
      body = next;
      paintedSig = sig;
    }
    placeAdd(el, body);
  }

  function placeAdd(el, body) {
    const add = actions?.add;
    if (!add || !data || !data.available) { if (addNode) addNode.remove(); addNode = null; return; }
    const sig = JSON.stringify([document.documentElement.lang, add.open, Boolean(data.note)]);
    const kept = addNode && addNode.isConnected;
    const typing = kept && addNode.contains(document.activeElement) && document.activeElement.matches("textarea, input, select");
    if (kept && (sig === addSig || (add.open && typing))) return;
    const next = addBar(add);
    if (kept) addNode.replaceWith(next); else el.insertBefore(next, body);
    addNode = next;
    addSig = sig;
  }

  function render() {
    const l = L();
    if (!data.available) return [h("p", { class: "dim", text: data.error || data.reason || "" })];
    const nodes = data.nodes;
    const roots = data.roots.map((id) => nodes[id]).filter(Boolean);
    const active = roots.filter((n) => !n.state || n.state === "active");
    const rest = roots.filter((n) => n.state && n.state !== "active");
    const loose = data.loose.map((id) => nodes[id]).filter(Boolean);
    const out = Object.values(nodes).filter((n) => n.kind !== "pillar" && n.setting === "none");
    return [
      ...staleSections(),
      section("loose", l.loose(loose.length), l.loose_hint, loose),
      ...active.map(card),
      ...rest.map(card),
      section("out", l.out(out.length), "", out),
    ].filter(Boolean);
  }

  // goalsSig: the goals note's signature; a pillar added or renamed there reloads the tree.
  let goalsSig = null;
  function paint(goalActions, sig = null) {
    actions = goalActions;
    const el = box();
    if (!el) return;
    el.hidden = false;
    const changed = goalsSig !== null && sig !== goalsSig;
    goalsSig = sig;
    load(changed);
    draw();
  }

  return { paint, hide, load };
})();
