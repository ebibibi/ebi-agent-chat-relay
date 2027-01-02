// The operator's private jobs on 🗓 Schedules (#2853, ADR-0061): the groups they are listed in, what
// runs them, what is wrong with their files, and the log of a run. What a job runs, and when, comes
// only from files on the machine. So nothing here takes or sends a command, a path or a schedule:
// every request names a job by its ID. schedules.js draws the rows and owns the state.
"use strict";

window.ConsoleScheduleCommands = (() => {
  const GUIDE = "https://github.com/ebibibi/ebi-agent-chat-relay/blob/main/docs/private-jobs.md";
  const FOLD_OVER = 8, FILES_OVER = 3, LIVE_MS = 4_000;
  const ja = () => document.documentElement.lang === "ja";
  const JA = {
    title: (n) => `専用ジョブ（自分のコマンド・${n}件）`, guide: "追加・変更のしかた", loose: "グループなし",
    failed: (n) => `前回失敗 ${n}`, running: (n) => `実行中 ${n}`, paused: (n) => `一時停止 ${n}`,
    by_console: "Consoleが動かしています。Consoleを再起動すると、実行中のジョブは中断します。",
    by_process: "Consoleとは別のプロセス（ccdb jobs serve）が動かしています。Consoleを再起動しても、ジョブは止まりません。",
    stopping_engine: "いま終了の準備中です。実行中のジョブが終わるのを待ち、新しいジョブは始めません。",
    skipped_at: "見送り", pause: "一時停止", stop: "実行を止める", log: "ログを見る", waiting: "順番待ち", by_hand: "手で動かすときだけ", no_next: "これから動く予定はありません",
    sure: (name) => `「${name}」の実行を止めますか？\nこのジョブが始めた処理も、すべて終わらせます。`, stopping: "止めています", asked: "実行を頼みました",
    stopped: "専用ジョブは、いま動いていません", seen: "最後に確認できたのは", nobody: "動かす処理が見つかりません。",
    files: (n) => `専用ジョブの定義ファイルに問題があります（${n}件）`, kept: "直すまで、最後に正しかった内容で動きます。", not_kept: "このファイルのジョブは動いていません。",
    check: "直したあと、ccdb jobs check で確かめられます。",
    close: "閉じる", refresh: "更新", loading: "読み込み中…", empty: "まだ何も出力していません。", cut: "長いため、終わりの部分だけを表示しています。", output: "出力",
  };
  const EN = {
    title: (n) => `Private jobs (your own commands, ${n})`, guide: "How to add or change one", loose: "No group",
    failed: (n) => `${n} failed last time`, running: (n) => `${n} running`, paused: (n) => `${n} paused`,
    by_console: "The Console runs them. Restarting it interrupts a job in progress.",
    by_process: "A process of its own (ccdb jobs serve) runs them. Restarting the Console does not stop a job.",
    stopping_engine: "It is about to end: it waits for the jobs in progress and starts no new one.",
    skipped_at: "Skipped", pause: "Pause", stop: "Stop this run", log: "Show log", waiting: "Waiting its turn", by_hand: "Only when you run it", no_next: "No run planned",
    sure: (name) => `Stop “${name}”?\nEverything this run started ends too.`, stopping: "Stopping", asked: "Asked to run",
    stopped: "The private jobs are not running at the moment", seen: "Last seen", nobody: "Nothing that runs them was found.",
    files: (n) => n === 1 ? "A file of the private jobs needs a correction" : `${n} files of the private jobs need a correction`, kept: "Until then, its last valid version stays in force.", not_kept: "The jobs of this file do not run.",
    check: "After a correction, ccdb jobs check tells you whether it is right.",
    close: "Close", refresh: "Refresh", loading: "Loading…", empty: "No output yet.", cut: "This is long: only the end is shown.", output: "Output",
  };
  const L = () => ja() ? JA : EN;

  // What the relay says in English (jobs/host.py, jobs/engine.py, jobs/process.py, job_routes.py).
  // A sentence that is not here is shown as it came.
  const SAID = [
    [/^It is already running or waiting to run\.$/, () => "すでに実行中か、順番待ちです。"],
    [/^It is not running\.$/, () => "いまは実行していません。"],
    [/^This job no longer exists\.$/, () => "このジョブは、もうありません。"],
    [/^This result no longer exists\.$/, () => "この結果は、もう残っていません。"],
    [/^The log of this run is gone\.$/, () => "この実行のログは、もう残っていません。"],
    [/^Nothing runs the private jobs at the moment/, () => "専用ジョブを動かす処理が止まっているため、始められません。"],
    [/^ccdb jobs serve has not run yet\.$/, () => "ccdb jobs serve が、まだ一度も動いていません。"],
    [/^ccdb jobs serve is not running/, () => "ccdb jobs serve が止まっているため、専用ジョブは始まりません。もう一度起動するか、CCDB_JOBS_HOST=console を設定してConsoleを再起動してください。"],
    [/^(The Console|ccdb jobs serve) \(process (\d+)\) runs the private jobs\./, (m) => `${m[1] === "The Console" ? "別のConsole" : m[1]}（プロセス ${m[2]}）が担当しています。`],
    [/^Another process runs the private jobs\.$/, () => "別のプロセスが担当しています。"],
    [/^The private jobs could not be started\./, () => "専用ジョブを始められませんでした。原因はリレーのログにあります。"],
    [/^The folder of the private jobs is missing\./, () => "専用ジョブのフォルダーがありません。どのジョブも動きません。"],
    [/^Not run: more than (\d+) minutes late\.$/, (m) => `予定より${m[1]}分を超えて遅れたため、動かしませんでした。`],
    [/^Not run: its last day is over\.$/, () => "最後の日を過ぎていたため、動かしませんでした。"],
    [/^Not tried again: too late\.$/, () => "遅くなりすぎたため、再試行しませんでした。"],
    [/^Exit code (-?\d+)\.$/, (m) => `終了コード ${m[1]} で終わりました。`],
    [/^Ended by signal (\d+)\.$/, (m) => `シグナル ${m[1]} で終わりました。`],
    [/^Stopped after ([\d.e+]+) seconds \(time limit\)\.$/, (m) => `制限時間（${m[1]}秒）を超えたため、止めました。`],
    [/^The engine stopped while this was running\.$/, () => "実行の途中で、ジョブを動かす処理が止まりました。"],
    [/^The engine ended without seeing how this run ended\.$/, () => "ジョブを動かす処理が途中で終わり、この実行の結末は分かりません。"],
  ];
  function said(text) {
    if (!ja() || !text) return text || "";
    for (const [pattern, words] of SAID) { const found = pattern.exec(text); if (found) return words(found); }
    return text;
  }

  // -- when it runs ----------------------------------------------------------------------------
  // jobs/timing.py describes a schedule in one English line of this form.
  const DAY = "(?:mon|tue|wed|thu|fri|sat|sun|\\d+(?:st|nd|rd|th)|last day)";
  const LATE = ", skipped when more than (\\d+) min late";
  const LINE = new RegExp(`^(?:(\\d\\d:\\d\\d)|every (\\d+) min|when the engine starts)(?: on (${DAY}(?:, ${DAY})*))?(?:, at least (\\d+) days after a success)?` +
    `(?:, from ([\\d-]+))?(?:, until ([\\d-]+))?(?:, up to (\\d+) min later)?(?:${LATE})?(, and when the engine starts)?$`);
  const DAYS = { mon: "月曜", tue: "火曜", wed: "水曜", thu: "木曜", fri: "金曜", sat: "土曜", sun: "日曜", "last day": "月末" };
  function line(text) {
    const found = ja() && LINE.exec(text);
    if (!found) return text;
    const [, time, minutes, days, apart, from, until, jitter, late, startup] = found;
    const on = days ? days.split(", ").map((day) => DAYS[day] || `${parseInt(day, 10)}日`).join("・") : "";
    const main = time ? `${on || "毎日"} ${time}` : minutes ? `${on ? `${on}の` : ""}${minutes}分ごと` : "動かす処理の起動時";
    const more = [apart && `成功から${apart}日以上あける`, from && `${from}から`, until && `${until}まで`, jitter && `最大${jitter}分遅らせる`, late && `${late}分を超えて遅れたら見送る`, startup && "起動時にも動かす"].filter(Boolean);
    return more.length ? `${main}（${more.join("、")}）` : main;
  }
  /** The schedule in words; *rule* says a simple one the way the rest of the screen does. */
  function timing(row, rule) {
    if (!row.schedules?.length) return L().by_hand;
    return row.rule?.type === "external" ? row.schedules.map(line).join(" / ") : rule(row.rule);
  }

  // -- requests --------------------------------------------------------------------------------
  /** Whether a job can be started now. An engine that is about to end starts nothing. */
  const ready = (engine) => engine?.state === "running" && !engine.stopping;
  /** A time that passed without a run, unless a later run made it old news. */
  const skippedAt = (row) => row.skipped_at && (!row.last_run_at || new Date(row.skipped_at) > new Date(row.last_run_at)) ? row.skipped_at : null;
  const is = (row) => row.source === "command";
  const path = (ident, action = "") => `/schedules/commands/${encodeURIComponent(ident)}${action && `/${action}`}`;

  // -- what is wrong ---------------------------------------------------------------------------
  /** The relay repeats the engine's news as sentences among *problems*; they are shown better here. */
  function others(problems, engine) {
    if (!engine) return problems;
    const told = new Set([engine.reason, ...engine.problems.map((one) => {
      const text = one.file ? `${one.file}: ${one.message}` : one.message;
      return one.kept ? `${text} (The last valid version stays in force.)` : text;
    })]);
    return problems.filter((text) => !told.has(text));
  }
  function notices(engine, ui) {
    if (!engine) return [];
    const t = L(), found = [];
    if (engine.state === "stopped" || engine.reason) found.push(h("div", { class: "sch-problem sch-engine" }, h("strong", { text: t.stopped }),
      h("p", { class: "sch-about" }, said(engine.reason) || t.nobody, engine.last_seen_at ? [` ${t.seen} `, ui.stamp(engine.last_seen_at)] : null)));
    if (engine.problems.length) {
      const list = h("ul", { class: "sch-files" }, engine.problems.map((one) => h("li", {},
        one.file ? h("code", { text: one.file }) : null, " ", h("span", { text: said(one.message) }),
        one.kept || one.file ? h("div", { class: "dim", text: one.kept ? t.kept : t.not_kept }) : null)));
      const title = t.files(engine.problems.length);
      found.push(h("div", { class: "sch-problem sch-engine" }, engine.problems.length > FILES_OVER
        ? ui.fold("command-files", h("strong", { text: title }), list, false) : [h("strong", { text: title }), list],
      h("p", { class: "sch-about dim", text: t.check })));
    }
    return found;
  }

  // -- the list --------------------------------------------------------------------------------
  const BAD = new Set(["failed", "interrupted", "timeout"]);
  const failed = (row) => BAD.has(row.last_run?.status);
  function grouped(rows) {
    const groups = new Map();
    for (const row of rows) groups.set(row.group || "", [...(groups.get(row.group || "") || []), row]);
    const byName = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true });
    return [...groups].sort(([a], [b]) => !a - !b || a.localeCompare(b, undefined, { numeric: true }))
      .map(([name, found]) => [name, found.sort((a, b) => failed(b) - failed(a) || byName(a, b))]);
  }
  function part(rows, engine, ui) {
    if (!rows.length) return null;
    const t = L(), groups = grouped(rows);
    const mark = (name, icon, n) => n ? h("span", { class: `sch-mark ${name}` }, h("span", { "aria-hidden": "true", text: `${icon} ` }), t[name](n)) : null;
    const count = (test, found) => found.filter(test).length;
    const host = engine?.state === "running" ? engine.host === "process" ? t.by_process : t.by_console : "";
    return h("section", { class: "sch-commands", "aria-labelledby": "sch-h-commands" },
      h("h3", { id: "sch-h-commands", text: t.title(rows.length) }),
      h("p", { class: "sch-about dim" }, host, host ? " " : null, h("a", { href: GUIDE, target: "_blank", rel: "noopener noreferrer", "data-k": "command-guide", text: t.guide })),
      engine?.stopping ? h("p", { class: "sch-problem", text: t.stopping_engine }) : null,
      groups.map(([name, found]) => ui.fold(`command:${name}`, [h("h4", { text: `${name || (groups.length > 1 ? t.loose : t.title(found.length))}${name || groups.length > 1 ? ` (${found.length})` : ""}` }),
        mark("failed", "⚠️", count(failed, found)), mark("running", "⚙️", count((row) => row.running, found)), mark("paused", "⏸", count((row) => row.state === "paused", found))],
      h("ul", { class: "sch-list" }, found.map(ui.row)), rows.length <= FOLD_OVER)));
  }

  // -- the log ---------------------------------------------------------------------------------
  // Colour codes are for a terminal. Everything else stays as the command wrote it, and only ever
  // becomes text: a log can hold anything, also something that looks like a page.
  const plain = (text) => text.replace(/\u001b\[[0-9;?]*[ -/]*[@-~]/g, "");
  /** *latest* gives the run as last loaded, so a log that is still growing is followed. */
  function openLog(run, name, ui, latest) {
    const t = L(), opener = document.activeElement?.dataset?.k;
    let timer = 0, shown = null, closed = false, asked = 0;
    const status = h("p", { class: "sch-line", role: "status" }), note = h("p", { class: "dim", hidden: true, text: t.cut });
    const output = h("pre", { class: "sch-log", tabindex: "0", role: "region", "aria-label": `${t.output}: ${name}`, text: t.loading });
    const dialog = h("dialog", { class: "handoff-dialog sch-log-dialog", "aria-labelledby": "sch-h-log" },
      h("button", { type: "button", class: "icon-btn", "aria-label": t.close, text: "✕", onclick: () => dialog.close() }),
      h("h2", { id: "sch-h-log", text: name }), status, note, output,
      h("div", { class: "sf-buttons" }, h("button", { type: "button", class: "btn", text: t.refresh, onclick: () => read() })));
    let state = "";
    function head() {
      const now = latest() || run;
      if (state === now.status) return now;
      state = now.status;
      status.replaceChildren(ui.statusChip(now.status), " ", ui.stamp(now.started_at));
      return now;
    }
    async function read() {
      const mine = ++asked;
      clearTimeout(timer);
      // Asked before the text: output written between the two then only comes again, never goes missing.
      const going = head().status === "running";
      let text;
      try {
        const found = await api(`/schedules/commands/runs/${encodeURIComponent(run.ref)}/log`);
        text = plain(found.text) || t.empty; note.hidden = !found.truncated;
      } catch (err) { text = said(err.message); note.hidden = true; }
      if (closed || mine !== asked) return;
      if (text !== shown) {
        const end = shown === null || output.scrollHeight - output.scrollTop - output.clientHeight < 24;
        output.textContent = shown = text;
        if (end) output.scrollTop = output.scrollHeight;
      }
      if (going) timer = setTimeout(read, LIVE_MS);
    }
    dialog.addEventListener("keydown", (e) => { if (e.key !== "Escape") e.stopPropagation(); });
    dialog.addEventListener("close", () => {
      closed = true; clearTimeout(timer); dialog.remove();
      // The list behind was drawn anew meanwhile: find the same button again.
      if (opener) document.querySelector(`#page-schedules [data-k="${CSS.escape(opener)}"]`)?.focus({ preventScroll: true });
    });
    document.body.append(dialog);
    dialog.showModal();
    output.focus();
    read();
  }

  return { is, ready, skippedAt, path, said, line, timing, others, notices, part, openLog, words: L };
})();
