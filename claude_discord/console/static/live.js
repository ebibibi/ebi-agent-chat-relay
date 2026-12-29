// Live view of a console conversation's running turn: tool activity, the answer as it
// streams, and a Stop button. Also turns delivered-file links into downloads that carry
// the console token. Server data reaches the page through textContent only.
"use strict";

(() => {
  const TICK_MS = 2000;
  // Nothing running and no answer due: the board's own poll (8 s) already reports a turn
  // that starts, so /live is asked only every IDLE_EVERY ticks instead of every 2 s.
  const IDLE_EVERY = 4;
  const FILES = "/console/api/files/";
  const L = new Proxy({
    en: { working: "Working…", download: "Download",
          failed: "Download failed" },
    ja: { working: "作業中…", download: "ダウンロード",
          failed: "ダウンロードできませんでした" },
  }, {get: (strings, key) => strings[document.documentElement.lang === "ja" ? "ja" : "en"][key]});
  const STATUS = { thinking: "💭", tool_read: "📖", tool_edit: "✏️", tool_command: "⌨️",
    tool_web: "🌐", tool_other: "🔧", hook: "🪝", compacting: "🗜️", stalled_soft: "⏳",
    stalled_hard: "⚠️" };

  const notConsole = new Set(); // items whose /live said 404: chat threads
  const wasRunning = new Set();
  let ticks = 0;
  let last = null; // { id, data } of the panel on screen, to redraw after a re-render
  let checked = null; // the item whose /live was last read, so a newly opened one is read at once

  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };

  // The panel lives in its own slot under the conversation, so it never covers the
  // messages it is reporting on. Open (the latest tool calls) unless folded to one line.
  let open = localStorage.getItem("liveOpen") !== "0", mobileOpen = false;

  function draw(id, data) {
    last = { id, data };
    const box = document.getElementById("live-slot");
    if (!box) return;
    const msgs = document.getElementById("msgs");
    const pinned = msgs && msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 80;
    const mobile = matchMedia("(max-width: 900px)").matches;
    const expanded = mobile ? mobileOpen : open;
    const live = data.live || {};
    const acts = live.activities || [];
    const latest = acts.length ? acts[acts.length - 1] : null;
    const head = el("div", "live-head");
    const toggle = el("button", "live-toggle");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", expanded ? "true" : "false");
    toggle.append(
      el("span", "live-caret", expanded ? "▾" : "▸"),
      el("span", "live-status", `${STATUS[live.status] || "⚙️"} ${L.working}`),
      el("span", "live-latest", !expanded && latest ? `${latest.title}${latest.detail ? " — " + latest.detail : ""}` : ""),
    );
    toggle.addEventListener("click", () => {
      if (mobile) mobileOpen = !mobileOpen;
      else {open = !open; localStorage.setItem("liveOpen", open ? "1" : "0");}
      if (last) draw(last.id, last.data);
    });
    head.append(toggle);
    if (live.can_stop) {
      head.append(window.ConsoleSlots.stopButton(id, false, "live-stop"));
    }
    const parts = [head];
    if (expanded) {
      const list = el("ul", "live-acts");
      for (const a of acts.slice(-6)) {
        const mark = a.done ? (a.ok ? "✓" : "✗") : "…";
        list.append(el("li", a.done ? "done" : "", `${mark} ${a.title}${a.detail ? " — " + a.detail : ""}`));
      }
      parts.push(list);
      if (live.draft) parts.push(el("div", "live-draft", live.draft));
    }
    const wrap = el("div", "live");
    wrap.id = "live";
    wrap.setAttribute("aria-live", "polite");
    wrap.replaceChildren(...parts);
    box.replaceChildren(wrap);
    // The panel changed height; a reader following the conversation stays at its end.
    if (pinned) msgs.scrollTop = msgs.scrollHeight;
  }

  function clear() {
    last = null;
    const box = document.getElementById("live-slot");
    if (box) box.replaceChildren();
  }

  // The human spoke last, or the conversation was opened before its first message was stored.
  // The relay's own notes (kind "activity") are not an answer.
  const answerDue = (id) => state.messagesFor === id &&
    !state.messages.filter((m) => m.kind !== "activity").pop()?.is_bot;

  // Whether the open item may have a turn under way or an answer still due.
  function busy(id, item) {
    return Boolean(item.running || item.queued || wasRunning.has(id) || answerDue(id));
  }

  async function tick() {
    ticks += 1;
    // A hidden tab shows nothing: no request until it is visible again.
    if (document.hidden) return;
    linkFiles();
    const id = state.open;
    const item = id ? state.byId.get(id) : null;
    if (!item || !item.thread_id || notConsole.has(id)) { clear(); return; }
    if (!busy(id, item) && ticks % IDLE_EVERY !== 0 && checked === id) return;
    let data;
    try { data = await api(`/items/${encodeURIComponent(id)}/live`); }
    catch (err) {
      if (String(err.message).includes("console conversation")) notConsole.add(id);
      return;
    }
    if (state.open !== id) return;
    checked = id;
    if (data.running || data.live) {
      wasRunning.add(id);
      draw(id, data);
      // Answers are stored as they are written; show them without waiting for the end.
      if (ticks % 2 === 0) loadMessages(id);
    } else {
      clear();
      // A turn can be too short for the board to have shown it running.
      if (wasRunning.delete(id)) { await backgroundRefresh(); loadMessages(id); }
      else if (answerDue(id)) loadMessages(id);
    }
  }

  // Delivered files: the link needs the console token, which a plain <a> cannot send.
  // Images get an inline thumbnail that opens a preview; everything else a download button.
  const IMAGE_TYPES = { png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif",
    webp: "image/webp", bmp: "image/bmp", avif: "image/avif", svg: "image/svg+xml" };
  const previews = new Map(); // href -> Promise<data: URL>, so a re-render does not refetch
  const fileName = (href) => decodeURIComponent(href.split("/").pop());
  const imageType = (href) => IMAGE_TYPES[(fileName(href).split(".").pop() || "").toLowerCase()];

  // Anything added to the messages after they rendered (file rows, a thumbnail that
  // finished loading) must neither pull a reader who was following away from the end
  // nor move the text someone further up is reading.
  function keepPinned(change) {
    // Anyone reading further up keeps the same line in view (holdReading in app.js).
    holdReading(change);
  }

  function linkFiles() { keepPinned(addFileRows); }
  function addFileRows() {
    for (const body of document.querySelectorAll(".msg .body:not([data-files])")) {
      body.setAttribute("data-files", "");
      const content = body.cloneNode(true);
      content.querySelectorAll(".file").forEach(node => node.remove());
      const links = [...body.querySelectorAll(`a[href^="${FILES}"]`)].map(a => a.getAttribute("href"));
      const found = links.length ? links : (content.textContent.match(/\/console\/api\/files\/\d+\/[0-9a-f]{32}\/[^\s)\]]+/g) || []);
      if (!found.length) continue;
      const row = el("div", "live-files");
      for (const href of new Set(found)) {
        if (/\.drawio$/i.test(href) && window.ConsoleDrawio) {
          const tile = window.ConsoleDrawio.attachment(href, fileName(href), state.open);
          if (tile) row.append(tile);
        }
        if (imageType(href)) row.append(thumbnail(href));
        const P = window.ConsolePreview;
        if (P && P.kind(fileName(href))) {
          const look = el("button", "btn", `👁 ${P.label} ${fileName(href)}`);
          look.type = "button";
          const attachments = [...new Set(found)].map(url => ({ filename: fileName(url), url }));
          look.addEventListener("click", () => P.open(fileName(href), () => fetchFile(href),
            () => download(href), { url: href, attachments }));
          row.append(look, P.copyButton(() => fetchFile(href)));
          const comments = window.ConsoleHtmlComments?.attachment(href, fileName(href));
          if (comments) look.after(comments);
        }
        const btn = el("button", "btn", `📎 ${L.download} ${fileName(href)}`);
        btn.type = "button";
        btn.addEventListener("click", () => download(href));
        row.append(btn);
      }
      body.after(row);
    }
  }

  async function fetchFile(href) {
    const headers = {};
    const token = localStorage.getItem("token");
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await window.ConsoleNet.fetch(href, { headers, credentials: "same-origin" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.blob();
  }

  // A data: URL, not a blob: one: the console's CSP allows img-src 'self' data: only.
  function previewUrl(href) {
    if (!previews.has(href)) {
      previews.set(href, fetchFile(href).then((blob) => new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(reader.error);
        // The server sends octet-stream; the extension says what the image is.
        reader.readAsDataURL(new Blob([blob], { type: imageType(href) }));
      })));
      previews.get(href).catch(() => previews.delete(href));
    }
    return previews.get(href);
  }

  function thumbnail(href) {
    const btn = el("button", "file-thumb");
    btn.type = "button";
    btn.title = fileName(href);
    btn.append(el("span", "file-thumb-wait", "🖼️"));
    previewUrl(href).then((url) => {
      const img = el("img");
      img.alt = fileName(href);
      img.src = url;
      // Decoded first, so the height is known when the end is re-pinned.
      img.decode().catch(() => {}).then(() => keepPinned(() => btn.replaceChildren(img)));
    }).catch(() => btn.replaceChildren(el("span", "file-thumb-wait", "⚠️")));
    btn.addEventListener("click", () => preview(href));
    return btn;
  }

  function preview(href) {
    lightbox(fileName(href), previewUrl(href), () => download(href));
  }

  // Full-window image preview. *src* is a URL or a promise of one; Esc or a click closes it.
  async function lightbox(name, src, onDownload) {
    const shade = el("div", "lightbox");
    const close = () => { shade.remove(); document.removeEventListener("keydown", onKey, true); };
    const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); close(); } };
    const bar = el("div", "lightbox-bar");
    bar.append(el("span", "lightbox-name", name));
    if (onDownload) {
      const save = el("button", "btn", `📎 ${L.download}`);
      save.type = "button";
      save.addEventListener("click", (e) => { e.stopPropagation(); onDownload(); });
      bar.append(save);
    }
    const x = el("button", "btn", "✕");
    x.type = "button";
    x.addEventListener("click", close);
    bar.append(x);
    const img = el("img", "lightbox-img");
    img.alt = name;
    img.addEventListener("click", (e) => e.stopPropagation());
    img.addEventListener("error", () => { close(); toast(L.failed); });
    shade.append(bar, img);
    shade.addEventListener("click", close);
    document.addEventListener("keydown", onKey, true);
    document.body.append(shade);
    try { img.src = await src; }
    catch (err) { close(); toast(`${L.failed}: ${err.message}`); }
  }
  window.ConsoleLightbox = lightbox;

  async function download(href) {
    try {
      const url = URL.createObjectURL(await fetchFile(href));
      const a = el("a");
      a.href = url;
      a.download = fileName(href);
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (err) { toast(`${L.failed}: ${err.message}`); }
  }

  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a) return;
    const href = a.getAttribute("href");
    if (!href || !href.startsWith(FILES)) return;
    e.preventDefault();
    // A phone cannot show a downloaded .drawio, so the link opens the editor like its tile.
    if (/\.drawio$/i.test(href) && window.ConsoleDrawio?.enabled()) window.ConsoleDrawio.open(decodeURIComponent(href), state.open);
    else if (imageType(href)) preview(href);
    else download(href);
  });

  // The board refresh rebuilds the detail pane; put the panel back at once rather than
  // letting it blink out until the next tick.
  const detail = document.getElementById("detail");
  if (detail) {
    new MutationObserver(() => {
      if (last && state.open === last.id && !document.getElementById("live")) draw(last.id, last.data);
      else if (last && state.open !== last.id) clear();
      linkFiles();
    }).observe(detail, { childList: true });
  }

  setInterval(tick, TICK_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) tick(); });
  window.ConsoleLive = { linkFiles };
})();
