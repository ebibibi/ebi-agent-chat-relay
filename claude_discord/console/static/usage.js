// Usage strip: how much each backend has left and when an exhausted one is back.
// Always on screen, above the board, with every backend on a wide screen (#1938: the Auto line of
// aifold.js does not fold it); on a phone it folds to the default backend (plus any backend that
// is nearly used up) until opened. With the compact phone header preview (devpreview.js) on, the
// strip waits behind a 📊 icon on the list header instead, coloured while something is urgent.
// Server data reaches the page through textContent only.
"use strict";

(() => {
  const POLL_MS = 60000;
  const TICK_MS = 20000;
  const L = new Proxy({
    en: { back: "back", reset: "reset", unavailable: "usage unavailable", nodata: "no usage yet", subs: "Subscription usage (Foundry / API routes are not counted here)",
          credits: (n) => `${n} resets`, more: "Show every backend", less: "Show only the default", show: "Show AI usage", hide: "Hide AI usage", resetsAt: "resets", d: "d", h: "h", m: "m",
          out: (at, left) => `⛔ back ${at} (${left})` },
    ja: { back: "復活", reset: "リセット済", unavailable: "取得できません", nodata: "まだ記録なし", subs: "サブスクの利用枠（Foundry や API の接続先はここに含まれません）",
          credits: (n) => `リセット券 ${n}`, more: "すべてのAIを表示", less: "既定のAIだけ表示", show: "AIの使用量を表示", hide: "AIの使用量を閉じる", resetsAt: "リセット", d: "日", h: "時間", m: "分",
          out: (at, left) => `⛔ 復活 ${at}（あと${left}）` },
  }, {get: (strings, key) => strings[document.documentElement.lang === "ja" ? "ja" : "en"][key]});
  const NAMES = { claude: "Claude", codex: "Codex", antigravity: "Antigravity", pi: "pi", local: "Local", agui: "AG-UI" };
  const WINDOWS = new Proxy({}, {get: (_, key) => {
    const week = document.documentElement.lang === "ja" ? "週" : "7d";
    return {five_hour:"5h",seven_day:week,seven_day_opus:`${week} Opus`,seven_day_sonnet:`${week} Sonnet`,"gemini-weekly":`Gemini ${week}`}[key];
  }});

  const strip = document.getElementById("usage");
  if (!strip) return;
  let data = null;
  let skew = 0; // server clock minus browser clock, seconds
  let open = false; // phone: the strip starts folded to the default backend
  const narrow = window.matchMedia("(max-width: 900px)");
  let shown = false; // compact phone header: the strip is closed behind its icon
  const flip = () => { shown = !shown; render(); };
  const icon = document.createElement("button");
  icon.type = "button";
  icon.className = "btn usage-icon only-narrow";
  icon.textContent = "📊";
  icon.hidden = true;
  icon.onclick = flip;
  document.getElementById("search-messages")?.before(icon);

  const now = () => Date.now() / 1000 + skew;
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  // Red: used up, or the backend refuses work right now. Yellow: nearly used up.
  const level = (u, out = false) => (u >= 1 || (out && u >= 0.8) ? "hot" : u >= 0.8 ? "warn" : "ok");
  const stopped = (b) => !b.available || b.windows.some((w) => !w.reset && level(w.utilization) === "hot");
  // Nearly or fully used up: never folded away on a phone.
  const tight = (b) => !b.available || b.windows.some((w) => !w.reset && level(w.utilization) !== "ok");

  function countdown(epoch) {
    let s = Math.max(0, Math.round(epoch - now()));
    const d = Math.floor(s / 86400); s -= d * 86400;
    const h = Math.floor(s / 3600); s -= h * 3600;
    const m = Math.max(d || h ? 0 : 1, Math.floor(s / 60));
    if (d) return `${d}${L.d}${h}${L.h}`;
    if (h) return `${h}${L.h}${m}${L.m}`;
    return `${m}${L.m}`;
  }

  function clock(epoch) {
    const at = new Date((epoch - skew) * 1000);
    const opts = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
    if (at.toDateString() !== new Date().toDateString()) {
      Object.assign(opts, { month: "numeric", day: "numeric", weekday: "short" });
    }
    return at.toLocaleString(document.documentElement.lang, opts);
  }

  function windowChip(w, out) {
    // 100% means used up: 99.6% still works, so it must not read as 100%.
    const pct = w.utilization < 1 ? Math.min(99, Math.round(w.utilization * 100)) : Math.round(w.utilization * 100);
    const chip = el("span", `u-win ${level(w.utilization, out)}`);
    const bar = el("span", "u-bar");
    const fill = el("i");
    fill.style.width = `${Math.min(100, pct)}%`;
    bar.append(fill);
    chip.append(el("span", "u-k", WINDOWS[w.type] || w.type), bar, el("span", "u-pct", `${pct}%`),
      el("span", "u-rs", w.reset ? L.reset : `↻${countdown(w.resets_at)}`));
    chip.title = w.reset ? L.reset : `${L.resetsAt} ${clock(w.resets_at)}`;
    return chip;
  }

  function backendBlock(b) {
    const worst = Math.max(0, ...b.windows.map((w) => w.utilization));
    const state = !b.available ? "out hot" : b.error ? "err" : level(worst);
    const block = el("div", `u-be ${state}`);
    const name = el("span", "u-name", NAMES[b.backend] || b.backend);
    // These windows are the subscription's: a Foundry or API route is not counted here.
    if (b.backend === "claude" || b.backend === "codex") { name.append(el("span", "u-prof", "💳")); name.title = L.subs; }
    if (b.profile) name.append(el("span", "u-prof", b.profile));
    block.append(name);
    if (!b.available && b.unavailable_until) {
      block.append(el("span", "u-out", L.out(clock(b.unavailable_until), countdown(b.unavailable_until))));
    }
    if (b.error) block.append(el("span", "u-note", L.unavailable));
    else if (!b.windows.length) block.append(el("span", "u-note", L.nodata));
    b.windows.forEach((w) => block.append(windowChip(w, !b.available)));
    if (b.reset_credits) block.append(el("span", "u-note", L.credits(b.reset_credits)));
    if (b.plan) block.title = b.plan;
    return block;
  }

  function render() {
    const backends = (data && data.backends) || [];
    // CLIs that are not signed in get a sign-in chip from clilogin.js.
    const signIn = window.consoleCliLogin ? window.consoleCliLogin.chips() : [];
    strip.hidden = backends.length === 0 && signIn.length === 0;
    const blocks = backends.map(backendBlock);
    icon.hidden = strip.hidden;
    icon.classList.toggle("alert", backends.some(tight) || signIn.length > 0);
    icon.classList.toggle("warn", signIn.length === 0 && backends.some(tight) && !backends.some(stopped));
    icon.title = shown ? L.hide : L.show;
    icon.setAttribute("aria-label", icon.title);
    icon.setAttribute("aria-expanded", String(shown));
    if (narrow.matches && document.documentElement.classList.contains("phone-compact")) {
      if (!shown) strip.hidden = true;
      const focused = document.activeElement?.classList.contains("u-toggle");
      const close = el("button", "u-toggle", "▴");
      close.type = "button";
      close.title = L.hide;
      close.setAttribute("aria-label", close.title);
      close.onclick = flip;
      strip.replaceChildren(...blocks, ...signIn, close);
      if (focused) close.focus();
      document.documentElement.style.setProperty("--usage-h", `${strip.hidden ? 0 : strip.offsetHeight}px`);
      return;
    }
    // A phone folds the strip to the default backend; sign-in chips stay, they need action, and so
    // does any other backend that is nearly or fully used up: it stays out, outlined, until it recovers.
    const def = window.ConsoleBackend && window.ConsoleBackend.defaultBackend();
    const fold = narrow.matches && backends.some((b) => b.backend !== def);
    const alert = backends.map((b) => fold && b.backend !== def && tight(b));
    const hidden = backends.filter((b, i) => b.backend !== def && !alert[i]).length;
    alert.forEach((on, i) => blocks[i].classList.toggle("alert", on));
    // One row only while the default stands alone; an alerting backend may take a row of its own.
    strip.classList.toggle("folded", fold && !open && !alert.includes(true));
    // Every render replaces the toggle; whoever was on it (keyboard, screen reader) stays on it.
    const focused = document.activeElement?.classList.contains("u-toggle");
    if (fold && (hidden > 0 || open)) {
      const toggle = el("button", "u-toggle", open ? "▴" : `+${hidden} ▾`);
      toggle.type = "button";
      toggle.title = open ? L.less : L.more;
      toggle.setAttribute("aria-label", open ? toggle.title : `+${hidden} ${toggle.title}`);
      toggle.setAttribute("aria-expanded", String(open));
      toggle.onclick = () => { open = !open; render(); };
      const shown = open ? blocks : blocks.filter((_, i) => backends[i].backend === def || alert[i]);
      strip.replaceChildren(...shown, ...signIn, toggle);
      if (focused) toggle.focus();
    } else {
      strip.replaceChildren(...blocks, ...signIn);
    }
    // Narrow screens overlay the nav and detail panes; they start below the strip.
    document.documentElement.style.setProperty("--usage-h", `${strip.hidden ? 0 : strip.offsetHeight}px`);
  }

  async function load() {
    const headers = { Accept: "application/json" };
    const token = localStorage.getItem("token");
    if (token) headers.Authorization = `Bearer ${token}`;
    try {
      const res = await window.ConsoleNet.fetch("/console/api/usage", { headers, credentials: "same-origin" });
      if (!res.ok) return; // 401 is the board's sign-in to handle; try again next poll
      data = await res.json();
      if (typeof data.now === "number") skew = data.now - Date.now() / 1000;
      render();
    } catch { /* offline: keep showing the last answer */ }
  }

  const tickRender = () => window.ConsolePress.released().then(render);
  let poll = setInterval(load, POLL_MS);
  let tick = setInterval(tickRender, TICK_MS);
  document.addEventListener("visibilitychange", () => {
    clearInterval(poll); clearInterval(tick);
    if (!document.hidden) { load(); poll = setInterval(load, POLL_MS); tick = setInterval(tickRender, TICK_MS); }
  });
  window.addEventListener("resize", render);
  // A new default folds the strip around it, even if it was expanded.
  window.addEventListener("console-defaults-change", () => { open = false; render(); });
  window.addEventListener("console-language-change", render);
  window.addEventListener("console-phone-compact-change", render);
  window.addEventListener("console-cli-login-change", render);
  load();
})();
