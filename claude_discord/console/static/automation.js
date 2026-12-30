// Which AI each automation job runs on (ADR-0027). Opened from the nav ("⚙️ Automation"):
// every job the scheduler lists, with "use the default", "follow the master" (the AI you use
// interactively), or a fixed backend with an optional model and effort, plus the AI its last
// run actually got. Saving replaces the whole policy; the server refuses it if any row is
// invalid and names the row. Loaded before app.js, which puts nav() in the nav.
"use strict";

window.ConsoleAutomation = (() => {
  const LABELS = { claude: "Claude", codex: "Codex" };
  const INHERIT = "", MASTER = "master";
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    nav: "⚙️ 自動化", title: "自動化ジョブのAI",
    lead: "外部連携ジョブごとに使うAIを選びます。会話で使う既定AIとは別です。次の実行から効きます（元に戻せます）。",
    unsaved: "まだ保存していません。いまは scheduler 側の控えファイルの設定で動いています。保存するとこちらが正本になります。",
    master: "マスター（会話の既定）", def: "指定のないジョブ", inherit: "既定に従う", follow: "マスターに従う",
    model: "モデル（空＝そのAIの既定）", effort: "effort", last: "前回", never: "まだ記録なし",
    off: "停止中", gone: "scheduler に無い", save: "保存", saved: "保存しました", filter: "絞り込み",
    jobsError: "scheduler のジョブ一覧を読めませんでした。方針に書いてあるジョブだけ表示しています。",
    close: "閉じる", job: "ジョブ", ai: "使うAI",
    direct: "未対応：スクリプトがAIを直接呼んでいるので、この設定はまだ効きません",
  } : {
    nav: "⚙️ Automation", title: "AI for automation jobs",
    lead: "Choose the AI for external jobs, separately from the default you chat with. Applies from the next run (reversible).",
    unsaved: "Not saved yet: jobs currently follow the scheduler's fallback file. Saving makes this the source of truth.",
    master: "Master (your chat default)", def: "Jobs without their own choice", inherit: "Use the default", follow: "Follow the master",
    model: "Model (empty = that AI's default)", effort: "effort", last: "Last run", never: "no run recorded yet",
    off: "disabled", gone: "not in the scheduler", save: "Save", saved: "Saved", filter: "Filter",
    jobsError: "Could not read the scheduler's job list; showing only the jobs named in the policy.",
    close: "Close", job: "Job", ai: "AI",
    direct: "Not applied yet: the job's script calls an AI directly, so this choice has no effect",
  };

  const summary = (ai) => ai ? [LABELS[ai.backend] || ai.backend, ai.model, ai.effort].filter(Boolean).join(" · ") : "";
  const describe = (entry, master) => !entry ? "" :
    entry.mode === MASTER ? `${L().follow} → ${summary(master)}` : summary(entry);
  const when = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleString(undefined,
    { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }); };

  // One "which AI" control: a choice select, then model and effort when a backend is chosen.
  function picker(entry, backends, { allowInherit, onChange }) {
    const choice = h("select", { class: "auto-choice", "aria-label": L().ai });
    const opts = [...(allowInherit ? [[INHERIT, L().inherit]] : []), [MASTER, L().follow],
      ...Object.keys(backends).map((b) => [b, LABELS[b] || b])];
    for (const [v, t] of opts) choice.append(h("option", { value: v, text: t }));
    choice.value = !entry ? INHERIT : entry.mode === MASTER ? MASTER : entry.backend;
    const listId = `auto-models-${Math.random().toString(36).slice(2)}`;
    const model = h("input", { type: "text", class: "auto-model", list: listId, placeholder: L().model,
      size: 16, value: entry && entry.model ? entry.model : "" });
    const models = h("datalist", { id: listId });
    const effort = h("select", { class: "auto-effort", "aria-label": L().effort });
    const sync = () => {
      const b = backends[choice.value];
      model.hidden = effort.hidden = !b;
      if (!b) return;
      models.replaceChildren(...b.models.map((m) => h("option", { value: m })));
      const keep = effort.value || (entry && entry.effort) || "";
      effort.replaceChildren(h("option", { value: "", text: "—" }), ...b.efforts.map((e) => h("option", { value: e, text: e })));
      effort.value = b.efforts.includes(keep) ? keep : "";
    };
    choice.addEventListener("change", () => { sync(); onChange && onChange(); });
    sync();
    const value = () => {
      if (choice.value === INHERIT) return null;
      if (choice.value === MASTER) return { mode: MASTER };
      return { mode: "backend", backend: choice.value, model: model.value.trim() || null, effort: effort.value || null };
    };
    return { el: h("span", { class: "auto-picker" }, choice, model, models, effort), value };
  }

  const words = (en, jp) => ja() ? jp : en;
  const action = (text, onclick) => h("button", { type: "button", class: "btn", text, onclick });
  const statuses = {
    running: ["Running", "実行中"], success: ["Succeeded", "成功"], pending: ["Pending review", "保留・要確認"],
    failed: ["Failed", "失敗"], timeout: ["Timed out", "タイムアウト"], cancelled: ["Cancelled", "キャンセル"],
    interrupted: ["Interrupted", "中断"],
  };
  const status = (key) => statuses[key] ? words(...statuses[key]) : key;
  const stamp = (iso) => iso ? h("time", { datetime: iso,
    text: new Date(iso).toLocaleString(document.documentElement.lang) }) : "—";

  // Refresh only this section. Changing a routine must preserve unsaved AI choices.
  function routines() {
    const path = "/automation/routines";
    const notice = h("div", { role: "status" });
    const alerts = h("div", { class: "auto-warn", role: "status" });
    const list = h("div");
    const refresh = action(words("Refresh", "更新"), () => load());
    const section = h("section", { class: "auto-routines" },
      h("div", { class: "auto-head" }, h("h2", { text: words("Built-in schedules", "内蔵の定期実行") }), refresh),
      h("p", { class: "dim", text: words("Local time · Run once also works while paused and does not enable the schedule.",
        "時刻は端末の現地時間です。停止中も単発実行でき、停止設定は維持されます。") }), notice, alerts, list);
    function row(job, open) {
      const last = job.history[0];
      const state = job.running ? "running" : last?.status;
      const failed = ["failed", "timeout", "interrupted"].includes(state);
      const goalCheck = job.id === "goal-check";
      const hint = state === "pending" && goalCheck
        ? words("Review open work on achieved goals and any mismatches in Goals.",
          "目標画面で達成済みの目標に残る作業や、記録の不一致を確認してください。")
        : state === "pending" && job.id === "workspace-delivery"
        ? words("Check for unsaved edits, conflicts or a paused delivery provider.",
          "未保存の編集、競合、取り込み処理の停止を確認してください。")
        : state === "pending"
        ? words("Review the job output. No automatic retry.", "処理結果を確認してください。保留時の自動再試行はありません。")
        : failed ? words("Check the job logs and any partial results before retrying.",
          "ログと処理済みの内容を確認してから再試行してください。") : "";
      const url = path + "/" + encodeURIComponent(job.id);
      const pause = job.running;
      const toggle = action(pause ? words("Cancel and pause", "中断して停止") :
        job.enabled ? words("Pause", "停止") : words("Enable", "有効にする"), () => {
        if (pause && !confirm(words("Cancel the current run and pause this schedule?", "実行を中断し、定期実行を停止しますか？"))) return;
        load(url, { method: "PUT", body: { enabled: !pause && !job.enabled } });
      });
      const run = action(failed ? words("Retry once", "1回再試行") : words("Run once", "1回実行"),
        () => load(url + "/run", { method: "POST", body: {} }));
      run.disabled = job.running;
      const secs = job.interval_seconds;
      const interval = secs % 3600 === 0 ? secs / 3600 + words(" h", "時間") :
        secs % 60 === 0 ? secs / 60 + words(" min", "分") : secs + words(" s", "秒");
      return h("article", { "data-id": job.id },
        h("strong", { text: goalCheck ? words(job.name, "目標と作業の整合性チェック") :
          job.id === "workspace-delivery" ? words(job.name, "Workspaceの記録取り込み") : job.name }),
        goalCheck ? h("p", { class: "dim", text: words(
          "Checks for open work on achieved goals and inconsistent records. Uses no AI and makes no edits.",
          "達成済みの目標に残った作業と記録の不一致を調べます。AIの起動や記録の変更はありません。") }) : null,
        h("div", { class: "dim", text: [job.id, job.enabled ? words("Enabled", "有効") : words("Paused", "停止中"),
          words("Every " + interval, interval + "ごと")].join(" · ") }),
        h("div", {}, words("Next · ", "次回 · "), stamp(job.enabled && job.next_run_at)),
        h("div", { class: hint ? "auto-warn" : "" }, hint ? "⚠ " : "",
          state ? status(state) : L().never, last ? " · " : "", last ? stamp(last.started_at) : ""),
        hint ? h("p", { text: hint }) : null,
        h("div", { class: "auto-actions" }, toggle, run),
        h("details", { open }, h("summary", { text: words("Run history", "実行履歴") + " (" + job.history.length + ")" }),
          h("p", { class: "dim", text: words("Timeout (s) · ", "制限時間（秒） · ") + job.timeout_seconds +
            words(" / Retries · ", " / 再試行回数 · ") + job.retries }),
          h("ol", {}, job.history.map(r => h("li", {}, status(r.status), words(" · Attempt ", " · 試行 "), r.attempt,
            h("div", { class: "dim" }, stamp(r.started_at), " → ", stamp(r.finished_at)))))));
    }
    async function load(url, options) {
      if (section.inert) return;
      section.inert = true;
      notice.textContent = "…";
      let message = "";
      if (url) {
        try {
          await api(url, options);
          message = words("Request accepted.", "操作を受け付けました。");
        } catch (err) {
          message = err.status === 409 ? words("Already running. Refresh to check progress.", "すでに実行中です。更新で進捗を確認できます。")
            : words("Check the current state before trying again. ", "現在の状態を確認してから再操作してください。") + err.message;
        }
      }
      try {
        const data = await api(path);
        const open = new Set([...list.querySelectorAll("details[open]")].map(d => d.parentElement.dataset.id));
        const jobs = data.routines;
        const issues = jobs.filter(job => !job.running &&
          ["pending", "failed", "timeout", "interrupted"].includes(job.history[0]?.status));
        alerts.textContent = issues.length ? words("⚠ Check these jobs · ", "⚠ 要確認 · ") +
          issues.map(job => job.id).join(", ") : "";
        list.replaceChildren(...jobs.map(job => row(job, open.has(job.id))));
        if (!jobs.length) list.append(words("No routines registered. An administrator can register jobs at startup.",
          "登録済みのジョブはありません。管理者が起動時に登録できます。"));
      } catch {
        alerts.textContent = "";
        list.replaceChildren();
        message += words(" Could not load schedules. Try Refresh.", " 定期実行を取得できません。更新してください。");
      } finally {
        section.inert = false;
        notice.textContent = message;
      }
    }
    load();
    return section;
  }

  function show() {
    const overlay = $("help");
    const policy = h("section", { class: "auto-policy" });
    const card = h("div", { class: "card automation", onclick: e => e.stopPropagation() },
      h("div", { class: "auto-head" }, h("h2", { iconText: L().nav }),
        h("button", { class: "icon-btn", type: "button", "aria-label": L().close, text: "×",
          onclick: () => { overlay.hidden = true; overlay.dataset.mode = ""; } })),
      routines(), policy);
    overlay.dataset.mode = "automation";
    overlay.hidden = false;
    overlay.replaceChildren(card);
    loadPolicy(policy);
  }

  async function loadPolicy(policy) {
    policy.textContent = L().title + " …";
    let data;
    try { data = await api("/automation/jobs"); }
    catch {
      policy.replaceChildren(words("AI settings unavailable. ", "AI設定を取得できません。"),
        action(words("Refresh", "更新"), () => loadPolicy(policy)));
      return;
    }
    const t = L();
    const defaultPicker = picker(data.default || { mode: MASTER }, data.backends, { allowInherit: false });
    const rows = data.jobs.map((job) => {
      const p = picker(job.entry, data.backends, { allowInherit: true });
      const badges = [job.group, job.enabled === false ? t.off : null, job.enabled === null ? t.gone : null,
        ...(job.schedules || [])].filter(Boolean).join(" · ");
      // Every route the scheduler reported is "direct": the policy cannot reach this job yet.
      const direct = Array.isArray(job.ai_routes) && job.ai_routes.length > 0 && job.ai_routes.every((r) => r === "direct");
      // The relay's own record (a spawn with job_id) first; else what the scheduler logged.
      const last = job.last_run ? `${t.last}: ${summary(job.last_run)}${job.last_run.mode === MASTER ? ` (${t.follow})` : ""} · ${when(job.last_run.at)}`
        : job.scheduler_last_ai ? `${t.last}: ${job.scheduler_last_ai}${job.scheduler_last_run_at ? ` · ${when(job.scheduler_last_run_at)}` : ""}`
        : `${t.last}: ${t.never}`;
      const tr = h("tr", { "data-text": `${job.id} ${job.name}`.toLowerCase() },
        h("td", {}, h("div", { text: job.name }), h("div", { class: "dim", text: [job.id, badges].filter(Boolean).join(" · ") })),
        h("td", {}, p.el, h("div", { class: "dim", text: job.entry ? last : `→ ${describe(job.effective, data.master)} · ${last}` }),
          direct ? h("div", { class: "auto-warn", text: `⚠️ ${t.direct}` }) : null));
      return { id: job.id, tr, value: p.value };
    });
    const search = h("input", { type: "search", class: "auto-filter", placeholder: t.filter, oninput: () => {
      const q = search.value.trim().toLowerCase();
      for (const r of rows) r.tr.hidden = Boolean(q) && !r.tr.dataset.text.includes(q);
    } });
    const save = async () => {
      const jobs = {};
      for (const r of rows) { const v = r.value(); if (v) jobs[r.id] = v; }
      try {
        await api("/automation/ai-policy", { method: "PUT", body: { default: defaultPicker.value(), jobs } });
        toast(`✅ ${t.saved}`);
        loadPolicy(policy);
      } catch (err) { toast(err.message); }
    };
    // replaceChildren writes a null as text; h() is what drops it.
    policy.replaceChildren(...[h("h2", { text: t.title }),
      h("p", { class: "dim", text: t.lead }),
      data.configured || !rows.length ? null : h("p", { class: "auto-warn", text: t.unsaved }),
      data.jobs_error ? h("p", { class: "auto-warn", text: t.jobsError }) : null,
      h("p", {}, h("strong", { text: `${t.master}: ` }), summary(data.master)),
      h("div", { class: "auto-default" }, h("strong", { text: `${t.def}: ` }), defaultPicker.el),
      rows.length ? search : null,
      !rows.length && !data.jobs_error ? h("p", { text: words(
        "No external jobs listed. External integration is optional. You can still set a default AI for future jobs.",
        "外部ジョブはありません。外部連携は任意です。今後の外部ジョブ用に既定のAIを設定できます。") }) : null,
      rows.length ? h("div", { class: "auto-scroll" }, h("table", { class: "auto-table" },
        h("thead", {}, h("tr", {}, h("th", { text: t.job }), h("th", { text: t.ai }))),
        h("tbody", {}, rows.map((r) => r.tr)))) : null,
      h("div", { class: "auth-actions" }, h("button", { class: "btn primary", type: "button", text: t.save, onclick: save }))].filter(Boolean));
  }

  function nav() {
    return h("button", { class: "nav-automation", type: "button", text: L().nav,
      onclick: (e) => { e.stopPropagation(); show(); } });
  }

  return { nav, show };
})();
