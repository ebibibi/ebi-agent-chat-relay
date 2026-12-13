// Attach files to a reply: paste them, drop them on the reply box, or pick them with the 📎
// button. Each file uploads at once and waits above the box — an image as a thumbnail, any
// other file as a named chip with its size; the reply then names the uploads, and the agent
// receives a local path it can open. Loaded before app.js, which calls attach() for the reply
// box and button() for the 📎 next to Send.
"use strict";

window.ConsolePaste = (() => {
  const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
  const MAX_IMAGE = 10 * 1024 * 1024;
  const MAX_FILE = 50 * 1024 * 1024;
  const MAX_COUNT = 10;
  const pending = new Map(); // item id -> [{ url, name, size, preview }]
  // item id -> its tray elements. A list, not one: the secretary redraws a card while its
  // reply box keeps the focus and keeps the old card on screen, so the tray built for the
  // redraw may never be shown. Every tray of the id is drawn; detached ones are pruned.
  const trays = new Map();
  const SHOWN = 3; // past SHOWN + 1 files the tray folds the rest into a "+N" toggle
  const open = new Set(); // item ids whose folded files are shown

  const list = (id) => pending.get(id) || [];
  const isImage = (file) => IMAGE_TYPES.includes(file.type);

  function sizeText(n) {
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`;
    return `${(n / 1024 / 1024).toFixed(1)} MB`;
  }

  async function upload(file) {
    const headers = { "X-Console-Request": "1", "Content-Type": file.type || "application/octet-stream" };
    // A pasted screenshot is always called "image.png"; let the server name it by time instead.
    if (file.name && !(isImage(file) && /^image\.\w+$/.test(file.name))) headers["X-Filename"] = encodeURIComponent(file.name);
    const token = localStorage.getItem("token");
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await window.ConsoleNet.fetch("/console/api/uploads", { method: "POST", headers, body: file, credentials: "same-origin" });
    let data = null;
    try { data = await res.json(); } catch { /* empty body */ }
    if (!res.ok) throw new Error((data && data.error) || `HTTP ${res.status}`);
    return data.url;
  }

  // A data: URL for the thumbnail: the CSP allows img-src 'self' data: (not blob:).
  const readPreview = (file) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });

  // A panel can be replaced while the preview is being read or a batch is uploading.
  // Cancel the rest of that batch on clear, even if the next panel reuses the key.
  const batches = new Map();
  async function add(id, files) {
    const batch = batches.get(id) || { count: 0 };
    batches.set(id, batch);
    batch.count++;
    try { await addFiles(id, files, batch); }
    finally {
      if (!--batch.count && batches.get(id) === batch) batches.delete(id);
    }
  }

  async function addFiles(id, files, batch) {
    for (const file of files) {
      if (batches.get(id) !== batch) return;
      if (list(id).length >= MAX_COUNT) { toast(T.attach_many(MAX_COUNT)); break; }
      const limit = isImage(file) ? MAX_IMAGE : MAX_FILE;
      if (!file.size) { toast(`${T.attach_failed}: ${file.name || ""} (0 B)`); continue; }
      if (file.size > limit) { toast(T.attach_big(file.name, sizeText(limit))); continue; }
      const entry = { url: null, name: file.name || "file", size: file.size,
        preview: isImage(file) ? await readPreview(file) : null };
      if (batches.get(id) !== batch) return;
      pending.set(id, [...list(id), entry]);
      draw(id);
      try { entry.url = await upload(file); }
      catch (err) {
        if (batches.get(id) !== batch) return;
        pending.set(id, list(id).filter((e) => e !== entry));
        toast(`${T.attach_failed}: ${err.message}`);
      }
      draw(id);
    }
  }

  function draw(id) {
    for (const tray of trays.get(id) || []) drawTray(id, tray);
  }

  function drawTray(id, tray) {
    const items = list(id);
    const fold = items.length > SHOWN + 1;
    if (!fold) open.delete(id);
    tray.hidden = !items.length;
    tray.classList.toggle("folded", fold && !open.has(id));
    const shown = fold && !open.has(id) ? items.slice(0, SHOWN) : items;
    const chips = shown.map((entry) => {
      const remove = h("button", { class: "paste-x", type: "button", "aria-label": "remove", text: "✕",
        onclick: () => { pending.set(id, list(id).filter((e) => e !== entry)); draw(id); } });
      if (entry.preview) {
        return h("div", { class: "paste-item" + (entry.url ? "" : " busy"), title: entry.name },
          h("img", { src: entry.preview, alt: entry.name }), remove);
      }
      return h("div", { class: "paste-file" + (entry.url ? "" : " busy"), title: entry.name },
        h("span", { class: "paste-name", text: `📄 ${entry.name}` }),
        h("span", { class: "dim", text: sizeText(entry.size) }), remove);
    });
    const box = h("div", { class: "paste-chips" }, ...chips);
    if (!fold) { tray.replaceChildren(box); return; }
    // Beside the chips, not among them, so scrolling them never hides it.
    const hidden = items.slice(SHOWN);
    const label = open.has(id) ? T.attach_less : T.attach_more(items.length);
    tray.replaceChildren(box, h("button", { class: "paste-more" + (!open.has(id) && hidden.some((e) => !e.url) ? " busy" : ""),
      type: "button", title: label, "aria-label": label, "aria-expanded": String(open.has(id)),
      text: open.has(id) ? "−" : `+${hidden.length}`,
      onclick: () => { if (!open.delete(id)) open.add(id); draw(id); } }));
  }

  const filesOf = (items) => [...(items || [])]
    .filter((i) => i.kind === "file").map((i) => i.getAsFile()).filter(Boolean);

  // Wire the reply box of item *id*; *trayEl* shows what is waiting to be sent.
  function attach(box, id, trayEl) {
    trays.set(id, [...(trays.get(id) || []).filter((t) => t.isConnected), trayEl]);
    draw(id);
    box.addEventListener("paste", (e) => {
      const files = filesOf(e.clipboardData && e.clipboardData.items);
      if (!files.length) return; // plain text pastes as usual
      e.preventDefault();
      add(id, files);
    });
    const form = box.form || box;
    form.addEventListener("dragover", (e) => {
      if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) { e.preventDefault(); form.classList.add("dropping"); }
    });
    form.addEventListener("dragleave", () => form.classList.remove("dropping"));
    form.addEventListener("drop", (e) => {
      form.classList.remove("dropping");
      const files = [...((e.dataTransfer && e.dataTransfer.files) || [])];
      if (!files.length) return;
      e.preventDefault();
      add(id, files);
    });
  }

  // The 📎 button: opens the file picker (several files at once) for item *id*.
  function button(id) {
    const input = h("input", { type: "file", multiple: true, hidden: true,
      onchange: (e) => { add(id, [...e.target.files]); e.target.value = ""; } });
    return h("span", { class: "attach-wrap" }, input,
      h("button", { class: "btn attach", type: "button", title: T.attach_hint, "aria-label": T.attach_hint,
        onclick: () => input.click(), text: "📎" }));
  }

  // Uploaded URLs ready to send; null while one is still uploading.
  function ready(id) {
    if (batches.has(id)) return null;
    const items = list(id);
    return items.some((e) => !e.url) ? null : items.map((e) => e.url);
  }
  function clear(id) { batches.delete(id); pending.delete(id); open.delete(id); draw(id); }

  // Upload before sending JSON: long Unicode messages can exceed its byte limit too.
  async function prepareText(text, files) {
    if (text.length <= 4000) return { text, files };
    if (files.length >= MAX_COUNT) throw new Error(T.attach_many(MAX_COUNT));
    const file = new File([text], "message.txt", { type: "text/plain;charset=utf-8" });
    if (file.size > MAX_FILE) throw new Error(T.attach_big(file.name, sizeText(MAX_FILE)));
    const url = await upload(file);
    return {
      text: "Read message.txt for the full user message and respond to it.",
      files: [...files, url],
    };
  }

  return { attach, button, ready, clear, prepareText };
})();
