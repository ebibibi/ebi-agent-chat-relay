// Decision defaults on the secretary home (#1759): which kinds of work may proceed with the
// recommended option when nobody answers a card in time (#1478, docs/decision-defaults.md).
// Folded under the cards: a pro control, not something to look at every day. The switches are
// the server's fixed catalog (drafts, read-only checks); a scope only the operator's file lists
// is shown read-only. Publishing, sending, payment, deletion and production changes can never
// be switched on here — the server refuses any key outside the catalog.
// Loaded before app.js; secretary.js calls block() at the end of its rows.
"use strict";

window.ConsoleDecisionDefaults = (() => {
  const PATH = "/defaults/decision-defaults";
  const STRINGS = {
    en: {
      head: "⏱️ When nobody answers a card in time",
      on: (names) => `Proceeds: ${names}`, off: "Off — every card waits for you",
      note: "For the kinds of work switched on here, a card that names one proceeds with its recommended option once its deadline passes. The agent is told it was not your answer.",
      never: "Publishing, sending, payment, deletion and production changes always wait for you; they cannot be switched on.",
      file: "Set in the server's file", console: "Set here", fileOnly: "Set in the server's file (change it there)",
      broken: (e) => `The server's scope file is broken, so this is off for every kind of work: ${e}`,
      saved: "Saved", nostore: "This deployment has no settings store; use the scope file.",
      labels: { drafts: "Write drafts, notes and documents (publish or send nothing)", readonly_checks: "Read-only investigation (change no system)" },
      short: { drafts: "drafts", readonly_checks: "read-only checks" }, fileCount: (n) => `${n} from the server's file`,
    },
    ja: {
      head: "⏱️ 期限までに答えがないとき",
      on: (names) => `推奨で進む: ${names}`, off: "オフ — どのカードもあなたの答えを待ちます",
      note: "ここでオンにした種類の作業は、カードの期限が過ぎるとおすすめの案で進みます。AIには「本人の答えではない」と伝わります。",
      never: "公開・送信・支払い・削除・本番の変更はオンにできず、必ずあなたを待ちます。",
      file: "サーバーの設定ファイルで指定", console: "ここで設定", fileOnly: "サーバーの設定ファイルで指定（変更はファイルで）",
      broken: (e) => `サーバーの設定ファイルが壊れているため、すべてオフです: ${e}`,
      saved: "保存しました", nostore: "この環境には設定の保存先がありません。設定ファイルを使ってください。",
      labels: { drafts: "下書き・メモ・資料を作る（公開・送信はしない）", readonly_checks: "読むだけの調査（どのシステムも変えない）" },
      short: { drafts: "下書き", readonly_checks: "読むだけの調査" }, fileCount: (n) => `設定ファイルの ${n} 件`,
    },
  };
  const S = () => STRINGS[document.documentElement.lang === "ja" ? "ja" : "en"];
  const label = (scope) => S().labels[scope.key] || scope.label;

  let state = null;
  let loading = false;
  let open = false;
  let busy = false;

  const valid = (s) => s && typeof s.enabled === "boolean" && Array.isArray(s.scopes) ? s : null;

  async function load() {
    if (loading) return;
    loading = true;
    try { state = valid(await api(PATH)); } catch { state = null; }
    loading = false;
    if (state && typeof render === "function") render();
  }

  async function toggle(scope, input) {
    if (busy) return;
    busy = true;
    input.disabled = true;
    try {
      const next = valid(await api(PATH, { method: "POST", body: { scope: scope.key, mode: input.checked ? "on" : "off" } }));
      if (!next) throw new Error(`${S().saved}: invalid response`);
      state = next;
      toast(`✅ ${S().saved}`);
    } catch (err) {
      toast(err.message);
      input.checked = !input.checked;
    } finally {
      busy = false;
      if (typeof render === "function") render();
    }
  }

  function scopeRow(scope) {
    const s = S();
    const source = scope.source === "console" ? s.console : scope.source === "file" ? (scope.switchable ? s.file : s.fileOnly) : "";
    const input = h("input", { type: "checkbox", checked: scope.enabled,
      disabled: !scope.switchable || !state.store || Boolean(state.file?.error),
      "data-scope": scope.key, onchange: (e) => toggle(scope, e.currentTarget) });
    return h("li", { class: "dd-scope" + (scope.enabled ? " on" : "") },
      h("label", {}, input, h("span", { text: label(scope) })),
      source ? h("span", { class: "dim dd-source", text: source }) : null);
  }

  // The secretary's last block; null until the first answer (or when the server has no route).
  function block() {
    if (!state && !loading) load();
    if (!state) return null;
    const s = S();
    // The summary line stays short: the catalog by name, the file's own scopes as a count.
    const enabled = state.scopes.filter((x) => x.enabled);
    const fileOnly = enabled.filter((x) => !x.switchable).length;
    const on = enabled.filter((x) => x.switchable).map((x) => s.short[x.key] || label(x));
    if (fileOnly) on.push(s.fileCount(fileOnly));
    return h("li", { class: "sec-block sec-defaults" },
      h("details", { open, ontoggle: (e) => {
        // A redraw recreates the element already open and fires toggle again: reload only when
        // the person opened it, or every redraw would ask for another.
        const was = open;
        open = e.currentTarget.open;
        if (open && !was) load();
      } },
        h("summary", {}, h("span", { class: "sec-head", text: s.head }),
          h("span", { class: "dim dd-summary" + (on.length ? " on" : ""), text: on.length ? s.on(on.join(" / ")) : s.off })),
        h("p", { class: "dim sec-note", text: s.note }),
        state.file?.error ? h("p", { class: "dd-warn", text: s.broken(state.file.error) }) : null,
        state.store ? null : h("p", { class: "dd-warn", text: s.nostore }),
        h("ul", { class: "dd-scopes" }, ...state.scopes.map(scopeRow)),
        h("p", { class: "dim dd-never", text: `🔒 ${s.never}` })));
  }

  return { block, load };
})();
