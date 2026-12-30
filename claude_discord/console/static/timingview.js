// The measured load times, from GET /timing: opened from "About this Console" (#2532).
// Loaded before app.js; h, LANG and api are its globals and are read when called.
"use strict";

window.ConsoleTimingView = (() => {
  const MAX_ROUTES = 12;
  const TEXT = {
    ja: {
      title: "⏱ 表示にかかった時間", loading: "読み込んでいます…", close: "閉じる",
      lead: (days, n) => `Console を開いたときの時間です（直近${days}日間・${n}回）。`,
      left: (n) => `うち${n}回は、画面が出る前に閉じられました。`,
      none: "まだ記録がありません。Console を開くと、約10秒後に1件記録されます。",
      step: "開き始めてから", median: "中央値", p90: "90%点", max: "最大", count: "回数",
      steps: { ttfb: "ページが届くまで", ready: "スクリプトの準備ができるまで", board: "一覧の最初の応答まで", drawn: "最初の画面が出るまで" },
      daily: "日ごと（最初の画面が出るまで）", date: "日付",
      api: "時間のかかっている処理（サーバー側）", route: "API", lag: "停止（90%点）",
      api_lead: (when) => `${when} の起動以降。各API直近200回の値です。「停止」は、その間にサーバーがほかの応答を返せなくなっていた最長の時間です（原因はその処理自身のことも、別の仕事のこともあります）。`,
      seconds: (s) => `${s}秒`, ms: (n) => `${n}ミリ秒`,
    },
    en: {
      title: "⏱ Load times", loading: "Loading…", close: "Close",
      lead: (days, n) => `How long opening the Console took (last ${days} days, ${n} times).`,
      left: (n) => `${n} of them were closed before the screen came up.`,
      none: "Nothing recorded yet. Each opening is recorded about 10 seconds after the screen comes up.",
      step: "From the start until", median: "Median", p90: "90th pct.", max: "Max", count: "Times",
      steps: { ttfb: "the page arrived", ready: "the scripts were ready", board: "the first list answer", drawn: "the first screen was up" },
      daily: "By day (until the first screen was up)", date: "Date",
      api: "Slowest requests (on the server)", route: "API", lag: "Blocked (90th pct.)",
      api_lead: (when) => `Since the start at ${when}, the latest 200 answers of each. “Blocked” is the longest time the server could answer nobody meanwhile, whether this request or other work held it up.`,
      seconds: (s) => `${s} s`, ms: (n) => `${n} ms`,
    },
  };
  const L = () => TEXT[LANG === "ja" ? "ja" : "en"];
  const took = (ms) => (ms === null || ms === undefined ? "–"
    : ms < 1000 ? L().ms(ms) : L().seconds((ms / 1000).toFixed(1)));
  const numbers = (p) => [took(p?.p50), took(p?.p90), took(p?.max)];

  function table(head, rows) {
    return h("div", { class: "timing-table" }, h("table", { class: "auto-table" },
      h("thead", {}, h("tr", {}, head.map((text) => h("th", { scope: "col", text })))),
      h("tbody", {}, rows.map((cells) => h("tr", {}, cells.map((cell) => h("td", {}, cell)))))));
  }

  function content(data) {
    const l = L(), loads = data.page_loads, spread = [l.median, l.p90, l.max];
    const since = new Date(data.api.since).toLocaleString(LANG, { dateStyle: "short", timeStyle: "short" });
    const opened = loads.count ? [
      h("p", { text: l.lead(loads.days, loads.count) + (loads.not_drawn ? ` ${l.left(loads.not_drawn)}` : "") }),
      table([l.step, ...spread], Object.entries(l.steps).map(([key, name]) => [name, ...numbers(loads[key])])),
      h("h3", { text: l.daily }),
      table([l.date, l.count, ...spread], loads.daily.map((d) => [d.date, d.count, ...numbers(d.drawn)])),
    ] : [h("p", { text: l.none })];
    return [...opened, h("h3", { text: l.api }), h("p", { class: "dim", text: l.api_lead(since) }),
      table([l.route, l.count, ...spread, l.lag], data.api.routes.slice(0, MAX_ROUTES).map((r) =>
        [h("code", { text: r.route }), r.count, ...numbers(r), took(r.lag_p90)]))];
  }

  async function show() {
    const l = L(), body = h("div", { class: "timing-body" }, h("p", { class: "dim", text: l.loading }));
    const dialog = h("dialog", { class: "social-dialog about-dialog timing-dialog", "aria-label": l.title },
      h("form", { method: "dialog" }, h("h2", { text: l.title }), body,
        h("button", { class: "btn primary", value: "close", text: l.close })));
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
    try {
      body.replaceChildren(...content(await api("/timing")));
    } catch (err) {
      body.replaceChildren(h("p", { role: "alert", text: err.message }));
    }
  }

  return { show };
})();
