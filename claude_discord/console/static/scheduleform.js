// The form that makes or changes a schedule (#2751), and the templates it starts from. It speaks
// in "weekdays at 9:00"; the relay turns that into times (schedule_rules.py) and answers with the
// next runs, so what is shown is what will happen. Opened by schedules.js.
"use strict";

window.ConsoleScheduleForm = (() => {
  const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  const ja = () => document.documentElement.lang === "ja";
  const JA = {
    make: "新しい予定", change: "予定を編集", close: "閉じる", from: "ひな形から始める",
    name: "名前", prompt: "AIに頼むこと", prompt_hint: "毎回、新しい会話でこの文だけを読んで動きます。必要なことをすべて書いてください。",
    prompt_same: "同じ会話の続きとして、この文を送ります。", when: "いつ動かすか",
    types: { daily: "毎日", weekdays: "平日", weekly: "曜日を選ぶ", hours: "何時間ごと", once: "1回だけ", interval: "いまのまま" },
    time: "時刻", weekdays: "曜日", hours: "間隔（時間）", at: "日時", days: { mon: "月", tue: "火", wed: "水", thu: "木", fri: "金", sat: "土", sun: "日" },
    preview: (t) => `次の実行: ${t}`, sep: " → ",
    where: "どこで動かすか", fresh: "毎回、新しい会話を開く", same: "いまの会話を続ける",
    more: "くわしい設定", folder: "作業フォルダー（絶対パス。空なら既定）", backend: "使うAI", backend_default: "いつもの設定に従う", model: "モデル（空なら既定）",
    anonymize: "この予定の会話を匿名化する", create: "作成する", try: "作成して、今すぐ1回試す", save: "保存する",
    remove: "削除", sure: "この予定を削除しますか？ これまでの結果と会話は残ります。", discard: "入力した内容を捨てて閉じますか？",
    errors: { "A schedule with this name already exists.": "同じ名前の予定がもうあります。名前を変えてください。",
      "the date and time must be in the future": "これからの日時を選んでください。", "choose at least one weekday": "曜日を1つ以上選んでください。",
      "the folder must be an absolute path": "フォルダーは絶対パスで書いてください。", "This schedule no longer exists.": "この予定はもうありません。" },
  };
  const EN = {
    make: "New schedule", change: "Edit schedule", close: "Close", from: "Start from a template",
    name: "Name", prompt: "What the AI should do", prompt_hint: "Each run is a new conversation that knows only this text. Write everything it needs.",
    prompt_same: "This text is sent as the next message of the same conversation.", when: "When it runs",
    types: { daily: "Every day", weekdays: "Weekdays", weekly: "Chosen days", hours: "Every few hours", once: "Once", interval: "As it is" },
    time: "Time", weekdays: "Days", hours: "Hours between runs", at: "Date and time", days: { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" },
    preview: (t) => `Next runs: ${t}`, sep: " → ",
    where: "Where it runs", fresh: "Open a new conversation each time", same: "Continue this conversation",
    more: "More settings", folder: "Working folder (absolute path; empty for the default)", backend: "AI", backend_default: "Follow the usual setting", model: "Model (empty for the default)",
    anonymize: "Anonymize this schedule's conversations", create: "Create", try: "Create and try it now", save: "Save",
    remove: "Delete", sure: "Delete this schedule? Its results and conversations stay.", discard: "Close and lose what you entered?", errors: {},
  };
  const L = () => ja() ? JA : EN;
  const templates = () => ja() ? [
    { label: "☀️ 朝のニュースまとめ", about: "気になる分野の新しい話題を3つ、出典つきで。", name: "朝のニュースまとめ", rule: { type: "weekdays", time: "08:00" },
      prompt: "AIとITの分野で、この24時間に出た新しい話題を3つ選び、日本語でまとめてください。\n- それぞれ、何が起きたか・なぜ大事かを2〜3文で書く\n- 出典のリンクを付ける\n- 確かめられないことは書かない\n- 新しい話題がなければ「今日は特にありません」と書く" },
    { label: "📋 金曜のふりかえり", about: "フォルダーの変更から、今週進んだことを整理。", name: "今週のふりかえり", rule: { type: "weekly", time: "17:00", weekdays: ["fri"] },
      prompt: "この作業フォルダーで、今週変わったファイルとGitの履歴を調べ、日本語でふりかえりを書いてください。\n- 進んだこと\n- 途中で止まっていること\n- 来週の最初にやるとよいこと（3つまで）\nファイルは変更しないでください。" },
    { label: "🔎 プロジェクトの点検", about: "古い部品や気になる点を報告。変更はしません。", name: "プロジェクトの点検", rule: { type: "weekly", time: "09:00", weekdays: ["mon"] },
      prompt: "この作業フォルダーのプロジェクトを点検し、古くなった依存パッケージ、失敗しているテスト、放置されたTODOを調べて、重要な順に日本語で報告してください。\nファイルは変更しないでください。問題がなければ「問題なし」と書いてください。" },
    { label: "⏰ 1回だけ頼む", about: "明日の朝など、決めた日時に一度だけ。", name: "明日の朝の確認", rule: { type: "once", time: "09:00" },
      prompt: "（ここに、その時刻にしてほしいことを書いてください）" },
  ] : [
    { label: "☀️ Morning news", about: "Three new stories in your field, with sources.", name: "Morning news", rule: { type: "weekdays", time: "08:00" },
      prompt: "Pick three new developments in AI and IT from the last 24 hours and sum them up.\n- For each: what happened and why it matters, in 2 or 3 sentences\n- Link the source\n- Leave out what you cannot confirm\n- If there is nothing new, say so" },
    { label: "📋 Friday review", about: "What moved this week, from the changes in a folder.", name: "Weekly review", rule: { type: "weekly", time: "17:00", weekdays: ["fri"] },
      prompt: "Look at the files changed this week in this working folder and at its Git history, and write a short review:\n- What moved forward\n- What stopped halfway\n- Up to three things to start next week with\nDo not change any file." },
    { label: "🔎 Project check", about: "Reports outdated parts and loose ends. Changes nothing.", name: "Project check", rule: { type: "weekly", time: "09:00", weekdays: ["mon"] },
      prompt: "Check the project in this working folder for outdated dependencies, failing tests and forgotten TODOs, and report them with the most important first.\nDo not change any file. If all is well, say so." },
    { label: "⏰ Just once", about: "One time, at a moment you choose.", name: "Check tomorrow morning", rule: { type: "once", time: "09:00" },
      prompt: "(Write here what should happen at that time)" },
  ];

  const said = (err) => L().errors[err.message] || err.message;
  const localText = (date) => new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
  function tomorrow(time) { const d = new Date(); d.setDate(d.getDate() + 1); const [hh, mm] = time.split(":"); d.setHours(+hh, +mm, 0, 0); return localText(d); }
  let serial = 0;

  function open({ row, start, backends, can_anonymize, when, onDone }) {
    const t = L(), uid = `sf${++serial}`, first = row || start || { name: "", prompt: "", rule: { type: "daily", time: "09:00" } };
    const field = (key, label, control, hint) => {
      control.id = `${uid}-${key}`;
      if (hint) control.setAttribute("aria-describedby", `${uid}-${key}-hint`);
      return h("div", { class: "sf-field" }, h("label", { for: control.id, text: label }), control,
        hint ? h("small", { id: `${uid}-${key}-hint`, text: hint }) : null);
    };
    const name = h("input", { type: "text", maxlength: 120, required: true });
    const prompt = h("textarea", { rows: 7, required: true });
    const time = h("input", { type: "time", required: true });
    const hours = h("input", { type: "number", min: 1, max: 168, step: 1, required: true });
    const at = h("input", { type: "datetime-local", required: true });
    const days = DAYS.map((day) => h("label", { class: "sf-day" }, h("input", { type: "checkbox", value: day }), h("span", { text: t.days[day] })));
    const chosenDays = () => days.map((d) => d.firstChild).filter((c) => c.checked).map((c) => c.value);
    const kinds = ["daily", "weekdays", "weekly", "hours", "once", ...(first.rule.type === "interval" ? ["interval"] : [])];
    const radios = (group, values, onchange) => values.map(([value, text]) => h("label", { class: "sf-choice" },
      h("input", { type: "radio", name: `${uid}-${group}`, value, onchange }), h("span", { text })));
    const kindRow = h("div", { class: "sf-choices" }, radios("kind", kinds.map((k) => [k, t.types[k]]), () => sync()));
    const picked = (group) => dialog.querySelector(`input[name="${uid}-${group}"]:checked`)?.value;
    const pick = (group, value) => { for (const r of dialog.querySelectorAll(`input[name="${uid}-${group}"]`)) r.checked = r.value === value; };
    const timeField = field("time", t.time, time), hoursField = field("hours", t.hours, hours), atField = field("at", t.at, at);
    const dayField = h("fieldset", { class: "sf-days" }, h("legend", { text: t.weekdays }), days);
    const preview = h("p", { class: "sf-preview", role: "status" });
    const problem = h("p", { class: "sf-problem", role: "alert", hidden: true });

    // Only a schedule made from a conversation can go on in it; an existing one keeps its place.
    const where = !row && start?.item ? h("fieldset", {}, h("legend", { text: t.where }),
      h("div", { class: "sf-choices" }, radios("where", [["fresh", t.fresh], ["same", t.same]], () => sync()))) : null;
    const hint = h("small", { id: `${uid}-prompt-hint` });
    const folder = h("input", { type: "text", spellcheck: "false", autocomplete: "off", maxlength: 1000 });
    const backend = h("select", {}, h("option", { value: "", text: t.backend_default }), backends.map((b) => h("option", { value: b, text: b })));
    const model = h("input", { type: "text", spellcheck: "false", autocomplete: "off", maxlength: 200 });
    const modelField = field("model", t.model, model);
    backend.addEventListener("change", () => { modelField.hidden = !backend.value; });
    const anonymize = h("input", { type: "checkbox" });
    const more = h("details", { class: "sf-more" }, h("summary", { text: t.more }), field("folder", t.folder, folder), field("backend", t.backend, backend), modelField,
      !row && can_anonymize ? h("label", { class: "sf-check" }, anonymize, h("span", { text: t.anonymize })) : null);

    const buttons = row ? [h("button", { type: "submit", class: "btn primary", value: "save", text: t.save }),
      h("button", { type: "button", class: "btn danger", text: t.remove, onclick: () => remove() })]
      : [h("button", { type: "submit", class: "btn primary", value: "save", text: t.create }), h("button", { type: "submit", class: "btn", value: "try", text: t.try })];
    const form = h("form", { onsubmit: (e) => { e.preventDefault(); send(e.submitter?.value === "try"); } },
      field("name", t.name, name),
      h("div", { class: "sf-field" }, h("label", { for: `${uid}-prompt`, text: t.prompt }), prompt, hint),
      where, h("fieldset", {}, h("legend", { text: t.when }), kindRow, dayField, timeField, hoursField, atField, preview),
      more, problem, h("div", { class: "sf-buttons" }, buttons));
    prompt.id = `${uid}-prompt`; prompt.setAttribute("aria-describedby", hint.id);
    const picks = !row && !start ? h("div", { class: "sf-templates" }, h("span", { class: "dim", text: t.from }),
      templates().map((one) => h("button", { type: "button", class: "chip", text: one.label, onclick: () => { fill(one); name.focus(); } }))) : null;
    const dialog = h("dialog", { class: "handoff-dialog schedule-form", "aria-labelledby": `${uid}-title` },
      h("button", { type: "button", class: "icon-btn", "aria-label": t.close, text: "✕", onclick: () => leave() }),
      h("h2", { id: `${uid}-title`, text: row ? t.change : t.make }), picks, form);

    function fill(from) {
      const r = from.rule;
      name.value = from.name; prompt.value = from.prompt;
      time.value = r.time || "09:00"; hours.value = r.hours || 6;
      // A stored date carries the relay's offset; its first 16 characters are the relay's own clock.
      at.value = r.at && new Date(r.at) > new Date() ? r.at.slice(0, 16) : tomorrow(r.time || "09:00");
      for (const d of days) d.firstChild.checked = (r.weekdays || ["mon"]).includes(d.firstChild.value);
      pick("kind", r.type);
      folder.value = from.working_dir || ""; backend.value = from.backend || ""; model.value = from.model || "";
      modelField.hidden = !backend.value;
      more.open = Boolean(from.working_dir || from.backend);
      sync();
    }
    function rule() {
      const type = picked("kind");
      if (type === "interval") return null;
      if (type === "hours") return { type, hours: Number(hours.value) };
      if (type === "once") return { type, at: at.value };
      return { type, time: time.value, ...(type === "weekly" ? { weekdays: chosenDays() } : {}) };
    }
    let asked = 0, before = "", timer = 0;
    function sync() {
      const type = picked("kind"), clock = ["daily", "weekdays", "weekly"].includes(type);
      timeField.hidden = !clock; dayField.hidden = type !== "weekly"; hoursField.hidden = type !== "hours"; atField.hidden = type !== "once";
      // A hidden required field would block the form without saying why.
      time.disabled = !clock; hours.disabled = type !== "hours"; at.disabled = type !== "once";
      hint.textContent = picked("where") === "same" || row?.item_id ? t.prompt_same : t.prompt_hint;
      clearTimeout(timer);
      timer = setTimeout(look, 250);
    }
    async function look() {
      const mine = ++asked, r = rule();
      if (!r) { preview.textContent = ""; return; }
      let text = "", bad = false;
      try { text = t.preview((await api(`/schedules/preview?rule=${encodeURIComponent(JSON.stringify(r))}`)).next_runs.map(when).join(t.sep)); }
      catch (err) { text = said(err); bad = true; }
      if (mine !== asked) return;
      preview.textContent = text; preview.classList.toggle("bad", bad);
    }
    const entered = () => JSON.stringify([name.value, prompt.value, rule(), folder.value, backend.value, model.value]);
    const close = () => { clearTimeout(timer); dialog.close(); dialog.remove(); };
    function leave() { if (entered() === before || confirm(t.discard)) close(); }
    const ai = () => backend.value ? { backend: backend.value, model: model.value.trim() || null } : null;
    async function send(tryNow) {
      const body = { name: name.value.trim(), prompt: prompt.value, working_dir: folder.value.trim(), ai: ai() };
      const r = rule();
      // An unchanged rule is not sent, so saving a new text does not move the next run.
      if (r && (!row || row.state === "finished" || JSON.stringify(r) !== started)) body.rule = r;
      if (!row) Object.assign(body, { run_now: tryNow, anonymize: anonymize.checked }, start?.item ? { item_id: start.item, continue: picked("where") === "same" } : {});
      await submit(row ? `/schedules/${row.id}` : "/schedules", { method: row ? "PATCH" : "POST", body }, false);
    }
    async function remove() { if (confirm(t.sure)) await submit(`/schedules/${row.id}`, { method: "DELETE" }, true); }
    async function submit(path, options, gone) {
      form.inert = true; problem.hidden = true;
      try { await api(path, options); }
      catch (err) { form.inert = false; problem.textContent = said(err); problem.hidden = false; problem.scrollIntoView({ block: "nearest" }); return; }
      close(); onDone(gone);
    }

    const opener = document.activeElement;
    dialog.addEventListener("cancel", (e) => { e.preventDefault(); leave(); });
    dialog.addEventListener("input", (e) => { if (e.target.closest("fieldset")) sync(); });
    // Single-key shortcuts of the list behind must not fire from the form.
    dialog.addEventListener("keydown", (e) => { if (e.key !== "Escape") e.stopPropagation(); });
    dialog.addEventListener("close", () => { if (opener?.isConnected) opener.focus(); });
    document.body.append(dialog);
    if (where) pick("where", "fresh");
    fill(first);
    const started = JSON.stringify(rule());
    before = entered();
    dialog.showModal();
    name.focus();
  }

  return { open, templates };
})();
