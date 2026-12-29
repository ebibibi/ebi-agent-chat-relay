// Read any Ebi Workspace note the way Obsidian shows it, and follow its links.
// Route: #note/<vault-relative path>. Back/forward are the browser's own history.
// Rendering: markdown-it (html off) with small Obsidian plugins — front matter as a properties
// table, [[wikilinks]] (resolved by the server like Obsidian), ![[embeds]] for images and one
// level of notes, > [!callouts], task checkboxes — then DOMPurify, returned as a DOM fragment
// (never innerHTML). Both libraries are vendored single files loaded on first use only.
// Excluded notes are invisible here: the server answers for them exactly like a missing note.
"use strict";

window.ConsoleNotes = (() => {
  const PREFIX = "#note/";
  let libs = null;
  let md = null;
  let panel = null;
  let current = null; // {path, text, links, ...}
  let target = null; // {path, line}: the line the note was opened for: marked, and where editing starts
  let returnHash = "";
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    back: "← 戻る", forward: "進む →", close: "閉じる", backlinks: "🔗 このノートへのリンク", none: "なし",
    loading: "読み込み中…", missing: "ノートが見つかりません（存在しないか、表示しない設定です）", unresolved: "リンク先のノートがありません",
    properties: "プロパティ", ambiguous: "同名のノートが複数あります", copy: "パスをコピー", copied: "パスをコピーしました", edit: "✏️ 編集",
    updated: (n) => `✨ 更新された所 ${n} か所を見る`,
  } : {
    back: "← Back", forward: "Forward →", close: "Close", backlinks: "🔗 Linked from", none: "None",
    loading: "Loading…", missing: "Note not found (missing, or hidden by your settings)", unresolved: "No note with that name",
    properties: "Properties", ambiguous: "Several notes share this name", copy: "Copy path", copied: "Path copied", edit: "✏️ Edit",
    updated: (n) => `✨ Show the ${n} updated part${n === 1 ? "" : "s"}`,
  };

  // -- libraries ------------------------------------------------------------------------
  function load(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src; s.onload = resolve; s.onerror = () => reject(new Error(`could not load ${src}`));
      document.head.append(s);
    });
  }
  function ensureLibs() {
    libs ||= Promise.all([load("/static/vendor-markdown-it.min.js"), load("/static/vendor-purify.min.js")])
      .then(() => { md = build(); });
    return libs;
  }

  const fileUrl = (path) => `/console/api/workspace/file?path=${encodeURIComponent(path)}`;
  const noteHref = (path) => PREFIX + path.split("/").map(encodeURIComponent).join("/");
  const IMAGE = /\.(png|jpe?g|gif|webp)$/i;

  // Where an image the open note embeds is served from: ![[name.png]] by the server's link
  // resolution, ![alt](path) relative to the note's folder (as Obsidian reads it). Web images
  // pass through for the CSP to decide; anything else (or a path above the vault) is null.
  function imageUrl(src, wikilink = false) {
    const raw = String(src || "").trim();
    if (!raw) return null;
    if (wikilink) {
      const resolved = current && current.links ? current.links[raw] : undefined;
      if (resolved) return IMAGE.test(resolved) ? fileUrl(resolved) : null;
    } else if (/^(https?:|data:image\/)/i.test(raw)) {
      return raw;
    }
    if (/^[a-z][\w+.-]*:/i.test(raw) || raw.startsWith("//")) return null;
    let rel = raw.split(/[?#]/)[0];
    try { rel = decodeURIComponent(rel); } catch { /* keep it as written */ }
    if (!IMAGE.test(rel)) return null;
    const parts = rel.startsWith("/") || !current ? [] : current.path.split("/").slice(0, -1);
    for (const part of rel.split("/")) {
      if (!part || part === ".") continue;
      if (part !== "..") parts.push(part);
      else if (!parts.pop()) return null;
    }
    return fileUrl(parts.join("/"));
  }

  function build() {
    const m = window.markdownit({ html: false, linkify: true, breaks: true, typographer: false });
    const cjkLetter = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}\p{Script=Bopomofo}]/u;
    const cjkWord = value => cjkLetter.test(value);
    const charAt = (value, index) => {
      const point = value.codePointAt(index);
      return point === undefined ? "" : String.fromCodePoint(point);
    };
    const charBefore = (value, index) => {
      const last = value.charCodeAt(index - 1);
      const previous = value.charCodeAt(index - 2);
      return last >= 0xdc00 && last <= 0xdfff && previous >= 0xd800 && previous <= 0xdbff
        ? value.slice(index - 2, index)
        : value.slice(index - 1, index);
    };
    m.inline.ruler.before("emphasis", "cjk_strong", (state, silent) => {
      const start = state.pos;
      if (state.src.slice(start, start + 2) !== "**") return false;
      const match = /^\*\*([^*\\\n]+?)\*\*/.exec(state.src.slice(start, state.posMax));
      if (!match || /^\s|\s$/u.test(match[1]) || !cjkWord(match[1])) return false;
      const previous = charBefore(state.src, start);
      const next = charAt(state.src, start + match[0].length);
      const first = charAt(match[1], 0);
      const last = charBefore(match[1], match[1].length);
      if (!((cjkWord(previous) && /\p{L}/u.test(first)) ||
            (cjkWord(next) && /\p{L}/u.test(last)))) return false;
      if (silent) return true;

      const oldPosMax = state.posMax;
      state.push("strong_open", "strong", 1);
      state.pos = start + 2;
      state.posMax = start + match[0].length - 2;
      state.md.inline.tokenize(state);
      state.pos = start + match[0].length;
      state.posMax = oldPosMax;
      state.push("strong_close", "strong", -1);
      return true;
    });
    const esc = m.utils.escapeHtml;

    // [[target#heading|alias]] and ![[embed]]
    m.inline.ruler.before("link", "wikilink", (state, silent) => {
      const src = state.src;
      let at = state.pos;
      const embed = src.charCodeAt(at) === 0x21; // !
      if (embed) at += 1;
      if (src.slice(at, at + 2) !== "[[") return false;
      const end = src.indexOf("]]", at + 2);
      if (end < 0) return false;
      const raw = src.slice(at + 2, end);
      if (!raw || raw.includes("\n") || raw.includes("[[")) return false;
      if (!silent) {
        const token = state.push("wikilink", "", 0);
        token.meta = { raw, embed };
      }
      state.pos = end + 2;
      return true;
    });
    m.renderer.rules.wikilink = (tokens, idx) => {
      const { raw, embed } = tokens[idx].meta;
      const [left, alias] = raw.split("|");
      const target = left.split("#")[0].split("^")[0].trim();
      const label = alias || left.trim();
      const resolved = current && current.links ? current.links[target] : undefined;
      if (embed && resolved && IMAGE.test(resolved)) {
        return `<img class="note-img" alt="${esc(label)}" src="${esc(fileUrl(resolved))}">`;
      }
      if (embed && resolved && /\.md$/i.test(resolved)) {
        return `<div class="note-embed" data-embed="${esc(resolved)}"></div>`;
      }
      if (window.ConsoleDrawio?.enabled() && /\.drawio$/i.test(target)) {
        const base = current?.path.split("/").slice(0, -1) || [];
        const diagram = resolved || (target.includes("/") ? target : [...base, target].join("/"));
        return `<a href="${esc(noteHref(diagram))}">${esc(label)}</a>`;
      }
      const cls = resolved ? "wikilink" : "wikilink unresolved";
      const href = resolved ? noteHref(resolved) : "#";
      const heading = left.includes("#") ? ` data-heading="${esc(left.split("#")[1])}"` : "";
      return `<a class="${cls}" href="${esc(href)}" data-target="${esc(target)}"${heading}>${esc(label)}</a>`;
    };

    // ![alt](relative.png) → the vault file next to the note
    m.renderer.rules.image = (tokens, idx) => {
      const token = tokens[idx];
      const src = imageUrl(token.attrGet("src"));
      const alt = token.children ? m.renderer.renderInlineAsText(token.children, m.options, {}) : token.content;
      return src ? `<img class="note-img" alt="${esc(alt)}" src="${esc(src)}">` : `<span class="note-img-missing">${esc(alt)}</span>`;
    };

    // - [ ] task / - [x] done → a read-only checkbox
    m.core.ruler.after("inline", "tasks", (state) => {
      for (const token of state.tokens) {
        if (token.type !== "inline" || !token.children || !token.children.length) continue;
        const first = token.children[0];
        const match = first.type === "text" && /^\[([ xX])\]\s/.exec(first.content);
        if (!match) continue;
        first.content = first.content.slice(match[0].length);
        const box = new state.Token("html_inline", "", 0);
        box.content = `<input type="checkbox" disabled${match[1] === " " ? "" : " checked"}> `;
        token.children.unshift(box);
      }
    });

    // > [!type] Title → a callout box
    m.core.ruler.after("inline", "callouts", (state) => {
      const tokens = state.tokens;
      for (let i = 0; i < tokens.length; i += 1) {
        if (tokens[i].type !== "blockquote_open") continue;
        const inline = tokens[i + 2];
        if (!inline || inline.type !== "inline") continue;
        const match = /^\[!([\w-]+)\]([+-]?)[ \t]*([^\n]*)/.exec(inline.content);
        if (!match) continue;
        const type = match[1].toLowerCase();
        tokens[i].attrJoin("class", `callout callout-${type}`);
        const title = new state.Token("html_inline", "", 0);
        title.content = `<span class="callout-title">${esc(match[3] || match[1])}</span>`;
        const rest = inline.children.slice(1);
        const firstText = inline.children[0];
        const lines = firstText && firstText.type === "text" ? firstText.content.split("\n") : [];
        // Drop the marker line; keep anything after a soft break on the same paragraph.
        const keep = rest.length && rest[0].type === "softbreak" ? rest.slice(1) : rest;
        if (lines.length > 1) firstText.content = lines.slice(1).join("\n");
        inline.children = lines.length > 1 ? [title, firstText, ...keep] : [title, ...keep];
      }
    });
    // Block elements carry their first source line (1-based, counting front matter) so the
    // editor can keep its preview scrolled to the same place.
    m.core.ruler.push("source_line", (state) => {
      const offset = state.env.lineOffset || 0;
      for (const token of state.tokens) {
        if (token.map && token.block && token.nesting !== -1) token.attrSet("data-line", String(token.map[0] + 1 + offset));
      }
    });
    return m;
  }

  // -- front matter -------------------------------------------------------------------------
  function split(text) {
    const match = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/.exec(text);
    if (!match) return { props: [], body: text };
    const props = [];
    for (const line of match[1].split(/\r?\n/)) {
      const kv = /^([\w\-ぁ-んァ-ヶ一-龠]+)\s*:\s*(.*)$/.exec(line);
      if (kv) props.push([kv[1], kv[2]]);
      else if (props.length && /^\s+-\s+/.test(line)) props[props.length - 1][1] += ` ${line.trim()}`;
    }
    return { props, body: text.slice(match[0].length) };
  }

  function render(text) {
    const { props, body } = split(text);
    const lineOffset = text.slice(0, text.length - body.length).split("\n").length - 1;
    const html = md.render(body, { lineOffset });
    const fragment = window.DOMPurify.sanitize(html, {
      RETURN_DOM_FRAGMENT: true,
      ADD_ATTR: ["data-target", "data-embed", "data-heading", "data-line"],
      FORBID_TAGS: ["style", "form", "iframe", "object", "embed"],
    });
    for (const a of fragment.querySelectorAll("a[href]")) {
      if (/^https?:/i.test(a.getAttribute("href"))) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
    }
    const out = document.createDocumentFragment();
    if (props.length) {
      out.append(h("details", { class: "note-props" }, h("summary", { text: L().properties }),
        h("table", {}, ...props.map(([k, v]) => h("tr", {}, h("th", { text: k }), h("td", { text: v }))))));
    }
    out.append(fragment);
    return out;
  }

  // -- panel ----------------------------------------------------------------------------------
  function ensurePanel() {
    if (panel) return panel;
    panel = h("section", { id: "note-viewer", class: "note-viewer", role: "dialog", "aria-modal": "true", hidden: true });
    panel.addEventListener("click", onClick);
    document.body.append(panel);
    return panel;
  }

  function crumbs(path) {
    const parts = path.split("/");
    return h("div", { class: "note-crumbs" }, ...parts.map((p, i) =>
      h("span", { class: i === parts.length - 1 ? "note-crumb last" : "note-crumb dim", text: i === parts.length - 1 ? p.replace(/\.md$/, "") : `${p} / ` })));
  }

  // The head and the note are replaced; the conversation beside the note (noteask.js) is not,
  // so what is being typed there keeps its text and its focus.
  function frame(path, ...content) {
    const l = L();
    const head = h("header", { class: "note-head" },
      h("button", { type: "button", class: "btn", text: l.back, onclick: () => history.back() }),
      h("button", { type: "button", class: "btn", text: l.forward, onclick: () => history.forward() }),
      crumbs(path),
      h("button", { type: "button", class: "btn ghost", text: l.copy, onclick: async () => {
        try { await navigator.clipboard.writeText(path); toast(l.copied); } catch (err) { toast(err.message); }
      } }),
      current && current.path === path && !editing ? h("button", { type: "button", class: "btn note-edit-btn", text: l.edit, onclick: edit }) : null,
      current && current.path === path && window.ConsoleNoteAsk ? window.ConsoleNoteAsk.button({ ask }) : null,
      h("button", { type: "button", class: "btn", text: l.close, onclick: close }));
    const article = h("article", { class: "note-body md", tabindex: "-1" }, ...content);
    const shell = ensurePanel().querySelector(":scope > .note-shell");
    if (shell) {
      shell.querySelector(":scope > .note-head").replaceWith(head);
      shell.querySelector(":scope > .note-main > .note-body").replaceWith(article);
    } else panel.append(h("div", { class: "note-shell" }, head, h("div", { class: "note-main" }, article)));
    panel.hidden = false;
  }

  // Editing replaces the rendered note; saving or cancelling shows the note again.
  let editing = null;
  function edit() {
    if (!current || !window.ConsoleNoteEdit) return;
    const note = current;
    const host = h("div", { class: "note-edit" });
    editing = true;
    frame(note.path, host);
    editing = window.ConsoleNoteEdit.start(note, host, {
      line: target ? target.line : null,
      render: (text) => render(text),
      imageUrl,
      done: (saved) => {
        editing = null;
        if (saved) { cache(saved); announce(); }
        show(note.path, saved || undefined);
      },
    });
  }
  const cache = (note) => { current = { ...current, ...note }; };

  // Screens that list what the notes hold (secquick.js) read them again.
  const announce = () => window.dispatchEvent(new CustomEvent("console-note-changed"));

  // -- the conversation beside the note (noteask.js) ------------------------------------------
  let askOnShow = false; // opened to talk about the note: show the pane once the note is there
  function ask() { window.ConsoleNoteAsk.toggle({ about: targetText() }); }
  const dirty = () => Boolean(editing && editing.dirty && editing.dirty());
  // The note changed on disk: draw it again where the person was reading, with the updated
  // parts marked. An editor on screen is left alone unless the person asked (show() confirms).
  async function reload() {
    const before = current;
    if (!before) return;
    if (editing) { await show(before.path); return; }
    let note;
    try { note = await api(`/workspace/note?path=${encodeURIComponent(before.path)}`); }
    catch (err) { if (err.status === 404) await show(before.path); return; }
    // Meanwhile the person left, or began to edit: the next poll decides again.
    if (current !== before || editing || decodeHash() !== before.path) return;
    const changes = window.ConsoleNoteChanges.track(before.text, note.text);
    if (target) target = { ...target, line: changes.map(target.line) };
    const top = panel.querySelector(".note-body").scrollTop;
    const body = present(note);
    markChanges(body, changes.lines);
    panel.querySelector(".note-body").scrollTop = top;
    announce();
  }
  const askContext = { ask, reload, dirty, editing: () => Boolean(editing),
    stopEditing: () => { if (editing && editing.cancel) editing.cancel(); },
    host: () => panel.querySelector(".note-main"),
    paneChanged: (open) => {
      panel.classList.toggle("with-ask", open);
      const button = panel.querySelector(".note-ask-btn");
      if (button) { button.classList.toggle("on", open); button.setAttribute("aria-pressed", open ? "true" : "false"); }
    },
    showTarget: () => panel.querySelector(".note-target")?.scrollIntoView({ block: "center" }),
    plain };

  // A task line as a person reads it: no list marker, checkbox, hidden marks or link brackets.
  function plain(line) {
    return String(line).replace(/<!--.*?-->/g, "").replace(/^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?/, "")
      .replace(/\[\[([^\]|]+\|)?([^\]]+)\]\]/g, "$2").replace(/\*\*|`/g, "").trim();
  }

  // The caller's line number can be older than the file: *text* (the task it means) decides.
  function findTarget(note) {
    if (!target || target.found) return;
    const lines = note.text.split("\n");
    if (target.text && !(lines[target.line - 1] || "").includes(target.text)) {
      const at = lines.findIndex((line) => line.includes(target.text));
      if (at < 0) { target = null; return; }
      target = { ...target, line: at + 1 };
    }
    target = { ...target, found: true };
  }
  const targetText = () => (target && current ? (current.text.split("\n")[target.line - 1] || "").trim() || null : null);

  // Mark the block that holds the asked-for line. The note itself still opens at its beginning.
  function showTarget(body) {
    if (target) window.ConsoleNoteChanges.blockAt(body, target.line)?.classList.add("note-target");
  }

  // Mark what an update changed, and offer to go through it: the person's place is not moved.
  function markChanges(body, lines) {
    const blocks = [...new Set(lines.map((line) => window.ConsoleNoteChanges.blockAt(body, line)).filter(Boolean))];
    if (!blocks.length) return;
    for (const block of blocks) block.classList.add("note-changed");
    let next = 0;
    panel.querySelector(".note-body").append(h("button", { type: "button", class: "btn primary note-changes",
      text: L().updated(blocks.length), onclick: () => {
        blocks[next % blocks.length].scrollIntoView({ block: "center" });
        next += 1;
      } }));
  }

  async function show(path, known) {
    if (dirty() && !confirm(ja() ? "保存していない変更があります。破棄しますか？" : "Discard unsaved changes?")) return;
    editing = null;
    if (target && target.path !== path) target = null;
    frame(path, h("p", { class: "dim", text: L().loading }));
    try {
      const [fetched] = await Promise.all([known ? null : api(`/workspace/note?path=${encodeURIComponent(path)}`), ensureLibs()]);
      // A saved note comes back without resolved links; keep the ones already known.
      const note = fetched || { links: (current && current.links) || {}, ...known };
      if (decodeHash() !== path) return; // navigated on meanwhile
      findTarget(note);
      present(note);
      if (askOnShow && window.ConsoleNoteAsk) window.ConsoleNoteAsk.open({ item: "", about: targetText() });
      askOnShow = false;
    } catch {
      if (decodeHash() === path) frame(path, h("p", { text: L().missing }));
    }
  }

  // Draw *note*, which is loaded; returns its rendered content.
  function present(note) {
    current = note;
    const body = h("div", { class: "note-content" });
    body.append(render(note.text));
    const back = h("div", { class: "note-backlinks" }, h("h3", { text: L().backlinks }), h("p", { class: "dim", text: L().loading }));
    const talking = document.activeElement?.closest(".note-ask-pane");
    frame(note.path, body, back);
    if (!talking) panel.querySelector(".note-body").focus();
    showTarget(body);
    if (window.ConsoleNoteAsk) window.ConsoleNoteAsk.attach(note, panel.querySelector(".note-body"), askContext);
    fillEmbeds(body);
    fillBacklinks(note.path, back);
    return body;
  }

  async function fillEmbeds(body) {
    for (const box of body.querySelectorAll(".note-embed")) {
      try {
        const note = await api(`/workspace/note?path=${encodeURIComponent(box.dataset.embed)}`);
        const saved = current;
        current = note; // links inside the embed resolve against the embedded note
        const inner = render(note.text);
        current = saved;
        for (const nested of inner.querySelectorAll(".note-embed")) nested.remove(); // one level only
        box.append(h("a", { class: "note-embed-title", href: noteHref(note.path), text: note.path.replace(/\.md$/, "") }), inner);
      } catch { box.remove(); }
    }
  }

  async function fillBacklinks(path, box) {
    try {
      const data = await api(`/workspace/backlinks?path=${encodeURIComponent(path)}`);
      if (!current || current.path !== path) return;
      box.replaceChildren(h("h3", { text: L().backlinks }), data.backlinks.length
        ? h("ul", {}, ...data.backlinks.map((p) => h("li", {}, h("a", { href: noteHref(p), text: p.replace(/\.md$/, "") }))))
        : h("p", { class: "dim", text: L().none }));
    } catch { box.remove(); }
  }

  function onClick(event) {
    const a = event.target.closest("a");
    if (!a) return;
    if (a.classList.contains("unresolved")) { event.preventDefault(); toast(L().unresolved); return; }
    const href = a.getAttribute("href") || "";
    // A plain Markdown link to another note: [text](other.md), relative to this note.
    if (!href.startsWith("#") && !/^[a-z]+:/i.test(href) && (/\.md(#.*)?$/i.test(href) || (window.ConsoleDrawio?.enabled() && /\.drawio$/i.test(href))) && current) {
      event.preventDefault();
      const base = current.path.split("/").slice(0, -1);
      for (const part of decodeURIComponent(href.split("#")[0]).split("/")) {
        if (part === "..") base.pop(); else if (part && part !== ".") base.push(part);
      }
      open(base.join("/"));
    }
  }

  // -- links in conversation messages ---------------------------------------------------------
  // Vault paths (".../02_Contexts/x/log.md", "04_Knowledge/y.md") and [[wikilinks]] in a
  // rendered message become links into the viewer. Paths are recognised by the numbered
  // top-level folders of an Ebi Workspace vault; the server still decides what is visible.
  const VAULT_PATH = /(?:[^\s`'"<>()（）]*?\/)?((?:0\d|99)_[^\s/`'"<>]+\/[^\s`'"<>]*?\.md)(?![\w.])/g;
  const WIKILINK = /\[\[([^\[\]\n]+?)\]\]/g;
  async function openLink(raw) {
    const target = raw.split("|")[0].split("#")[0].trim();
    if (/\.drawio$/i.test(target) && window.ConsoleDrawio?.enabled()) return open(target);
    try {
      const found = await api(`/workspace/resolve?link=${encodeURIComponent(target)}`);
      open(found.path);
    } catch { toast(L().unresolved); }
  }
  function anchor(text, onclick) {
    return h("a", { href: "#", class: "note-ref", text, onclick: (e) => { e.preventDefault(); onclick(); } });
  }
  function linkify(root) {
    if (!window.ConsoleWorkspace?.available()) return root;
    // Inline code that is exactly one vault path (spaces allowed there).
    for (const code of root.querySelectorAll("code")) {
      if (code.closest("pre")) continue;
      const match = /^(?:.*?\/)?((?:0\d|99)_[^/]+\/.+?\.md)$/.exec(code.textContent.trim());
      if (match) code.replaceWith(anchor(code.textContent, () => open(match[1])));
    }
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => n.parentElement.closest("a, code, pre") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const text = node.nodeValue;
      const parts = [];
      let last = 0;
      const hits = [...text.matchAll(VAULT_PATH)].map((m) => ({ at: m.index, end: m.index + m[0].length, label: m[0], go: () => open(m[1]) }))
        .concat([...text.matchAll(WIKILINK)].map((m) => ({ at: m.index, end: m.index + m[0].length, label: m[1].split("|").pop(), go: () => openLink(m[1]) })))
        .sort((a, b) => a.at - b.at);
      for (const hit of hits) {
        if (hit.at < last) continue;
        parts.push(text.slice(last, hit.at), anchor(hit.label, hit.go));
        last = hit.end;
      }
      if (!parts.length) continue;
      parts.push(text.slice(last));
      node.replaceWith(...parts.filter((p) => p !== ""));
    }
    return root;
  }

  // -- routing --------------------------------------------------------------------------------
  function decodeHash() {
    if (!location.hash.startsWith(PREFIX)) return null;
    try { return location.hash.slice(PREFIX.length).split("/").map(decodeURIComponent).join("/"); }
    catch { return null; }
  }
  // *line*: marked in the note; *text*: what that line says, when the number may be old;
  // *talk*: show the conversation with the AI beside the note at once.
  function open(path, line = null, { text = "", talk = false } = {}) {
    if (/\.drawio$/i.test(path) && window.ConsoleDrawio?.enabled()) {
      window.ConsoleDrawio.open(path, state.open);
      return;
    }
    target = line ? { path, line, text } : null;
    askOnShow = talk;
    if (!location.hash.startsWith(PREFIX)) returnHash = location.hash;
    location.hash = noteHref(path);
  }
  // Put the viewer away without touching the address: whoever navigates sets it (links.js).
  // False when the person chose to keep their unsaved edits; nothing has changed then.
  function leave() {
    if (!panel || panel.hidden) return true;
    if (dirty() && !confirm(ja() ? "保存していない変更があります。破棄しますか？" : "Discard unsaved changes?")) return false;
    editing = null;
    panel.hidden = true;
    current = null;
    target = null;
    if (window.ConsoleNoteAsk) window.ConsoleNoteAsk.stop();
    return true;
  }
  // Closing leaves the list and the open thread exactly as they are: the address goes back
  // to what the Console itself shows, without a hashchange that would re-navigate.
  function restoreHash() {
    const here = typeof state === "object" && state.view ? viewHash() : returnHash;
    history.replaceState(null, "", here || "#focus");
  }
  function close() {
    if (leave()) restoreHash();
  }
  // A diagram opened by address closes to the note or screen beneath it, unless the person
  // has gone somewhere else in the meantime.
  function diagramClosed(path) {
    if (decodeHash() !== path) return;
    if (panel && !panel.hidden && current) history.replaceState(null, "", noteHref(current.path));
    else restoreHash();
  }
  function route() {
    const path = decodeHash();
    if (path && /\.drawio$/i.test(path) && window.ConsoleDrawio) {
      window.ConsoleDevPreview.load().then(() => {
        if (decodeHash() !== path) return;
        if (window.ConsoleDrawio.enabled()) window.ConsoleDrawio.open(path, state.open, () => diagramClosed(path));
        else show(path);
      });
    } else if (path) show(path);
    else if (panel && !panel.hidden) {
      panel.hidden = true;
      current = null;
      if (window.ConsoleNoteAsk) window.ConsoleNoteAsk.stop();
    }
  }
  window.addEventListener("hashchange", route);
  // Escape closes the viewer wherever focus is, unless a dialog above it handles it first.
  // Capture phase: the list's own Escape (close the thread) must not also fire.
  window.addEventListener("keydown", (e) => {
    // While editing, Escape belongs to the editor (closing a completion list, a search panel).
    // Escape while talking to the AI does not close the note either.
    if (e.key === "Escape" && panel && !panel.hidden && !document.querySelector(".nsearch, .note-edit")
        && !(e.target instanceof Element && e.target.closest(".note-ask-pane"))) {
      e.preventDefault();
      e.stopPropagation();
      close();
    }
  }, true);
  window.addEventListener("load", () => { if (decodeHash()) { returnHash = "#focus"; route(); } });

  return { open, leave, openLink, linkify, isOpen: () => Boolean(panel && !panel.hidden), href: noteHref };
})();
