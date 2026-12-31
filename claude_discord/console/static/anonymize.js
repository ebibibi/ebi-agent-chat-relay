// Whether real names are hidden from the model, and why (ADR-0056).
//   before the first message: a line above the capture box (a small button while unused)
//   in a conversation: a button in its header, with the reason
//   per context or project: On / Off / Inherit in the Ebi Workspace panel
//   for everything: the defaults, in the same window as the conversation's own choice
// The server decides again when it sends; this file only shows and changes the choices.
// Loaded after workspace.js and before app.js.
"use strict";

window.ConsoleAnonymize = (() => {
  const POLL_MS = 30000;
  const FRESH_MS = 10000;
  let data = { available: false, scopes: {}, threads: [] };
  let threads = new Set();
  let preview = null;      // what a conversation started now would be
  let previewRun = 0;
  let choice = null;       // the person's own choice for the next capture: true, false or null
  let popover = null;
  const items = new Map(); // conversation id -> {at, value}

  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    name: "匿名モード", on: "オン", off: "オフ", inherit: "継承", auto: "自動（コンテキストの設定）",
    checking: "🛡️ 匿名モードを確認中…", settings: "変更",
    source: {
      person: () => "この会話で選択", scope: (p) => `「${p}」の設定`, guess: (p) => `「${p}」の会話と推定`,
      default: () => "全体の初期値", parent: () => "元の会話が匿名モード", relay: () => "匿名の会話から内容を受け取った",
      unplaced: () => "コンテキストが未定のため、念のため", session: () => "匿名モードで始めた会話の続き", task: () => "予約実行の設定",
    },
    hides: "実名などを手元で仮名に変えてからAIに送ります。",
    late: "オンにする前に送った内容は、実名のままAIに渡っています。取り消せません。",
    beforeOn: "ここまでに送った内容は取り戻せません。次の送信から仮名になります。",
    sticky: "別のコンテキストに移しても、オンのままです。",
    confirmOff: "この会話の匿名モードをオフにしますか？\n次の送信から、これまでのやり取りも含めて実名のままAIに送ります。",
    confirmScope: (p) => `「${p}」の匿名モードを弱めますか？\n次に始める会話から変わります。いま匿名の会話はオンのままです。`,
    unavailable: "匿名モードを使えないため、送信できません。",
    codes: { not_installed: ["匿名化の中継がまだ入っていません。", "更新するか、この会話だけオフにしてください。"],
      undecided: ["匿名モードかどうかを確認できませんでした。", "Consoleのログを確認して、もう一度送ってください。"],
      check_failed: ["動作確認に失敗しました。", "Consoleのログを確認してください。"],
      unsupported_backend: ["このAIは匿名モードに対応していません。", "Claude Code か Codex に切り替えてください。"],
      codex_login_missing: ["Codex が ChatGPT でログインされていません。", "サーバーで codex login を実行してください。"],
      unsupported_execution_mode: ["この実行環境は匿名モードに対応していません。", "実行環境の設定を変えてください。"],
      unsupported_provider: ["この接続先は匿名モードに対応していません。", "接続を切り替えてください。"],
      detector_not_installed: ["実名を見つける部品が入っていません。", "サーバーで ccdb anonymize install を実行してください。"],
      models_missing: ["実名を見つけるモデルが入っていません。", "サーバーで ccdb anonymize install を実行してください。"],
      settings_conflict: ["Claude Code か Codex の設定に、匿名化の中継と両立しない項目があります。", "組織の管理設定か、プロジェクトの .claude/settings.json・.codex/config.toml から外してください。項目名はConsoleのログにあります。"],
      reviewer_invalid: ["匿名化の確認用モデルの設定に誤りがあります。", "CCDB_ANONYMIZE_REVIEWER_ で始まる設定を見直してください。"],
      rules_invalid: ["匿名化のルールファイルに誤りがあります。", "ルールファイルを直してください。"],
      dependency_missing: ["匿名化に必要な部品が足りません。", "匿名化の部品をインストールし直してください。"] },
    here: "この会話", next: "次に始める会話", all: "全体の設定", byDefault: "設定のない会話",
    unplaced: "コンテキストが決まる前の会話",
    unplacedOptions: { protect: "オンのコンテキストが1つでもあればオン", default: "「設定のない会話」と同じ" },
    unplacedHint: "会話の置き場所は、始めたあとに決まることがあります。その前に実名を送らないための設定です。",
    scopeHint: "ここで始める会話に自動で使われます。プロジェクトは、選ばなければ上のコンテキストに従います。",
    effective: (on, why) => `いま：${on ? "オン" : "オフ"}（${why}）`, close: "閉じる",
  } : {
    name: "Anonymize", on: "On", off: "Off", inherit: "Inherit", auto: "Automatic (from the context)",
    checking: "🛡️ Checking anonymization…", settings: "Change",
    source: {
      person: () => "chosen for this conversation", scope: (p) => `set on "${p}"`, guess: (p) => `seems to belong to "${p}"`,
      default: () => "global default", parent: () => "its parent is anonymized", relay: () => "it received text from an anonymized conversation",
      unplaced: () => "context not known yet, to be safe", session: () => "continues an anonymized session", task: () => "set on the scheduled task",
    },
    hides: "Real names are replaced on this machine before anything is sent to the AI.",
    late: "What was sent before it was turned on went out with real names. That cannot be undone.",
    beforeOn: "What was already sent cannot be taken back. Names are replaced from the next message on.",
    sticky: "It stays on when the conversation moves to another context.",
    confirmOff: "Turn anonymization off for this conversation?\nFrom the next message on, everything, including what was said so far, is sent with real names.",
    confirmScope: (p) => `Weaken anonymization for "${p}"?\nThis applies to conversations started from now on. Anonymized ones stay on.`,
    unavailable: "Anonymization cannot run, so nothing can be sent.",
    codes: {},
    here: "This conversation", next: "Next conversation", all: "For everything", byDefault: "Conversations without a setting",
    unplaced: "Before the context is known",
    unplacedOptions: { protect: "On while any context is on", default: "Same as conversations without a setting" },
    unplacedHint: "Where a conversation belongs is sometimes worked out after it starts. This keeps real names from leaving before that.",
    scopeHint: "Used automatically for conversations started here. A project follows its context unless you choose.",
    effective: (on, why) => `Now: ${on ? "on" : "off"} (${why})`, close: "Close",
  };

  const inUse = () => data.default || threads.size > 0 || Object.values(data.scopes).some(Boolean);
  const why = (v) => (L().source[v.source] || L().source.default)(v.path);
  const idOf = (item) => item.thread_id ? `t${item.thread_id}` : item.id;
  const button = (text, onclick, cls = "btn", extra = {}) => h("button", { type: "button", class: cls, text, onclick, ...extra });

  // Why it cannot run and what to do; in Japanese for the codes this file knows.
  function relayText(relay) {
    const [reason, fix] = L().codes[relay.code] || [relay.reason, relay.fix];
    return [L().unavailable, reason, fix].filter(Boolean).join(ja() ? "" : " ");
  }

  // An answer that says a message was refused, in this page's language; null for any other.
  const refused = (answer) => answer?.anonymize?.ok === false ? `🛡️ ${relayText(answer.anonymize)}` : null;

  // A refusal posted in a conversation (Availability.message in anonymize_link.py) in this page's
  // language; any other text, and a code this file does not know, as it is.
  const POSTED = /^\*\*Anonymization\*\*\nNot started: [^\n]*\(code: ([a-z_]+)\)$/;
  function posted(text) {
    const code = POSTED.exec(text || "")?.[1];
    return code && Object.hasOwn(L().codes, code) ? `**${L().name}**\n${relayText({ code })}` : text;
  }

  // -- reading ---------------------------------------------------------------
  async function load() {
    try {
      const found = await api("/anonymize");
      data = { available: false, scopes: {}, threads: [], ...found };
      const before = threads;
      threads = new Set(data.threads);
      if (before.size !== threads.size || [...threads].some((id) => !before.has(id))) {
        items.clear();
        if (state.items.length) renderList();
      }
      await look();
    } catch { drawCapture(); /* the next poll tries again; the server refuses what is unsafe */ }
  }

  async function look() {
    if (!data.available) { drawCapture(); return; }
    const run = ++previewRun;
    preview = null;
    drawCapture();
    const path = window.ConsoleWorkspace?.path();
    try {
      const found = await api("/anonymize/preview" + (path ? `?path=${encodeURIComponent(path)}` : ""));
      if (run === previewRun) preview = found;
    } catch { /* stays "checking": never shows a state that is not known */ }
    if (run === previewRun) drawCapture();
  }

  async function lookAt(item) {
    const id = idOf(item);
    const kept = items.get(id);
    if (kept && Date.now() - kept.at < FRESH_MS) return;
    items.set(id, { at: Date.now(), value: kept?.value });
    try { keep(id, await api(`/anonymize/items/${encodeURIComponent(id)}`)); }
    catch { items.delete(id); }
  }
  function keep(id, value) {
    items.set(id, { at: Date.now(), value });
    for (const node of document.querySelectorAll(".anon-head")) {
      if (node.dataset.item === id) node.replaceWith(headButton(id));
    }
  }

  // -- before the first message ----------------------------------------------
  const captureValue = () => preview && (choice === null ? preview : { ...preview, on: choice, source: "person", path: null });

  function drawCapture() {
    let line = document.getElementById("anonymize-capture");
    if (!line) {
      line = h("div", { id: "anonymize-capture", class: "workspace-capture anon-capture", role: "status" });
      $("capture").before(line);
    }
    let small = document.getElementById("anonymize-small");
    if (!small) {
      small = button("", () => open(null), "btn ghost anon-small", { id: "anonymize-small" });
      $("capture-send").before(small);
    }
    const l = L();
    const value = captureValue();
    const full = data.available && (inUse() || choice !== null || Boolean(preview?.on));
    line.hidden = !full;
    small.hidden = !data.available || full;
    // An icon only: the row beside it already holds the options, 📎, 🌙 and Send on a phone.
    small.textContent = "🛡️";
    small.title = small.ariaLabel = `${l.name}: ${l.off}`;
    line.className = "workspace-capture anon-capture" + (value?.on ? " on" : "") + (value?.on && !value.relay.ok ? " bad" : "");
    if (!full) return;
    line.replaceChildren(...[
      h("span", { class: "anon-text" }, value
        ? [h("strong", { text: `🛡️ ${l.name}: ${value.on ? l.on : l.off}` }), h("span", { text: ` ${why(value)}` })]
        : l.checking),
      button(l.settings, () => open(null), "btn"),
      value?.on && !value.relay.ok ? h("span", { class: "anon-warn", text: `⛔ ${relayText(value.relay)}` }) : null,
    ].filter(Boolean));
  }

  // -- one conversation --------------------------------------------------------
  const badge = (item) => data.available && threads.has(String(item.thread_id))
    ? h("span", { class: "tag anon-tag", title: L().name, "aria-label": `${L().name}: ${L().on}`, text: "🛡️" }) : null;

  function control(item) {
    if (!data.available) return null;
    lookAt(item);
    return headButton(idOf(item));
  }
  function headButton(id) {
    const l = L();
    const value = items.get(id)?.value;
    const bad = value?.on && (!value.relay.ok || value.late);
    return button(value ? `🛡️ ${l.name}: ${value.on ? `${l.on} · ${why(value)}` : l.off}${bad ? " ⚠️" : ""}` : "🛡️ …",
      () => open(id), "btn anon-head" + (inUse() ? " in-use" : "") + (value?.on ? " on" : " ghost") + (value?.on && !value.relay.ok ? " bad" : ""),
      { "data-item": id, title: value ? `${l.name}: ${value.on ? l.on : l.off} — ${why(value)}` : l.name,
        "aria-label": value ? `${l.name}: ${value.on ? l.on : l.off} — ${why(value)}` : l.name });
  }

  // -- the window: this conversation, and the defaults ---------------------------
  function segments(label, options, selected, change) {
    return h("div", { class: "anon-seg", role: "group", "aria-label": label }, options.map(([value, text]) =>
      button(text, () => { if (value !== selected) change(value); }, "btn" + (value === selected ? " on" : ""),
        { "aria-pressed": value === selected ? "true" : "false" })));
  }

  function close() {
    popover?.remove(); popover = null;
    document.removeEventListener("mousedown", outside, true);
  }
  function outside(e) { if (popover && !popover.contains(e.target)) close(); }

  function open(id) {
    close();
    popover = h("div", { class: "anon-pop", role: "dialog", "aria-label": L().name, tabindex: "-1" });
    popover.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } });
    document.addEventListener("mousedown", outside, true);
    document.body.append(popover);
    draw(id);
    popover.focus();
  }

  function draw(id) {
    if (!popover) return;
    const l = L();
    const value = id ? items.get(id)?.value : captureValue();
    const started = Boolean(id?.startsWith("t"));
    const note = (text, cls = "dim") => h("p", { class: cls, text });
    const mine = id
      ? segments(l.here, [[true, l.on], [false, l.off]], value?.on, (on) => chooseItem(id, on))
      : segments(l.next, [[null, l.auto], [true, l.on], [false, l.off]], choice, (on) => { choice = on; drawCapture(); draw(id); });
    popover.replaceChildren(...[
      h("header", {}, h("strong", { text: `🛡️ ${l.name}` }), button("✕", close, "icon-btn", { "aria-label": l.close })),
      note(l.hides),
      h("h3", { text: id ? l.here : l.next }), mine,
      value ? note(l.effective(value.on, why(value)), "anon-now") : null,
      value?.on && !value.relay.ok ? note(`⛔ ${relayText(value.relay)}`, "anon-warn") : null,
      value?.on && value.late ? note(`⚠️ ${l.late}`, "anon-warn") : null,
      started && value && !value.on ? note(l.beforeOn) : null,
      started && value?.on ? sentView(id) : null,
      value?.on ? note(l.sticky) : null,
      h("h3", { text: l.all }),
      h("span", { text: l.byDefault }),
      segments(l.byDefault, [[true, l.on], [false, l.off]], data.default, (on) => save({ default: on }, id)),
      window.ConsoleWorkspace?.available() ? h("label", { class: "anon-unplaced" }, h("span", { text: l.unplaced }),
        h("select", { onchange: (e) => save({ unplaced: e.target.value }, id) }, Object.entries(l.unplacedOptions).map(([v, text]) =>
          h("option", { value: v, text, selected: v === data.unplaced })))) : null,
      window.ConsoleWorkspace?.available() ? note(l.unplacedHint) : null,
    ].filter(Boolean));
    // Redrawing removed the button that had the focus; Escape must still reach this window.
    if (!popover.contains(document.activeElement)) popover.focus();
  }

  async function chooseItem(id, on) {
    if (!on && !window.confirm(L().confirmOff)) return;
    try {
      keep(id, await api(`/anonymize/items/${encodeURIComponent(id)}`, { method: "POST", body: { value: on ? "on" : "off" } }));
      draw(id);
      await load();
    } catch (err) { toast(err.message); }
  }

  async function save(body, id) {
    try {
      await api("/anonymize", { method: "PATCH", body });
      items.clear();
      await load();
      toast(T.saved);
    } catch (err) { toast(err.message); }
    if (id) { try { keep(id, await api(`/anonymize/items/${encodeURIComponent(id)}`)); } catch { /* shown as unknown */ } }
    draw(id);
  }

  // -- one context or project (Ebi Workspace panel) --------------------------------
  function effective(path) {
    const parts = path.split("/");
    for (let end = parts.length; end; end -= 1) {
      const at = parts.slice(0, end).join("/");
      if (at in data.scopes) return { on: data.scopes[at], source: "scope", path: at };
    }
    return { on: data.default, source: "default", path: null };
  }

  const localConsole = () => ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);

  function sentView(id) {
    if (!localConsole()) return null;
    const out = h("pre", { style: { whiteSpace: "pre-wrap", overflowWrap: "anywhere", maxHeight: "16rem", overflow: "auto" } });
    const details = h("details", {}, h("summary", { text: ja() ? "直近の送信本文（この端末・10分間）" : "Latest sent body (local, 10 min)" }), out);
    details.ontoggle = async () => {
      out.textContent = "";
      if (!details.open) return;
      try {
        const result = await api("/anonymize/sent/" + encodeURIComponent(id));
        if (details.open) out.textContent = result.body || (ja() ? "表示できる記録はありません" : "No recent record");
      } catch { out.textContent = ja() ? "端末上のConsoleで開いてください" : "Open the Console locally"; }
    };
    return details;
  }

  function dictionary(path) {
    if (!localConsole()) return null;
    const name = h("input", { placeholder: ja() ? "登録する名前" : "Name", autocomplete: "off", maxlength: "160" });
    const category = h("select", {}, h("option", { value: "person", text: ja() ? "人名" : "Person" }), h("option", { value: "org", text: ja() ? "組織名" : "Organization" }));
    const result = h("span", { role: "status" });
    const add = button(ja() ? "辞書に追加" : "Add to dictionary", async () => {
      if (!name.value.trim()) return;
      add.disabled = true;
      try {
        await api("/anonymize/dictionary", { method: "POST", body: { path, name: name.value.trim(), category: category.value } });
        name.value = "";
        result.textContent = ja() ? "登録しました。次の起動から有効です" : "Added for the next launch";
      } catch { result.textContent = ja() ? "追加できません。端末上で重複や入力を確認してください" : "Check local access, input and duplicates"; }
      finally { add.disabled = false; }
    });
    return h("details", {}, h("summary", { text: ja() ? "この場所の匿名化辞書（端末内）" : "Local dictionary for this location" }), name, category, add, result);
  }

  function scope(path, redraw) {
    if (!data.available) return null;
    const l = L();
    const now = effective(path);
    const own = path in data.scopes ? (data.scopes[path] ? "on" : "off") : "inherit";
    const change = async (value) => {
      if (now.on && value !== "on" && !window.confirm(l.confirmScope(path))) return;
      await save({ path, value }, null);
      redraw();
    };
    return h("div", { class: "anon-scope" },
      h("strong", { text: `🛡️ ${l.name}` }),
      segments(l.name, [["on", l.on], ["off", l.off], ["inherit", l.inherit]], own, change),
      h("span", { class: "anon-now", text: l.effective(now.on, why(now)) }),
      h("p", { class: "dim", text: l.scopeHint }), dictionary(path));
  }
  const mark = (path) => data.available && effective(path).on ? "🛡️ " : "";

  // What the capture sends: only a choice the person made.
  const chosen = () => choice;
  function consumed() { choice = null; look(); }

  window.addEventListener("console-language-change", () => { close(); drawCapture(); });
  setInterval(() => { if (!document.hidden && !popover) poll(); }, POLL_MS);
  async function poll() {
    if (data.available) await load();
  }
  return { refused, posted, load, look, badge, control, scope, mark, chosen, consumed };
})();
