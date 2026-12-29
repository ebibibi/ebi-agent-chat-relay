// Slash commands in the reply box: "/" opens a list of commands (from the relay's shared
// command registry, the same one Teams and Discord use) and the current backend's
// built-ins and skills; after "/backend ", "/model " or "/effort " it lists the values valid right now.
// ↑↓ move, Tab or Enter completes, Esc closes. Sending a "/command" runs it instead of
// replying. Loaded before app.js, which calls attach() for each reply box.
"use strict";

window.ConsoleSlash = (() => {
  let threadAI = null;
  const ARG_SOURCES = { backend: "backends", model: "models", effort: "efforts" };
  let box = null;
  let itemId = null;
  let menu = null;
  let options = [];
  let active = 0;

  async function load(scope, force = false) {
    if (!force && scope.catalog) return scope.catalog;
    try { return await scope.load(); }
    catch { return null; } // no settings in this deployment: the box stays a plain box
  }

  // What to offer for the text before the caret, or [] when it is not a command.
  function suggestions(text, c) {
    const m = /^\/([\w:.-]*)(\s+([\s\S]*))?$/.exec(text);
    if (!m || text.includes("\n")) return [];
    const [, name, spaced, rest] = m;
    const q = (spaced ? rest || "" : name).toLowerCase();
    if (!spaced) {
      const all = [
        ...[...c.commands, ...(c.builtins || [])].map((x) => ({ insert: `/${x.name} `, label: `/${x.name}` + (x.usage ? ` ${x.usage}` : ""), hint: (x.name === "compact" && x.handled ? T.compact_enter_hint + " · " : "") + (T.slash_desc[x.name] || x.description) })),
        ...c.skills.map((s) => ({ insert: `/${s.name} `, label: `/${s.name}`, hint: s.description || "" })),
      ];
      return rank(all, q, (o) => o.insert.slice(1).trim());
    }
    const source = ARG_SOURCES[name];
    if (!source) return [];
    const values = c[source].map((v) => (typeof v === "string" ? { value: v, label: v } : v));
    const current = { backends: c.backend, models: c.model, efforts: c.effort }[source];
    return rank(values.map((v) => ({ insert: `/${name} ${v.value}`, label: v.value,
      hint: (v.value === current ? "✓ " : "") + (v.label !== v.value ? v.label : "") })), q, (o) => o.label);
  }

  // Prefix matches first, then substring matches; at most 12.
  function rank(list, q, key) {
    if (!q) return list.slice(0, 12);
    const pre = list.filter((o) => key(o).toLowerCase().startsWith(q));
    const sub = list.filter((o) => !key(o).toLowerCase().startsWith(q) && key(o).toLowerCase().includes(q));
    return [...pre, ...sub].slice(0, 12);
  }

  function close() { options = []; if (menu) menu.hidden = true; }

  function draw() {
    if (!menu) return;
    menu.hidden = !options.length;
    menu.replaceChildren(...options.map((o, i) => h("li", {
      class: "slash-opt" + (i === active ? " on" : ""), role: "option",
      onmousedown: (e) => { e.preventDefault(); pick(i); },
    }, h("span", { class: "slash-label", text: o.label }), h("span", { class: "slash-desc", text: o.hint }))));
    const on = menu.querySelector(".on");
    if (on) on.scrollIntoView({ block: "nearest" });
  }

  async function update() {
    const text = box.value.slice(0, box.selectionStart);
    if (!text.startsWith("/")) { close(); return; }
    const scope = threadAI;
    const c = await load(scope);
    if (!c || scope !== threadAI || box.value.slice(0, box.selectionStart) !== text) return;
    options = suggestions(text, c);
    active = Math.min(active, Math.max(0, options.length - 1));
    draw();
  }

  function pick(i) {
    const o = options[i];
    if (!o) return;
    box.value = o.insert;
    box.setSelectionRange(box.value.length, box.value.length);
    box.dispatchEvent(new Event("input"));
    box.focus();
  }

  function attach(el, id, meta, scope) {
    box = el;
    itemId = id;
    threadAI = scope;
    active = 0;
    menu = h("ul", { class: "slash-menu", role: "listbox", hidden: true });
    el.parentElement.insertBefore(menu, el);
    const now = h("button", { class: "slash-now ai-detail", type: "button", title: T.bp_title_thread,
      onclick: e => { e.stopPropagation(); window.ConsoleBackend.open(scope, now); } });
    meta.replaceChildren(now, h("span", { class: "slash-hint", text: T.slash_hint }));
    scope.subscribe(c => {
      meta.hidden = false;
      now.textContent = `🤖 ${window.ConsoleBackend.summary(c)} ▾`;
    });
    el.addEventListener("input", () => { active = 0; update(); });
    el.addEventListener("click", update);
    el.addEventListener("blur", () => setTimeout(close, 120));
    // Capture: the menu's keys win over the box's own Ctrl+Enter handling.
    el.addEventListener("keydown", (e) => {
      if (e.isComposing) return;
      // A complete Codex /compact is an action, not another completion. Partial
      // names still complete; Shift+Enter keeps the normal multiline behavior.
      const catalog = scope.catalog;
      if (e.key === "Enter" && !e.ctrlKey && !e.metaKey && !e.shiftKey &&
          /^\/compact[ \t]*$/.test(el.value) &&
          catalog?.builtins?.some(b => b.name === "compact" && b.handled) && el.form) {
        e.preventDefault(); e.stopImmediatePropagation(); close();
        el.form.requestSubmit();
        return;
      }
      if (!options.length) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        active = (active + (e.key === "ArrowDown" ? 1 : options.length - 1)) % options.length;
        draw();
      } else if ((e.key === "Tab" || e.key === "Enter") && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
        e.preventDefault();
        e.stopImmediatePropagation();
        pick(active);
      } else if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        close();
      }
    }, true);
  }

  // Runs *text* as a command if it is one; true when handled (the caller does not reply).
  async function run(id, text) {
    const m = /^\/([\w:.-]+)(?:\s+([\s\S]*))?$/.exec(text.trim());
    const scope = threadAI;
    const c = m && id === itemId && await load(scope);
    if (!m || !c) return false;
    const [, name, arg = ""] = m;
    const known = c.commands.some((x) => x.name === name) || c.skills.some((s) => s.name === name) ||
      (c.builtins || []).some((b) => b.name === name && b.handled);
    if (!known) return false; // Claude's built-ins (/compact) and pasted paths go out as text
    const progress = name === "compact" ? h("div", {
      class: "compact-status", role: "status", "aria-live": "polite", text: T.compacting,
    }) : null;
    if (progress && id === itemId) box?.form?.querySelector(".reply-main")?.append(progress);
    let res;
    try {
      res = await scope.apply(name, arg);
    } finally { progress?.remove(); }
    if (res && res.catalog) scope.onChange(res.catalog);
    const message = res && res.message ? res.message : "";
    if (name === "compact") toast(`✅ ${T.compact_done}`);
    else if (message.includes("\n")) showOutput(id, message);
    else toast(message ? `✅ ${message}` : T.sent);
    close();
    return true;
  }

  // A command that answers with a list (/help, /rewind, /sessions, /ask) is shown under
  // the reply box until dismissed: a toast would cut it off and vanish.
  function showOutput(id, text) {
    const form = id === itemId ? box?.form : null;
    const host = form?.querySelector(".reply-main");
    if (!host) { toast(text.split("\n")[0]); return; }
    host.querySelector(".slash-output")?.remove();
    host.append(h("div", { class: "slash-output", role: "status" },
      h("button", { class: "slash-output-x", type: "button", text: "✕", title: T.dismiss,
        "aria-label": T.dismiss, onclick: (e) => e.currentTarget.parentElement.remove() }),
      h("div", { class: "slash-output-text", text })));
  }

  return { attach, run, refresh: (id) => id === itemId && load(threadAI, true) };
})();
