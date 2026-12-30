// How long opening the Console took, sent once per page load as one small record (#2532).
//
// Loaded first, so it sees every API call. The marks come from app.js and pageboard.js:
// board() when the first board answer arrived, drawn(view) when the first screen is up. A few
// seconds later — or when the page is closed before that — the numbers go to POST /timing.
// Calls are named by the route pattern the server put in Server-Timing, never by their address.
// Nothing here may disturb the page: every entry point swallows its own errors, and the record
// does not go through ConsoleNet, whose failures speak to the person.
"use strict";

window.ConsoleTiming = (() => {
  const API_PATH = "/console/api/";
  const SEND_AFTER_MS = 10000; // calls that were still running when the screen came up
  const PAINT_WAIT_MS = 500;   // a hidden tab gets no animation frame
  const MAX_MS = 600000;       // the server's limit: the computer slept
  const MAX_CALLS = 5;
  const marks = { board: null, drawn: null };
  let view = "", calls = [], finished = false, painting = false, observer = null;

  const safe = (work) => (...args) => { try { return work(...args); } catch { return undefined; } };
  const whole = (ms) => (Number.isFinite(ms) && ms >= 0 && ms <= MAX_MS ? Math.round(ms) : null);

  function collect(entries) {
    for (const entry of entries) {
      const url = new URL(entry.name, location.href);
      if (url.origin !== location.origin || !url.pathname.startsWith(API_PATH)) continue;
      const server = (entry.serverTiming || []).find((t) => t.name === "app");
      const ms = whole(entry.duration);
      if (server?.description && ms !== null) calls.push({ route: server.description, ms, server_ms: whole(server.duration) });
    }
    calls = calls.sort((a, b) => b.ms - a.ms).slice(0, MAX_CALLS);
  }

  function stop() {
    finished = true;
    observer?.disconnect();
  }

  function send() {
    if (finished) return;
    collect(observer?.takeRecords() || []);
    stop();
    const nav = performance.getEntriesByType("navigation")[0];
    const headers = { "Content-Type": "application/json", "X-Console-Request": "1" };
    const token = localStorage.getItem("token");
    if (token) headers.Authorization = `Bearer ${token}`;
    const body = JSON.stringify({ type: nav?.type || "", view: view || state.view || "",
      ttfb: whole(nav?.responseStart), ready: whole(nav?.domContentLoadedEventEnd || NaN),
      board: whole(marks.board ?? NaN), drawn: whole(marks.drawn ?? NaN), calls });
    // keepalive: the page may be closing.
    fetch(`${API_PATH}timing`, { method: "POST", headers, body, credentials: "same-origin", keepalive: true }).catch(() => {});
  }

  function board() {
    if (marks.board === null) marks.board = performance.now();
  }

  // The first call wins, and only once the board is there: "Loading…" is not a screen.
  function drawn(name) {
    if (painting || finished || marks.board === null) return;
    painting = true;
    view = name;
    const up = safe(() => {
      if (marks.drawn !== null) return;
      marks.drawn = performance.now();
      setTimeout(safe(send), SEND_AFTER_MS);
    });
    requestAnimationFrame(() => setTimeout(up, 0));
    setTimeout(up, PAINT_WAIT_MS);
  }

  safe(() => {
    observer = new PerformanceObserver(safe((list) => collect(list.getEntries())));
    observer.observe({ type: "resource", buffered: true });
  })();
  window.addEventListener("pagehide", safe(send));

  // skip(): somebody has to sign in first, and the time that takes is not the Console's.
  return { board: safe(board), drawn: safe(drawn), skip: safe(stop) };
})();
