// The editor and the SVG exporter live on the configured origin. Never mount an
// exported document in the Console DOM, even when animating one of its cells.
"use strict";
window.ConsoleDrawio = (() => {
  const ja = () => document.documentElement.lang === "ja";
  const tr = (jp, en) => ja() ? jp : en;
  const enabled = () => window.ConsoleDevPreview?.enabled("drawio");
  const read = (path, since = "") => api("/drawio?" + new URLSearchParams({ path, since }));
  const source = origin => origin + "/?embed=1&proto=json&spin=1&libraries=1&noExitBtn=1&noSaveBtn=0&saveAndExit=0&dark=1&lang=" + (ja() ? "ja" : "en");
  // Parse as inert XML. Native SVG/XHTML nodes would process style attributes
  // under the page CSP even in a detached document. Restore only in the image.
  const inert = xml => xml.replaceAll("http://www.w3.org/2000/svg", "urn:drawio:svg")
    .replaceAll("http://www.w3.org/1999/xhtml", "urn:drawio:html");
  const parse = xml => new DOMParser().parseFromString(inert(xml), "application/xml");
  const cells = doc => new Map([...doc.querySelectorAll("g[data-cell-id]")].map(g => [g.getAttribute("data-cell-id"), g]));
  const decode = data => parse(decodeURIComponent(data.split(",")[1]));
  // The Console is dark. WebKit ignores the <img> color-scheme inside an SVG image,
  // so pin the export's own light-dark() colors to dark.
  const dark = data => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(
    new TextDecoder().decode(Uint8Array.from(atob(data.split(",")[1]), c => c.charCodeAt(0)))
      .replace(/color-scheme:\s*light dark/, "color-scheme: dark"));
  const cache = new Map();
  let queue = Promise.resolve();
  // One settings read per page: switching the preview reloads the page.
  let settings;

  function connect(frame, origin, receive) {
    const send = msg => frame.contentWindow?.postMessage(JSON.stringify(msg), origin);
    function listener(e) {
      if (e.origin !== origin || e.source !== frame.contentWindow || typeof e.data !== "string") return;
      let msg;
      try { msg = JSON.parse(e.data); } catch { return; }
      if (msg?.event) receive(msg, send);
    }
    window.addEventListener("message", listener);
    frame.src = source(origin);
    return () => window.removeEventListener("message", listener);
  }

  // Serialize offscreen exports to avoid starting many editors on a long thread.
  function render(doc) {
    if (cache.has(doc.revision)) return cache.get(doc.revision);
    const result = queue.then(() => new Promise((resolve, reject) => {
      const frame = h("iframe", { class: "dio-export", title: "SVG", inert: true });
      const timeout = setTimeout(() => { finish(); reject(new Error("SVG timeout")); }, 25000);
      const disconnect = connect(frame, doc.origin, (m, send) => {
        if (m.event === "init") send({ action: "load", xml: doc.xml });
        if (m.event === "load") send({ action: "export", format: "svg" });
        if (m.event === "export" && /^data:image\/svg\+xml;base64,/.test(m.data)) {
          finish();
          resolve(dark(m.data));
        }
      });
      function finish() { clearTimeout(timeout); disconnect(); frame.remove(); }
      document.body.append(frame);
    }));
    queue = result.catch(() => cache.delete(doc.revision));
    cache.set(doc.revision, result);
    if (cache.size > 16) cache.delete(cache.keys().next().value);
    return result;
  }

  // draw.io exports absolute coordinates with a tight crop. Use each visible
  // cell's first painted point, including path-based cloud icons.
  function point(group) {
    const shape = group.querySelector("rect,ellipse,path,image,foreignObject,text,circle");
    if (!shape) return null;
    if (shape.hasAttribute("d")) return shape.getAttribute("d").match(/-?\d+(?:\.\d+)?/g)?.slice(0, 2).map(Number);
    return ["x", "y"].map(axis => parseFloat(shape.getAttribute(axis) || shape.getAttribute("c" + axis) || "0"));
  }

  function transition(before, after) {
    const old = cells(decode(before)), next = decode(after), fresh = cells(next);
    function animate(g, from, to, move = false) {
      const a = next.createElementNS("urn:drawio:svg", move ? "animateTransform" : "animate");
      const attrs = { attributeName: move ? "transform" : "opacity", from, to, dur: "1.6s", fill: "freeze",
        calcMode: "spline", keyTimes: "0;1", keySplines: ".35 0 .2 1" };
      if (move) attrs.type = "translate";
      for (const [k, v] of Object.entries(attrs)) a.setAttribute(k, v);
      g.append(a);
    }
    for (const [id, g] of fresh) {
      if (g.querySelector("[data-cell-id]")) continue;
      const prev = old.get(id);
      if (!prev) { animate(g, 0, 1); continue; }
      const a = point(prev), b = point(g);
      if (a?.length === 2 && b?.length === 2) animate(g, (a[0]-b[0]) + " " + (a[1]-b[1]), "0 0", true);
    }
    for (const [id, g] of old) {
      if (fresh.has(id) || g.querySelector("[data-cell-id]")) continue;
      const removed = next.importNode(g, true);
      next.documentElement.append(removed);
      animate(removed, 1, 0);
    }
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(new XMLSerializer().serializeToString(next)
      .replaceAll("urn:drawio:svg", "http://www.w3.org/2000/svg")
      .replaceAll("urn:drawio:html", "http://www.w3.org/1999/xhtml"));
  }

  // Discord CDN attachments are immutable. Make a Console copy only on
  // explicit request and remember its URL without the CDN signature.
  function attachment(url, name, item) {
    if (!/\.drawio$/i.test(name || "")) return null;
    // A deep link can draw the transcript before the preview settings arrive.
    if (!enabled()) {
      const slot = h("span", { hidden: true });
      (settings ||= window.ConsoleDevPreview.load().catch(() => {})).then(() => {
        if (enabled() && slot.isConnected) slot.replaceWith(attachment(url, name, item) || "");
        else slot.remove();
      });
      return slot;
    }
    let target;
    try { target = new URL(url, location.href); } catch { return null; }
    if (target.origin === location.origin && target.pathname.startsWith("/console/api/files/")) {
      try { return tile(decodeURIComponent(target.pathname), item); } catch { return null; }
    }
    if (target.origin !== "https://cdn.discordapp.com" || !target.pathname.startsWith("/attachments/")) return null;
    const key = "drawio-copy:" + target.pathname;
    const existing = localStorage.getItem(key);
    if (existing) return tile(existing, item);
    const button = h("button", { type: "button", class: "btn", text: tr("コピーを編集", "Edit a copy"), onclick: async () => {
      button.disabled = true;
      try {
        const blob = await window.ConsolePreview.fetchBlob(url);
        if (blob.size > 2000000) throw new Error(tr("図が大きすぎます", "Diagram too large"));
        const copy = decodeURIComponent(await window.ConsolePaste.upload(new File([blob], name)));
        localStorage.setItem(key, copy);
        button.replaceWith(tile(copy, item));
        await open(copy, item);
      } catch (e) { toast(e.message); button.disabled = false; }
    } });
    return button;
  }

  function tile(path, item) {
    if (!enabled() || !/\.drawio$/i.test(path)) return null;
    const name = path.split("/").pop();
    const btn = h("button", { class: "btn dio-tile", type: "button", text: "✎ " + name,
      onclick: () => open(path, item) });
    async function refresh() {
      try {
        const src = await render(await read(path));
        btn.replaceChildren(h("img", { src, alt: name }), "✎ " + name);
      } catch { /* Opening the editor still works if export failed. */ }
    }
    btn.dataset.diagram = path;
    btn.addEventListener("diagram-change", refresh);
    refresh();
    return btn;
  }

  async function open(path, item = state.open, onClose = () => {}) {
    if (!enabled() || document.querySelector(".dio-dialog")) return;
    let doc;
    try { doc = await read(path); } catch (e) { toast(e.message); onClose(); return; }
    if (document.querySelector(".dio-dialog")) return;
    let dirty = false, saving = false, waiting = null, busy = false, changes = 0, closed = false;
    const frame = h("iframe", { title: "draw.io" });
    const info = h("span", { role: "status", text: path.split("/").pop() });
    const stage = h("div", { class: "dio-stage" }, frame);
    const whole = () => h("option", { value: "", text: tr("図全体", "Diagram") });
    const select = h("select", { "aria-label": tr("対象", "Target") }, whole());
    // Like every Console text box: Enter is a newline, Ctrl/Cmd+Enter sends.
    const input = h("textarea", { rows: 1, placeholder: tr("AI に変更を依頼", "Ask AI for a change"), required: true,
      onkeydown: e => { if (isSendKey(e)) { e.preventDefault(); form.requestSubmit(); } } });
    const submit = h("button", { class: "btn", text: tr("送信", "Send") });
    const form = h("form", { onsubmit: comment }, select, input, submit);
    // The thread beside the diagram is the Console's own detail pane, borrowed
    // while the dialog is open so replies, live status and polling keep working.
    // A popped-out window only ever holds its own thread, so another one's diagram gets no panel.
    const elsewhere = window.ConsoleSolo.active() && window.ConsoleSolo.id() !== item;
    const pane = item && !elsewhere ? document.getElementById("detail") : null;
    const home = pane && [pane.parentNode, pane.nextSibling];
    let previous;
    const side = h("aside", { class: "dio-side", hidden: true, "aria-label": tr("スレッド", "Thread") });
    const toggle = pane && h("button", { class: "btn", type: "button", "aria-expanded": "false",
      text: tr("スレッド", "Thread"), onclick: () => showThread(side.hidden) });
    // Moving an element resets its scrolling: go back to the message that was at the top.
    function movePane(move) {
      const top = () => document.getElementById("msgs")?.getBoundingClientRect().top;
      const at = top();
      const reading = at === undefined ? null
        : [...document.getElementById("msgs").children].find(n => n.getBoundingClientRect().bottom > at);
      const offset = reading && reading.getBoundingClientRect().top - at;
      move();
      if (reading) document.getElementById("msgs").scrollTop += reading.getBoundingClientRect().top - top() - offset;
    }
    function showThread(on) {
      if (!pane) return;
      // Opened from elsewhere (notes, a family file): show this thread, put the old one back on close.
      if (on && state.open !== item) { previous ??= [state.open]; openItem(item); }
      if (on && pane.parentNode !== side) movePane(() => side.append(pane));
      side.hidden = !on;
      toggle.setAttribute("aria-expanded", String(on));
      const msgs = on && document.getElementById("msgs");
      if (msgs) msgs.scrollTop = msgs.scrollHeight;
    }
    // A modal dialog hides what the borrowed pane puts on <body> (toasts, menus,
    // previews). Lift those into the dialog and hand them back on close.
    // After the pane's own menus had their turn, Escape stops here instead of closing the thread.
    side.addEventListener("keydown", e => {
      if (e.key === "Escape" && !e.target.matches("input, textarea, select")) e.stopPropagation();
    });
    const lifted = new Set();
    const OVERLAY = "[role=dialog], [role=menu], .help, .lightbox";
    function raise(n) { lifted.add(n); dialog.append(n); }
    const lift = new MutationObserver(records => {
      for (const r of records) for (const n of r.addedNodes) {
        if (n.nodeType !== 1 || n.parentNode !== document.body || n.matches("dialog, iframe, script, [popover]")) continue;
        raise(n);
      }
    });
    // Some panels (the note viewer) are built once and only hidden, so no node is added when
    // they show again. The ones already on screen stay below until a link asks for them.
    const waiters = hidden => [...document.body.children].filter(n =>
      n.matches(OVERLAY) && !n.matches("dialog") && n.hidden === hidden);
    function onHash() {
      if (/^#note\//.test(location.hash) && !/\.drawio$/i.test(location.hash)) waiters(false).forEach(raise);
    }
    // Escape belongs to what has the focus: in the thread or a panel above the diagram it must
    // not close the diagram, and on the diagram it must not also close the thread (app.js).
    function onEscape(e) {
      if (e.key !== "Escape" || e.isComposing) return;
      const other = e.target.closest?.("dialog");
      if (other && other !== dialog) return;
      const above = [...lifted].some(n => n.parentNode === dialog && !n.hidden && n.matches(OVERLAY));
      if (above) { e.preventDefault(); return; }
      if (side.contains(e.target)) { e.preventDefault(); return; }
      if (!e.target.matches("input, textarea, select")) e.stopPropagation();
    }
    const dialog = h("dialog", { class: "dio-dialog", "aria-label": "draw.io" },
      h("header", {}, info, toggle, h("button", { class: "btn", text: tr("閉じる", "Close"), onclick: close })),
      h("div", { class: "dio-body" },
        h("div", { class: "dio-main" }, stage,
          item ? form : h("span", { text: tr("AI への依頼はスレッドから図を開いてください", "Open from a thread to comment") })),
        side));
    function refresh() {
      document.querySelectorAll(".dio-tile").forEach(btn => {
        if (btn.dataset.diagram === path) btn.dispatchEvent(new Event("diagram-change"));
      });
      const current = doc;
      render(current).then(src => {
        if (doc !== current || closed) return;
        // Swap the list in one go and keep the choice: a request must not lose its target.
        const chosen = select.value;
        const options = [whole()];
        for (const [id, g] of cells(decode(src))) {
          if (g.querySelector("[data-cell-id]")) continue;
          const label = g.querySelector("foreignObject,text")?.textContent.trim().slice(0, 48);
          options.push(h("option", { value: id, text: label ? label + " · " + id : id }));
        }
        select.replaceChildren(...options);
        if (options.some(o => o.value === chosen)) select.value = chosen;
        else info.textContent = tr("選んでいた図形がなくなりました。対象は図全体です", "The chosen shape is gone. The target is now the whole diagram");
      }).catch(e => { info.textContent = e.message; });
    }
    async function comment(e) {
      e.preventDefault();
      if (!input.value.trim() || submit.disabled) return;
      if (dirty || saving) { info.textContent = tr("先に図を保存してください", "Save the diagram first"); return; }
      submit.disabled = true;
      const text = "Edit the existing draw.io XML in place. Preserve unchanged cell IDs.\n" +
        JSON.stringify({ file: doc.file, cellId: select.value || null, revision: doc.revision }) + "\n" + input.value;
      try {
        await api("/items/" + encodeURIComponent(item) + "/reply", { method: "POST", body: { text } });
        input.value = "";
        info.textContent = tr("依頼を送信しました", "Request sent");
        showThread(true);
        setTimeout(() => state.open === item && loadMessages(item), 1500);
      } catch (err) { info.textContent = err.message; }
      finally { submit.disabled = false; }
    }
    const conflict = () => { info.textContent = tr("別の版があります。編集中の図を保持しています", "New version on disk. Local edits retained."); };
    const load = () => frame.contentWindow.postMessage(JSON.stringify({ action: "load", xml: doc.xml, autosave: 1 }), doc.origin);
    const disconnect = connect(frame, doc.origin, async m => {
      if (m.event === "init") load();
      if (m.event === "exit") close();
      if (m.event === "autosave") { dirty = true; changes++; }
      if (m.event !== "save") return;
      waiting = { xml: m.xml, version: changes };
      if (saving) return; // written after the save in flight; only the newest one matters
      saving = dirty = true;
      try {
        while (waiting) {
          const { xml, version } = waiting;
          waiting = null;
          doc = await api("/drawio", { method: "POST", body: { path, revision: doc.revision, xml } });
          dirty = changes !== version;
        }
        info.textContent = tr("保存しました", "Saved");
        refresh();
      } catch (err) { if (err.status === 409) conflict(); else info.textContent = err.message; dirty = true; }
      finally { saving = false; waiting = null; }
    });
    async function poll() {
      if (busy || saving || closed || document.hidden) return;
      busy = true;
      const prev = doc;
      try {
        const next = await read(path, prev.revision);
        if (!next.xml || prev !== doc || closed) return;
        if (dirty || saving) return conflict();
        let src;
        if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
          try { src = transition(await render(prev), await render(next)); } catch { /* reload without motion */ }
        }
        if (prev !== doc || closed) return;
        if (dirty || saving) return conflict();
        doc = next;
        if (src) {
          const image = h("img", { class: "dio-motion", src, alt: tr("図の変更", "Diagram changes") });
          stage.append(image);
          setTimeout(() => image.remove(), 2300);
        }
        load();
        refresh();
        info.textContent = tr("図が更新されました", "Diagram updated");
      } catch (e) { info.textContent = e.message; }
      finally { busy = false; }
    }
    const timer = setInterval(poll, 2500);
    function beforeUnload(e) {
      if (dirty || saving) { e.preventDefault(); e.returnValue = true; }
    }
    window.addEventListener("beforeunload", beforeUnload);
    function close() {
      if (saving || (dirty && !confirm(tr("保存していない変更を破棄しますか？", "Discard unsaved changes?")))) return;
      closed = true;
      clearInterval(timer);
      window.removeEventListener("beforeunload", beforeUnload);
      disconnect();
      lift.disconnect();
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("keydown", onEscape, true);
      side.hidden = false; // a folded pane has no position to read
      if (pane?.parentNode === side) movePane(() => home[0].insertBefore(pane, home[1]));
      dialog.close();
      for (const n of lifted) if (n.parentNode === dialog) document.body.append(n);
      if (previous) { if (previous[0]) openItem(previous[0]); else closeItem(); }
      dialog.remove();
      onClose();
    }
    dialog.oncancel = e => { e.preventDefault(); close(); };
    document.body.append(dialog);
    dialog.showModal();
    waiters(true).forEach(raise);
    lift.observe(document.body, { childList: true });
    window.addEventListener("hashchange", onHash);
    window.addEventListener("keydown", onEscape, true);
    refresh();
  }
  return { open, tile, attachment, enabled };
})();
