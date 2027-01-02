// 🗓 Schedules (#2751): everything that runs by itself. What needs a look, what runs next, every
// schedule, and the results of all of them, newest first. AI tasks, built-in routines, private
// jobs and an external scheduler's jobs come from /schedules in one shape, so nobody has to know
// which is which. The form is scheduleform.js, private jobs are schedulecommands.js. Loaded before app.js, which asks nav(), title(), active()
// and paint(). Times are shown in the relay's time zone: that is the clock schedules follow.
"use strict";

window.ConsoleSchedules = (() => {
  const VIEW = "schedules";
  const BADGE_MS = 60_000, IDLE_MS = 30_000, BUSY_MS = 4_000;
  const FOLD_OVER = 8;
  const ALWAYS_ON = "https://github.com/ebibibi/ebi-agent-chat-relay/blob/main/docs/always-on.md";
  const ja = () => document.documentElement.lang === "ja";
  const JA = {
    title: "🗓 定期実行", create: "＋ 新しい予定", ai: "⚙️ 外部ジョブのAIと、点検の詳しい設定", down: "↓ 実行の結果", loading: "読み込み中…",
    failed_load: "予定を読み込めませんでした。", retry: "再読み込み",
    unavailable: "この環境ではスケジューラが動いていないため、予定を作れません。",
    zone: (z) => `時刻は、Consoleが動いているコンピューターの時間（${z}）です。`,
    attention: (n) => `確認が必要な失敗 ${n}件`, checked: "確認した", again: "もう一度実行", open: "会話を開く",
    next: "次に動くもの", nothing_next: "これから動く予定はありません。",
    repeating: "くり返しの予定", once: "1回だけの予定", finished: (n) => `終わった1回だけの予定（${n}件）`,
    routines: "管理者が追加した処理（AIを使いません）", jobs: "外部スケジューラのジョブ（見るだけ）",
    results: "実行の結果", all: "すべて", only_ai: "AIの予定", only_jobs: "外部ジョブ", only_commands: "専用ジョブ", rest: (n) => `残り${n}件も表示`, only_failed: "失敗だけ", only_one: (n) => `「${n}」だけ表示中`, show_all: "すべて表示",
    no_results: "まだ結果はありません。予定が動くと、ここに並びます。", no_failures: "失敗はありません。", more: "もっと見る",
    welcome: "決まった時刻に、AIへ仕事を頼めます", lead: "結果は会話として残るので、読んで続きを頼めます。ひな形を選ぶと、内容を直してから作れます。会話の中で「毎朝9時にやって」と頼んでも作れます。",
    run: "今すぐ1回", pause: "停止", resume: "再開", edit: "編集", history: "結果を見る", new_date: "日時を選び直す",
    paused: "停止中", running: "実行中", next_at: (t) => `次回 ${t}`, last: "前回", never: "まだ実行なし", unknown_next: "次回は不明", unknown_last: "前回は不明",
    started: "実行を始めました", saved: "保存しました", removed: "削除しました", manual: "手動", startup: "起動時", attempt: (n) => `試行${n}回目`,
    continues: (t) => `「${t}」の続き`, conversation: "会話", took: (d) => `所要 ${d}`,
    daily: (t) => `毎日 ${t}`, weekdays: (t) => `平日 ${t}`, weekly: (d, t) => `毎週 ${d} ${t}`, hours: (n) => `${n}時間ごと`,
    minutes: (n) => `${n}分ごと`, seconds: (n) => `${n}秒ごと`, days_at: (n, t) => `${n}日ごと ${t}`, once_at: (t) => `1回だけ ${t}`, choose: "日時を選ぶ", by_job: "予定は外部で管理",
    today: "今日", tomorrow: "明日", yesterday: "昨日", days: { mon: "月", tue: "火", wed: "水", thu: "木", fri: "金", sat: "土", sun: "日" }, day_sep: "・",
    s: { running: "実行中", success: "完了", waiting: "返事待ち", failed: "失敗", cancelled: "取り消し", interrupted: "中断", timeout: "時間切れ", pending: "要確認", skipped: "見送り", unknown: "結果不明" },
    interrupted: "Consoleの再起動などで途中で止まりました。", pending: "目標画面や記録を確認してください。",
    problems: { "The external scheduler's job list could not be read.": "外部スケジューラのジョブ一覧を読めませんでした。",
      "Another Console process runs the built-in routines.": "内蔵の点検は、別のConsoleが動かしています。",
      "The built-in routines could not be read.": "内蔵の点検を読めませんでした。",
      "The private jobs could not be read.": "専用ジョブを読めませんでした。" },
    routine: { "goal-check": "目標と作業の整合性チェック", "workspace-delivery": "ノートの取り込み", "note-filing": "ノートの取り込み" },
    standard: "標準ジョブ（Consoleに付属・AIを使いません）", enable: "有効にする", refused: "いまは有効にできません。表示を更新しました。",
    about: { "goal-check": "達成した目標に残っている作業や、記録の食い違いを調べます。",
      filing: "AIが会話ごとに書いた記録を、普段のノートへ1分ごとに取り込みます。手で写す必要がなくなり、編集中のノートは上書きしません。" },
    filing: {
      missing: "使うには、別のソフト Ebi Workspace（任意）が必要です。無くても、Consoleのほかの機能はすべて使えます。",
      since: "取り込みには、バージョン2.5以降が必要です。", windows: "Windowsではまだ使えません。",
      details: "Ebi Workspaceの内容を見る",
      outdated: (v) => `導入済みのEbi Workspace${v ? `（${v}）` : ""}は、ここからの有効化に対応していません。`,
      update: "2.5以降に更新すると、ここで有効にできます。更新は、Claude CodeかCodexのプラグイン更新で行います。",
      ready: (v) => `Ebi Workspace${v ? ` ${v}` : ""} を確認しました。ほかの仕組みで取り込んでいる場合は、先にそちらを止めてください。`,
      contexts: "新しいコンテキストも、確認なしで取り込む", contexts_about: "AIへの指示書（AGENTS.md）も自動で入ります。オフのときは、人の確認待ちになります。",
      external: "管理者の設定により、別の仕組みが取り込みを担当しています。", on: "有効になっていますが、いまは取り込めません。",
      platform: "このコンピューターのOSでは、まだ使えません。", tools: "GitかPython 3が無いか、古すぎます。新しくすると有効にできます。",
      not_git: "ノートのフォルダーがGitで管理されていないか、まだコミットがありません。Gitで管理すると有効にできます。", branch: "ノートのフォルダーで、正本のブランチを確かめられません。正本のブランチに切り替えてください。",
      identity: "ノートのフォルダーで、Gitの名前とメールアドレスが未設定です。設定すると有効にできます。", busy: "ノートのフォルダーで、Gitの操作か競合の解消が途中です。終わると有効にできます。",
      folder: "ノートのフォルダーが、専用のGitリポジトリの一番上ではありません。一番上のフォルダーを、保存先に設定してください。", stale_lock: "前回の取り込みが途中で止まった跡が残っています。動いている処理がないことを確かめてから、Ebi WorkspaceのSAVE.mdの手順で片付けてください。",
      legacy: "以前の方式の取り込み待ちが残っています。先にそちらを終わらせてください。", untrusted: "Ebi Workspaceのフォルダーを、ほかの利用者が書き換えられる状態です。権限を直すと有効にできます。",
      notes_folder: "ノートのフォルダーがまだ決まっていません。Claude CodeかCodexで「セットアップして」と頼んでください。", newer: "Ebi Workspaceのほうが新しいため、確認できません。Consoleを更新してください。",
      no_answer: "Ebi Workspaceの対応状況を確認できませんでした。1分ほどで、もう一度確認します。", other_consumer: "別の仕組みが、少し前に取り込みを動かしました。そちらを止めて15分ほどたつと、ここで有効にできます。",
      setting: "管理者が起動時に指定したEbi Workspaceを使えません。設定を確認してください。", unknown: "Ebi Workspaceの準備がまだできていません。",
    },
    needs: "予定が動くのは、Consoleのあるコンピューターが起きていて、Consoleが動いている間だけです。止まっていた間のAIの予定は、次に動いたとき1回だけ実行します。", keep: "つけっぱなしにする方法（英語）",
    make: "🗓 定期実行にする",
  };
  const EN = {
    title: "🗓 Schedules", create: "+ New schedule", ai: "⚙️ AI for external jobs, and check details", down: "↓ Results", loading: "Loading…",
    failed_load: "Schedules could not be loaded.", retry: "Try again",
    unavailable: "The scheduler is not running here, so schedules cannot be created.",
    zone: (z) => `Times are those of the computer the Console runs on (${z}).`,
    attention: (n) => n === 1 ? "1 failure to check" : `${n} failures to check`, checked: "Checked", again: "Run again", open: "Open conversation",
    next: "Next", nothing_next: "Nothing is due to run.",
    repeating: "Repeating", once: "One time", finished: (n) => `Finished one-time work (${n})`,
    routines: "Added by the administrator (no AI)", jobs: "Jobs of the external scheduler (read only)",
    results: "Results", all: "All", only_ai: "AI schedules", only_jobs: "External jobs", only_commands: "Private jobs", rest: (n) => `Show ${n} more`, only_failed: "Failures only", only_one: (n) => `Only “${n}”`, show_all: "Show all",
    no_results: "No results yet. They appear here once a schedule has run.", no_failures: "No failures.", more: "Show more",
    welcome: "Give the AI work at set times", lead: "Each result is a conversation: read it and ask for more. Pick a template and change it before you create it. You can also ask in any conversation: “do this every morning at 9”.",
    run: "Run once now", pause: "Pause", resume: "Resume", edit: "Edit", history: "Results", new_date: "Choose a new date",
    paused: "Paused", running: "Running", next_at: (t) => `Next ${t}`, last: "Last", never: "Not run yet", unknown_next: "Next run unknown", unknown_last: "Last run unknown",
    started: "Started", saved: "Saved", removed: "Deleted", manual: "by hand", startup: "at engine start", attempt: (n) => `attempt ${n}`,
    continues: (t) => `Continues “${t}”`, conversation: "conversation", took: (d) => `took ${d}`,
    daily: (t) => `Every day at ${t}`, weekdays: (t) => `Weekdays at ${t}`, weekly: (d, t) => `Every ${d} at ${t}`, hours: (n) => n === 1 ? "Every hour" : `Every ${n} hours`,
    minutes: (n) => `Every ${n} min`, seconds: (n) => `Every ${n} s`, days_at: (n, t) => `Every ${n} days at ${t}`, once_at: (t) => `Once, ${t}`, choose: "you choose when", by_job: "Timed by its own scheduler",
    today: "today", tomorrow: "tomorrow", yesterday: "yesterday", days: { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" }, day_sep: ", ",
    s: { running: "Running", success: "Finished", waiting: "Waiting for you", failed: "Failed", cancelled: "Cancelled", interrupted: "Cut off", timeout: "Timed out", pending: "Needs a look", skipped: "Skipped", unknown: "Result unknown" },
    interrupted: "A restart or crash stopped it partway.", pending: "Check Goals or the records.",
    problems: {}, routine: {},
    standard: "Standard jobs (come with the Console, no AI)", enable: "Switch on", refused: "It cannot be switched on right now. The screen is up to date again.",
    about: { "goal-check": "Looks for work left on achieved goals and records that disagree.",
      filing: "Files the records the AI writes in each conversation into your notes, every minute. Nothing to copy by hand, and a note you are editing is never overwritten." },
    filing: {
      missing: "It needs Ebi Workspace, a separate and optional product. Everything else in the Console works without it.",
      since: "Filing needs version 2.5 or later.", windows: "It does not work on Windows yet.",
      details: "About Ebi Workspace",
      outdated: (v) => `Your Ebi Workspace${v ? ` (${v})` : ""} cannot be switched on from here yet.`,
      update: "Update it to 2.5 or later, with the plugin update of Claude Code or Codex. Then switch this on here.",
      ready: (v) => `Ebi Workspace${v ? ` ${v}` : ""} is ready. If something else files your notes, stop that first.`,
      contexts: "Also bring in new contexts without a review", contexts_about: "Their instructions for the AI (AGENTS.md) come in automatically too. While this is off, they wait for a person to check them.",
      external: "The administrator's setting gives this work to something else.", on: "It is on, but cannot file notes right now.",
      platform: "It does not work on this computer's system yet.", tools: "Git or Python 3 is missing or too old. Install a current one to switch this on.",
      not_git: "Your notes folder is not under Git, or has no commit yet. Put it under Git to switch this on.", branch: "The main branch of your notes folder is not clear or not checked out. Switch the folder to it.",
      identity: "Git has no name and mail address for your notes folder. Set them to switch this on.", busy: "A Git operation or conflict in your notes folder is not finished. Finish it to switch this on.",
      folder: "Your notes folder is not the top of a Git repository of its own. Set the top folder as the notes folder.", stale_lock: "An earlier run stopped partway and left its lock. Make sure nothing is running, then clear it as SAVE.md of Ebi Workspace describes.",
      legacy: "Notes queued the earlier way are still waiting. Finish those first.", untrusted: "Other users can change the Ebi Workspace folder. Correct its permissions to switch this on.",
      notes_folder: "No notes folder is set yet. Ask Claude Code or Codex to set up Ebi Workspace.", newer: "Ebi Workspace is newer than this Console understands. Update the Console.",
      no_answer: "Ebi Workspace did not say whether it is ready. The Console asks again in about a minute.", other_consumer: "Something else filed notes a moment ago. Stop it, and about 15 minutes later you can switch this on.",
      setting: "The Ebi Workspace chosen at startup cannot be used. Check the administrator's setting.", unknown: "Ebi Workspace is not ready yet.",
    },
    needs: "Schedules run only while the computer with the Console is awake and the Console is running. AI work missed meanwhile runs once when it is back.", keep: "How to keep it running",
    make: "🗓 Make this a schedule",
  };
  const L = () => ja() ? JA : EN;
  const NOT_USABLE = "This job cannot be used here at the moment."; // routines.py
  const ICON = { running: "⚙️", success: "✅", waiting: "❓", failed: "⚠️", cancelled: "⏹", interrupted: "⚠️", timeout: "⚠️", pending: "👀", skipped: "⏭️", unknown: "❔" };
  const BAD = new Set(["failed", "interrupted", "timeout"]);
  const commands = window.ConsoleScheduleCommands;

  let data = null, error = "", attention = 0;
  let runs = [], next = null, only = "", kind = "", failed = false; // only: one schedule, kind: one source
  let allBad = false; // show every failure, not only the latest
  let box = null, drawn = "", timer = 0, badgeTimer = 0, asked = 0;
  const busy = new Set(); // schedules an action of this browser is under way for
  const folds = new Map(); // which groups this person opened or closed

  const active = () => state.view === VIEW;

  // -- words -----------------------------------------------------------------------------------
  // The relay's wall clock, whatever zone this browser is in: shift the moment, read it as UTC.
  const shifted = (iso) => new Date(new Date(iso).getTime() + (data?.zone?.offset_minutes || 0) * 60_000);
  const dayOf = (date) => Math.floor(date.getTime() / 864e5);
  function when(iso) {
    const date = shifted(iso);
    if (isNaN(date)) return "—";
    const time = `${String(date.getUTCHours()).padStart(2, "0")}:${String(date.getUTCMinutes()).padStart(2, "0")}`;
    const away = dayOf(date) - dayOf(shifted(new Date().toISOString()));
    const near = { [-1]: L().yesterday, 0: L().today, 1: L().tomorrow }[away];
    if (near) return `${near} ${time}`;
    const day = date.toLocaleDateString(ja() ? "ja" : "en", { timeZone: "UTC", month: ja() ? "numeric" : "short", day: "numeric",
      weekday: "short", year: Math.abs(away) > 300 ? "numeric" : undefined });
    return `${day} ${time}`;
  }
  const stamp = (iso) => h("time", { datetime: iso, text: when(iso) });
  function rule(r) {
    const t = L();
    if (!r) return "";
    if (r.type === "daily" || r.type === "weekdays") return t[r.type](r.time);
    if (r.type === "weekly") return t.weekly(r.weekdays.map((d) => t.days[d]).join(t.day_sep), r.time);
    if (r.type === "hours") return t.hours(r.hours);
    if (r.type === "once") return t.once_at(r.at ? when(r.at) : t.choose);
    if (r.type === "external") return r.text.length ? r.text.join(", ") : t.by_job;
    if (r.time) return r.seconds % 86400 ? t.minutes(Math.round(r.seconds / 60)) : t.days_at(r.seconds / 86400, r.time);
    return r.seconds % 60 ? t.seconds(r.seconds) : t.minutes(r.seconds / 60);
  }
  function took(seconds) {
    if (seconds === null || seconds === undefined) return "";
    const s = Math.round(seconds);
    if (s < 60) return ja() ? `${s}秒` : `${s} s`;
    const m = Math.floor(s / 60), rest = s % 60;
    if (m < 60) return ja() ? `${m}分${rest ? `${rest}秒` : ""}` : `${m} min${rest ? ` ${rest} s` : ""}`;
    return ja() ? `${Math.floor(m / 60)}時間${m % 60}分` : `${Math.floor(m / 60)} h ${m % 60} min`;
  }
  const threadTitle = (id) => { const item = id && state.byId.get(id); return item ? item.title || item.thread_name || "" : ""; };
  // An agent books its own follow-ups under a machine name; say what they continue instead.
  function nameOf(row) {
    if (row.source === "routine") return L().routine[row.schedule ? row.schedule.slice(8) : row.id] || row.name;
    if (!/^wakeup-thread-\d+$/.test(row.name)) return row.name;
    return L().continues(threadTitle(row.item_id) || L().conversation);
  }
  const reason = (run) => (commands.is(run) ? commands.said(run.error) : run.error) || (run.status === "interrupted" ? L().interrupted : run.status === "pending" ? L().pending : "");

  // -- loading ---------------------------------------------------------------------------------
  const query = (before) => {
    const q = new URLSearchParams({ limit: "20" });
    if (failed) q.set("status", "failed");
    if (kind) q.set("source", kind);
    if (only) q.set("schedule", only);
    if (before) q.set("before", String(before));
    return `/schedules/runs?${q}`;
  };
  async function load() {
    const mine = ++asked;
    clearTimeout(timer);
    try {
      const [list, answer] = await Promise.all([api("/schedules"), api(query())]);
      if (mine !== asked) return;
      data = list; error = "";
      const found = { runs: answer.runs || [], next: answer.next ?? null };
      // Older results a person asked for stay below the refreshed first part.
      const known = new Set(found.runs.map(id));
      const older = found.next === null ? [] : runs.filter((run) => !known.has(id(run)) && run.started_at < found.runs.at(-1).started_at);
      if (!older.length) next = found.next;
      runs = [...found.runs, ...older];
      count(list.attention);
    } catch (err) {
      if (mine !== asked) return;
      error = err.message || "error";
    }
    paint();
    schedule();
  }
  const id = (run) => `${run.schedule}#${run.ref}`;
  function schedule() {
    clearTimeout(timer);
    if (!active()) return;
    const working = data?.schedules?.some((row) => row.running || row.waiting);
    timer = setTimeout(() => document.hidden ? schedule() : load(), working ? BUSY_MS : IDLE_MS);
  }
  async function more() {
    const mine = asked;
    try {
      const found = await api(query(next));
      if (mine !== asked) return more();
      runs = [...runs, ...found.runs]; next = found.next;
      paint();
    } catch (err) { toast(err.message); }
  }
  function count(n) {
    const now = Number(n) || 0;
    if (now === attention) return;
    attention = now;
    renderNav();
  }
  // The menu shows failures on every screen, so somebody who never opens this one hears of them.
  async function badge() {
    clearTimeout(badgeTimer);
    if (!document.hidden && !active()) {
      try { count((await api("/schedules/summary"))?.attention); } catch { /* signed out or offline: the next one */ }
    }
    badgeTimer = setTimeout(badge, BADGE_MS);
  }

  async function act(key, path, options, done) {
    if (busy.has(key)) return;
    busy.add(key); paint();
    try { await api(path, options); if (done) toast(done); }
    catch (err) { toast(err.message === NOT_USABLE ? L().refused : commands.said(err.message)); }
    busy.delete(key);
    await load();
  }
  function runNow(key) {
    const [source, ident] = split(key);
    if (source === "command") return act(key, commands.path(ident, "run"), { method: "POST", body: {} }, commands.words().asked);
    const path = source === "task" ? `/schedules/${ident}/run` : `/automation/routines/${encodeURIComponent(ident)}/run`;
    return act(key, path, { method: "POST", body: {} }, L().started);
  }
  function enable(row, on) {
    if (commands.is(row)) return act(row.key, commands.path(row.id), { method: "PATCH", body: { enabled: on } });
    if (row.source === "task") return act(row.key, `/schedules/${row.id}`, { method: "PATCH", body: { enabled: on } });
    return act(row.key, `/automation/routines/${encodeURIComponent(row.id)}`, { method: "PUT", body: { enabled: on } });
  }
  function stop(row) {
    const t = commands.words();
    if (confirm(t.sure(nameOf(row)))) act(row.key, commands.path(row.id, "stop"), { method: "POST", body: {} }, t.stopping);
  }
  const split = (key) => [key.slice(0, key.indexOf(":")), key.slice(key.indexOf(":") + 1)];
  const toResults = () => $("sch-h-results").scrollIntoView({ block: "start" });
  function filter(change) {
    ({ only, kind, failed } = { only, kind, failed, ...change });
    runs = []; next = null;
    load();
  }

  // -- drawing ---------------------------------------------------------------------------------
  // data-k names a control across redraws, so a refresh never takes the keyboard focus away.
  // For the same reason one that must wait is aria-disabled: a disabled one drops the focus.
  const button = (k, text, onclick, { wait = false, ...attrs } = {}) => h("button", { type: "button", class: "btn", "data-k": k, text,
    "aria-disabled": wait ? "true" : null, onclick: (e) => wait ? undefined : onclick(e), ...attrs });
  const statusChip = (status) => h("span", { class: `sch-status s-${status}` },
    h("span", { "aria-hidden": "true", text: `${ICON[status] || "❔"} ` }), L().s[status] || L().s.unknown);
  const openButton = (k, run) => run?.item_id
    ? button(k, L().open, () => openItem(run.item_id), { "aria-label": `${L().open}: ${nameOf(run)}` }) : null;
  // A job's latest result does not say whether its log is still there; the log itself does.
  const logButton = (k, run) => !run || !commands.is(run) || run.status === "skipped" ? null
    : button(k, commands.words().log, () => commands.openLog(run, nameOf(run), { statusChip, stamp }, () =>
      [...runs, ...(data?.schedules || []).map((row) => row.last_run)].findLast((one) => one && id(one) === id(run))), { "aria-label": `${commands.words().log}: ${nameOf(run)}` });
  const refOf = (rows, key) => rows.find((row) => row.key === key);

  function attentionPart(rows) {
    const bad = rows.filter((row) => row.attention);
    if (!bad.length) return null;
    // After an outage hundreds of private jobs can fail at once. The rest of the screen stays in reach.
    const few = !allBad && bad.length > BAD_SHOWN && rows.some(commands.is);
    const shown = few ? bad.toSorted((a, b) => new Date(b.last_run.started_at) - new Date(a.last_run.started_at)).slice(0, BAD_SHOWN) : bad;
    return h("section", { class: "sch-part sch-attention", "aria-labelledby": "sch-h-attention" },
      h("h2", { id: "sch-h-attention", text: `⚠️ ${L().attention(bad.length)}` }),
      h("ul", { class: "sch-list" }, shown.map((row) => h("li", { class: "sch-row" },
        h("div", { class: "sch-main" }, h("strong", { text: nameOf(row) }),
          h("div", { class: "sch-line" }, statusChip(row.last_run.status), " ", stamp(row.last_run.started_at)),
          reason(row.last_run) ? h("p", { class: "sch-error", text: reason(row.last_run) }) : null),
        h("div", { class: "sch-actions" }, openButton(`a-open-${row.key}`, row.last_run), logButton(`a-log-${row.key}`, row.last_run),
          row.source === "job" ? null
            : button(`a-run-${row.key}`, L().again, () => runNow(row.key), { wait: row.running || row.waiting || busy.has(row.key) }),
          button(`a-ok-${row.key}`, L().checked, () => act(row.key, "/schedules/ack",
            { method: "POST", body: { schedule: row.key, ref: row.last_run.ref } })))))),
      few ? button("a-rest", L().rest(bad.length - shown.length), () => { allBad = true; paint(); }) : null);
  }

  const BAD_SHOWN = 5, NEXT_SHOWN = 3, OFTEN_MS = 2 * 60 * 60 * 1000;
  // A job that checks something every five minutes is always the next one: it would hide the rest.
  const often = (row) => Boolean(row.last_run_at) && new Date(row.next_run_at) - new Date(row.last_run_at) <= OFTEN_MS;
  const isDue = (row) => row.state === "active" && Boolean(row.next_run_at);

  function nextPart(rows) {
    const byTime = (a, b) => new Date(a.next_run_at) - new Date(b.next_run_at);
    const due = rows.filter(isDue).sort((a, b) => often(a) - often(b) || byTime(a, b)).slice(0, NEXT_SHOWN).sort(byTime);
    return h("section", { class: "sch-part", "aria-labelledby": "sch-h-next" }, h("h2", { id: "sch-h-next", text: L().next }),
      due.length ? h("ol", { class: "sch-next" }, due.map((row) => h("li", {}, stamp(row.next_run_at), h("span", { text: nameOf(row) }))))
        : h("p", { class: "dim", text: L().nothing_next }));
  }

  function lastLine(row) {
    const run = row.last_run;
    if (!run) return h("span", { class: "dim" }, row.last_run_at ? [`${L().last} `, stamp(row.last_run_at), ` · ${L().s.unknown}`]
      : row.source === "job" ? L().unknown_last : L().never);
    return h("span", {}, `${L().last} `, statusChip(run.status), " ", stamp(run.started_at));
  }
  // What a job that needs Ebi Workspace is waiting for. An offer, never a warning: without the
  // product nothing is wrong.
  function providerLines(row) {
    const f = L().filing, { state: found, reason: why, version } = row.provider, on = row.state === "active";
    const { url } = window.ConsoleWorkspace.intro(), windows = why === "platform";
    const line = (...text) => h("p", { class: "sch-about dim", text: text.filter(Boolean).join(ja() ? "" : " ") });
    if (found === "ready") return on || row.id === "workspace-delivery" ? [] : [line(f.ready(version))];
    if (found === "missing") return [line(on && f.on, f.missing, windows ? f.windows : f.since),
      h("p", { class: "sch-about" }, h("a", { href: url, target: "_blank", rel: "noopener noreferrer", "data-k": `about-${row.key}`, text: f.details }))];
    if (found === "outdated") return [line(on && f.on, f.outdated(version), windows ? f.windows : f.update)];
    return [line(on && f.on, found === "external" ? f.external : f[why] || f.unknown)];
  }
  function standardAbout(row) {
    const about = L().about[row.provider ? "filing" : row.id];
    return [about ? h("p", { class: "sch-about", text: about }) : null, ...(row.provider ? providerLines(row) : []),
      row.provider && typeof row.provider.contexts === "boolean" && (usable(row) || row.state === "active") ? contextsChoice(row) : null];
  }
  // aria-disabled like the buttons: a disabled box would drop the keyboard focus.
  function contextsChoice(row) {
    const f = L().filing, on = row.provider.contexts, wait = busy.has(row.key), hint = `sch-hint-${row.id}`;
    return h("div", { class: "sch-choice" }, h("label", {}, h("input", { type: "checkbox", checked: on, "data-k": `ctx-${row.key}`, "aria-describedby": hint, "aria-disabled": wait ? "true" : null,
      onclick: (e) => { e.preventDefault(); if (!wait) act(row.key, "/schedules/note-filing", { method: "PUT", body: { contexts: !on } }, L().saved); } }), f.contexts),
    h("p", { id: hint, class: "sch-about dim", text: f.contexts_about }));
  }
  // A job that cannot run here has no switch, unless it is on and can be switched off.
  const usable = (row) => !row.provider || row.provider.state === "ready";

  function scheduleRow(row) {
    const t = L(), task = row.source === "task", command = commands.is(row), c = commands.words(), name = nameOf(row), off = busy.has(row.key);
    const labelled = (text) => ({ "aria-label": `${text}: ${name}`, wait: off });
    const dueText = row.running ? `⚙️ ${t.running}` : row.waiting ? `⏳ ${c.waiting}` : row.state === "paused" ? `⏸ ${t.paused}`
      : row.next_run_at ? t.next_at(when(row.next_run_at)) : row.state !== "active" ? "" : !command ? t.unknown_next : row.schedules?.length ? c.no_next : "";
    const over = row.state === "finished";
    const can = usable(row), offer = Boolean(row.provider) && row.state !== "active";
    const actions = row.source === "job" || (!can && offer) ? [] : [
      command && row.running ? button(`stop-${row.key}`, c.stop, () => stop(row), labelled(c.stop))
        : !can || (offer && !row.last_run) || (command && !commands.ready(data.command_engine)) ? null : button(`run-${row.key}`, t.run, () => runNow(row.key), { ...labelled(t.run), wait: off || row.running || row.waiting }),
      over ? null : row.state === "active" ? button(`off-${row.key}`, command ? c.pause : t.pause, () => enable(row, false), labelled(command ? c.pause : t.pause))
        : button(`on-${row.key}`, offer ? t.enable : t.resume, () => row.once && row.rule.at && new Date(row.rule.at) <= new Date() ? edit(row) : enable(row, true), labelled(offer ? t.enable : t.resume)),
      task ? button(`edit-${row.key}`, over ? t.new_date : t.edit, () => edit(row), labelled(over ? t.new_date : t.edit)) : null];
    return h("li", { class: `sch-row${row.state === "active" ? "" : " off"}` },
      h("div", { class: "sch-main" }, h("strong", { text: name }), ...(row.standard ? standardAbout(row) : []),
        !can && offer && !row.last_run ? null : h("div", { class: "sch-line" }, h("span", { text: command ? commands.timing(row, rule) : rule(row.rule) }), dueText ? h("span", { class: row.running || row.waiting ? "sch-live" : "", text: dueText }) : null),
        !can && offer && !row.last_run ? null : h("div", { class: "sch-line" }, lastLine(row), command && commands.skippedAt(row) ? h("span", { class: "dim" }, `⏭️ ${c.skipped_at} `, stamp(row.skipped_at)) : null, task && row.item_id && !/^wakeup-/.test(row.name) ? h("span", { class: "dim", text: t.continues(threadTitle(row.item_id) || t.conversation) }) : null)),
      h("div", { class: "sch-actions" }, ...actions, logButton(`log-${row.key}`, row.last_run),
        row.last_run ? button(`hist-${row.key}`, t.history, () => { filter({ only: row.key, kind: "", failed: false }); toResults(); }, labelled(t.history)) : null));
  }
  function fold(key, summary, content, open) {
    const box = h("details", { class: "sch-group", open: folds.has(key) ? folds.get(key) : open }, h("summary", { "data-k": `fold-${key}` }, summary), content);
    box.addEventListener("toggle", () => folds.set(key, box.open));
    return box;
  }
  const group = (key, title, rows, open) => rows.length
    ? fold(key, h("h3", { text: title }), h("ul", { class: "sch-list" }, rows.map(scheduleRow)), open) : null;
  function schedulesPart(rows) {
    const t = L(), of = (source, test = () => true) => rows.filter((row) => row.source === source && test(row));
    const repeating = of("task", (row) => !row.once), once = of("task", (row) => row.once && row.state !== "finished");
    const over = of("task", (row) => row.state === "finished"), standard = of("routine", (row) => row.standard), routines = of("routine", (row) => !row.standard), jobs = of("job");
    return h("section", { class: "sch-part sch-schedules", "aria-label": t.title },
      group("repeating", `${t.repeating} (${repeating.length})`, repeating, true),
      group("once", `${t.once} (${once.length})`, once, once.length <= FOLD_OVER),
      commands.part(of("command"), data.command_engine, { row: scheduleRow, fold }),
      group("jobs", `${t.jobs} (${jobs.length})`, jobs, jobs.length <= FOLD_OVER),
      group("standard", `${t.standard} (${standard.length})`, standard, true),
      group("routines", `${t.routines} (${routines.length})`, routines, routines.some((row) => row.state === "active" || row.last_run)),
      group("finished", t.finished(data.finished_total), over, false));
  }

  function resultRow(run) {
    const t = L(), why = reason(run), said = run.summary && !BAD.has(run.status) ? run.summary : "";
    return h("li", { class: "sch-row" }, h("div", { class: "sch-main" },
      h("div", { class: "sch-line" }, statusChip(run.status), h("strong", { text: nameOf(run) })),
      h("div", { class: "sch-line dim" }, stamp(run.started_at),
        run.duration_seconds === null || run.duration_seconds === undefined ? null : h("span", { text: t.took(took(run.duration_seconds)) }),
        run.trigger === "manual" ? h("span", { text: t.manual }) : run.trigger === "startup" ? h("span", { text: t.startup }) : null, run.attempt > 1 ? h("span", { text: t.attempt(run.attempt) }) : null),
      why ? h("p", { class: BAD.has(run.status) ? "sch-error" : "sch-said", text: why }) : said ? h("p", { class: "sch-said", text: said }) : null),
    h("div", { class: "sch-actions" }, openButton(`r-open-${id(run)}`, run), run.has_log ? logButton(`r-log-${id(run)}`, run) : null));
  }
  function resultsPart(rows) {
    const t = L(), chip = (k, text, on, change) => h("button", { type: "button", class: `chip${on ? " on" : ""}`, "data-k": k,
      "aria-pressed": on ? "true" : "false", text, onclick: () => filter(change) });
    const chosen = only && refOf(rows, only);
    // Frequent external jobs bury the AI's answers. Without such jobs there is nothing to tell apart.
    const kindChip = (k, text, source) => chip(k, text, kind === source, { kind: kind === source ? "" : source, only: "" });
    const has = (source) => rows.some((row) => row.source === source);
    const kinds = has("job") || has("command") ? [kindChip("f-ai", t.only_ai, "task"), has("command") ? kindChip("f-commands", t.only_commands, "command") : null,
      has("job") ? kindChip("f-jobs", t.only_jobs, "job") : null] : [];
    return h("section", { class: "sch-part sch-results", "aria-labelledby": "sch-h-results" }, h("h2", { id: "sch-h-results", text: t.results }),
      h("div", { class: "sch-filter" }, chip("f-all", t.all, !failed && !kind, { failed: false, kind: "" }), ...kinds,
        chip("f-bad", t.only_failed, failed, { failed: !failed }),
        only ? h("span", { class: "sch-only" }, t.only_one(chosen ? nameOf(chosen) : only), " ",
          button("f-one", t.show_all, () => filter({ only: "" }))) : null),
      runs.length ? h("ul", { class: "sch-list" }, runs.map(resultRow)) : h("p", { class: "dim", text: failed ? t.no_failures : t.no_results }),
      next !== null && runs.length ? button("more", t.more, more) : null);
  }

  function welcome() {
    const form = window.ConsoleScheduleForm;
    return h("section", { class: "sch-part sch-welcome", "aria-labelledby": "sch-h-welcome" }, h("h2", { id: "sch-h-welcome", text: L().welcome }),
      h("p", { text: L().lead }), h("div", { class: "sch-templates" }, form.templates().map((one, n) =>
        h("button", { type: "button", class: "sch-template", "data-k": `t-${n}`, onclick: () => create(one) },
          h("strong", { text: one.label }), h("span", { class: "dim", text: rule(one.rule) }), h("span", { text: one.about })))));
  }

  function content() {
    const t = L();
    if (!data) return [error ? h("p", {}, t.failed_load, " ", error, " ", button("retry", t.retry, load)) : h("p", { class: "dim", role: "status", text: t.loading })];
    const rows = data.schedules || [];
    const elsewhere = data.zone && -new Date().getTimezoneOffset() !== data.zone.offset_minutes;
    const none = !rows.some((row) => row.source === "task");
    return [
      h("div", { class: "sch-top" }, data.available ? button("create", t.create, () => create(), { class: "btn primary" }) : null,
        runs.length ? button("down", t.down, toResults, { class: "btn sch-down" }) : null),
      error ? h("p", { class: "sch-problem" }, t.failed_load, " ", error) : null,
      data.available ? null : h("p", { class: "sch-problem", text: t.unavailable }),
      ...commands.notices(data.command_engine, { stamp, fold }),
      ...commands.others(data.problems || [], data.command_engine).map((text) => h("p", { class: "sch-problem", text: t.problems[text] || text })),
      elsewhere ? h("p", { class: "dim", text: t.zone(data.zone.name) }) : null,
      attentionPart(rows),
      none && data.available ? welcome() : null,
      h("p", { class: "sch-needs dim" }, t.needs, " ", h("a", { href: ALWAYS_ON, target: "_blank", rel: "noopener noreferrer", "data-k": "always-on", text: t.keep })),
      h("div", { class: "sch-columns" }, h("div", {}, none && !rows.some((row) => ["job", "command"].includes(row.source) && isDue(row)) ? null : nextPart(rows), schedulesPart(rows)), resultsPart(rows)),
      window.ConsoleAutomation ? button("ai", t.ai, (e) => { e.stopPropagation(); window.ConsoleAutomation.show(); }, { class: "btn nav-automation" }) : null,
    ].filter(Boolean);
  }

  function paint() {
    const on = active();
    if (!on) {
      if (box && !box.hidden) { box.hidden = true; clearTimeout(timer); }
      return;
    }
    if (!box) {
      box = h("div", { id: "page-schedules", class: "page-schedules", hidden: true });
      $("page-board").after(box);
    }
    if (box.hidden) { box.hidden = false; drawn = ""; load(); }
    // Minutes pass without news: "tomorrow" becomes "today" on the next refresh.
    const titles = (data?.schedules || []).map((row) => threadTitle(row.item_id));
    const sig = JSON.stringify([data && { ...data, now: 0 }, error, runs, next, only, kind, failed, allBad, [...busy], titles, document.documentElement.lang, new Date().toDateString()]);
    if (sig === drawn) return;
    drawn = sig;
    const focused = box.contains(document.activeElement) && document.activeElement.dataset.k;
    const top = box.scrollTop;
    box.replaceChildren(...content());
    box.scrollTop = top;
    if (focused) (box.querySelector(`[data-k="${CSS.escape(focused)}"]`) || box.querySelector("[data-k]"))?.focus({ preventScroll: true });
  }

  // -- the form --------------------------------------------------------------------------------
  const settings = () => ({ backends: data?.backends || [], can_anonymize: Boolean(data?.can_anonymize), when, rule });
  async function ready() {
    if (data) return true;
    try { data = await api("/schedules"); } catch (err) { toast(err.message); return false; }
    return true;
  }
  const saved = async (text) => { toast(text); if (active()) await load(); else setView(VIEW); };
  function create(start) { window.ConsoleScheduleForm.open({ ...settings(), start, onDone: () => saved(L().saved) }); }
  function edit(row) { window.ConsoleScheduleForm.open({ ...settings(), row, onDone: (gone) => saved(gone ? L().removed : L().saved) }); }

  // The scheduler titles a run's conversation "🔄 [Scheduled] <name>" (cogs/scheduler.py), and other
  // markers may come before it. A schedule named after such a title would carry the mark twice.
  const plainName = (title) => title.replace(/^(?:[^\p{L}\p{N}[\]]*\[Scheduled\]\s*)+/u, "") || title;

  // A conversation that went well is the best first draft: its title and its first request.
  function threadButton(item) {
    if (!item.thread_id) return null;
    return h("button", { type: "button", class: "btn make-schedule", text: L().make, onclick: async () => {
      if (!await ready()) return;
      if (!data.available) { toast(L().unavailable); return; }
      const said = state.messagesFor === item.id ? state.messages.find((m) => (m.kind || (m.is_bot ? "agent" : "human")) === "human") : null;
      create({ name: plainName(item.title || item.thread_name || ""), prompt: said?.content || "", rule: { type: "daily", time: "09:00" }, item: item.id });
    } });
  }

  function nav() {
    return h("button", { class: "nav-schedules" + (active() ? " active" : ""), type: "button", "aria-current": active() ? "page" : null,
      onclick: () => setView(VIEW) }, h("span", { iconText: L().title }),
    h("span", { class: "count" + (attention ? " hot" : ""), text: attention || "", "aria-label": attention ? L().attention(attention) : null }));
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden && active()) load(); });
  setTimeout(badge, 1500);

  return { VIEW, active, nav, paint, title: () => active() ? L().title : "", threadButton, load };
})();
