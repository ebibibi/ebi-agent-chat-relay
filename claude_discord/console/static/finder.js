// ⚡ Find a thread by describing it (#1921). Ctrl+K (⌘K) or the ⚡ button.
// A read-only AI agent looks for it the way an ordinary session would (#1972); nothing
// is stored and no thread is started. Closing the dialog stops the agent. Without it the
// plain search results show, with a line saying so. ↑/↓ move, Enter opens, Escape closes.
"use strict";
window.ConsoleFinder = (() => {
  let panel, input, results, status, sequence = 0, returnFocus, running = false, ticker;
  const L = () => document.documentElement.lang === "ja" ? {
    button: "⚡", hint: "AIでスレッドを探す（Ctrl+K）", title: "⚡ スレッドを探す", close: "閉じる", find: "探す",
    placeholder: "例: 先週の freee の見積もりのやつ",
    scope: "覚えていることを話し言葉で。AIが会話や記録を読んで探し、近いものを5件まで並べます。スレッドは作らず、何も書き換えません。",
    loading: (s) => `🔎 AIが探しています… ${s}秒（1〜2分かかることがあります。閉じると中止します）`,
    stop: "中止", empty: "見つかりませんでした。別の言い方で探せます。",
    model_unavailable: "AIが使えないため、ふつうの検索結果を表示しています。",
    model_failed: "AIの応答が得られなかったため、ふつうの検索結果を表示しています。",
    partial: "検索の一部が時間切れになりました。見つかった分だけ表示しています。",
  } : {
    button: "⚡", hint: "Find a thread with AI (Ctrl+K)", title: "⚡ Find a thread", close: "Close", find: "Find",
    placeholder: "e.g. last week's freee estimate thing",
    scope: "Describe what you remember. An AI reads past conversations and records and lists up to 5 close matches. No thread is created and nothing is changed.",
    loading: (s) => `🔎 AI is looking… ${s}s (this can take a minute or two; closing stops it)`,
    stop: "Stop", empty: "Nothing found. Try describing it another way.",
    model_unavailable: "AI is not available, so these are plain search results.",
    model_failed: "AI did not answer, so these are plain search results.",
    partial: "Part of the search timed out. Showing what was found.",
  };
  function stop() {
    sequence++; clearInterval(ticker);
    if (running) { running = false; api("/find/cancel", { method: "POST", quiet: true }).catch(() => {}); }
  }
  function close() { stop(); panel.hidden = true; returnFocus?.focus({ preventScroll: true }); }
  function build() {
    const l = L();
    input = h("input", { id: "thread-finder-query", type: "search", maxlength: 500, autocomplete: "off",
      placeholder: l.placeholder, "aria-label": l.title, enterkeyhint: "search" });
    results = h("div", { class: "search-results", role: "list" });
    status = h("p", { "aria-live": "polite", class: "dim" });
    panel = h("section", { id: "thread-finder", class: "message-search", role: "dialog", "aria-modal": "true", "aria-label": l.title },
      h("div", { class: "search-shell" },
        h("header", {}, h("h2", { text: l.title }), h("button", { type: "button", class: "btn", text: l.close, onclick: close })),
        h("form", { onsubmit: (e) => { e.preventDefault(); find(); } }, input, h("button", { class: "btn", type: "submit", text: l.find })),
        h("p", { class: "dim", text: l.scope }), status, results));
    panel.addEventListener("click", (e) => { if (e.target === panel) close(); });
    panel.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const rows = [...results.querySelectorAll(".search-result")];
        if (!rows.length) return;
        e.preventDefault();
        const at = rows.indexOf(document.activeElement);
        const next = e.key === "ArrowDown" ? Math.min(at + 1, rows.length - 1) : at - 1;
        (next < 0 ? input : rows[next]).focus();
      }
      if (e.key === "Tab") {
        const nodes = [...panel.querySelectorAll("input,button")], first = nodes[0], last = nodes.at(-1);
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });
    document.body.append(panel);
  }
  function show() {
    returnFocus = document.activeElement;
    if (!panel) build();
    panel.hidden = false; input.focus(); input.select();
  }
  async function open(hit) {
    close();
    if (!state.byId.has(hit.item.id)) { state.items.push(hit.item); state.byId.set(hit.item.id, hit.item); }
    await openItem(hit.item.id);
  }
  function row(hit) {
    const when = String(hit.item.last_activity_at || "").slice(0, 10);
    return h("button", { type: "button", class: "search-result", role: "listitem", onclick: () => open(hit) },
      h("strong", { text: hit.item.title || hit.item.id }),
      hit.reason ? h("span", { class: "finder-reason", text: `💡 ${hit.reason}` }) : null,
      h("span", { class: "dim", text: [when, hit.item.project].filter(Boolean).join(" · ") }),
      hit.snippet ? h("span", { text: hit.snippet }) : null);
  }
  function waiting(current) {
    const l = L(), started = Date.now(), button = h("button", { type: "button", class: "btn", text: l.stop,
      onclick: () => { stop(); status.textContent = ""; input.focus(); } });
    const text = h("span", { text: l.loading(0) });
    status.replaceChildren(text, " ", button);
    clearInterval(ticker);
    ticker = setInterval(() => {
      if (current !== sequence) return clearInterval(ticker);
      text.textContent = l.loading(Math.round((Date.now() - started) / 1000));
    }, 1000);
  }
  async function find() {
    // A new find replaces the running one on the server; cancelling here could race it.
    clearInterval(ticker);
    const current = ++sequence, query = input.value.trim(), l = L();
    results.replaceChildren(); status.textContent = "";
    if (!query) return;
    running = true; waiting(current);
    try {
      const data = await api("/find", { method: "POST", quiet: true, body: { q: query } });
      if (current !== sequence || panel.hidden) return;
      status.textContent = [data.results.length ? "" : l.empty, data.notice ? l[data.notice] || "" : "",
        data.partial ? l.partial : ""].filter(Boolean).join(" ");
      results.replaceChildren(...data.results.map(row));
    } catch (err) { if (current === sequence && !panel.hidden) status.textContent = err.message; }
    finally { if (current === sequence) { running = false; clearInterval(ticker); } }
  }
  function wire() {
    const button = $("find-thread");
    if (!button) return;
    const l = L();
    button.textContent = l.button; button.title = l.hint; button.setAttribute("aria-label", l.hint);
    button.addEventListener("click", show);
  }
  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.isComposing) return;
    if (e.key.toLowerCase() !== "k" || !$("find-thread")) return;
    e.preventDefault();
    if (panel && !panel.hidden) input.focus(); else show();
  });
  window.addEventListener("console-language-change", () => {
    if (panel) stop();
    panel?.remove(); panel = null;
    const button = $("find-thread"), l = L();
    if (button) { button.title = l.hint; button.setAttribute("aria-label", l.hint); }
  });
  return { wire, show };
})();
