// The 📄 beside a reply box puts the "summarize this thread as HTML" template into that box,
// sending nothing. The text comes from GET /console/api/html-brief (a deployment may replace it,
// see html_brief.py); {{project}} becomes the thread's Ebi Workspace project. A blank that lists
// its options — ［A／B］, or [A / B] in English — is picked with buttons in a small panel before
// the text goes in (#1675); other blanks are left for typing. Loaded before app.js.
"use strict";

window.ConsoleHtmlBrief = (() => {
  let template = null;
  let open = null; // { pop, close } while the panel is shown

  function lang() { return (typeof LANG !== "undefined" && LANG === "en") ? "en" : "ja"; }
  const L = () => lang() === "ja"
    ? { title: "HTMLにまとめる依頼", insert: "入れる", cancel: "やめる", hint: "選んだ内容で返信欄に入れます（送信はしません）",
        pick: "選択", project: "［プロジェクト］", failed: "テンプレートを読めませんでした" }
    : { title: "Summarize-as-HTML request", insert: "Insert", cancel: "Cancel", hint: "Puts the text with your picks into the reply box (does not send)",
        pick: "Choice", project: "[project]", failed: "Could not load the template" };

  async function load() {
    if (template === null) template = (await api(`/html-brief?lang=${lang()}`)).template || "";
    return template;
  }

  // ［…］ (full-width, options split by ／) or […] (options split by a spaced " / ", so a
  // path such as [src/app] stays a plain blank).
  const BLANK = /［([^［］\n]*)］|\[([^[\]\n]*)\]/g;

  // The blanks of *text* that offer at least two options, each with its line's lead-in as label.
  function choices(text) {
    const out = [];
    for (const m of text.matchAll(BLANK)) {
      const wide = m[1] !== undefined;
      const options = (wide ? m[1].split(/\s*／\s*/) : m[2].split(/\s+\/\s+/)).map((s) => s.trim());
      if (options.length < 2 || options.some((o) => !o)) continue;
      const lineStart = text.lastIndexOf("\n", m.index) + 1;
      const label = text.slice(lineStart, m.index).replace(/[\s:：]+$/, "").trim();
      out.push({ start: m.index, end: m.index + m[0].length, options, label });
    }
    return out;
  }

  // *text* with each choice blank replaced by its picked option (picks[i] indexes blanks[i]).
  function fill(text, blanks, picks) {
    let out = "", at = 0;
    blanks.forEach((b, i) => { out += text.slice(at, b.start) + b.options[picks[i] || 0]; at = b.end; });
    return out + text.slice(at);
  }

  const withProject = (text, project) => text.replaceAll("{{project}}", project || L().project);

  // Put *text* into *box*: replace an empty box, else add it below what is there; then select
  // the first blank still left in the inserted part, so typing replaces it.
  function put(box, text) {
    const start = box.value.trim() ? box.value.replace(/\s+$/, "").length + 2 : 0;
    box.value = start ? `${box.value.replace(/\s+$/, "")}\n\n${text}` : text;
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.focus();
    const ja = box.value.indexOf("［", start);
    const at = ja >= 0 ? ja : box.value.indexOf("[", start);
    if (at < 0) { box.setSelectionRange(box.value.length, box.value.length); return; }
    const close = box.value.indexOf(ja >= 0 ? "］" : "]", at);
    box.setSelectionRange(at, close >= 0 ? close + 1 : at);
  }

  function closePanel() { if (open) open.close(); }

  // One row of segmented buttons per choice blank; the first option starts picked.
  function panel(box, anchor, text, blanks, project) {
    const l = L();
    const picks = blanks.map(() => 0);
    const rows = blanks.map((b, i) => {
      const name = withProject(b.label, project) || `${l.pick} ${i + 1}`;
      const segs = b.options.map((o, j) => h("button", {
        type: "button", class: j === 0 ? "seg on" : "seg", role: "radio", "aria-checked": j === 0 ? "true" : "false",
        text: withProject(o, project),
        onclick: (e) => {
          picks[i] = j;
          for (const s of e.currentTarget.parentNode.children) {
            const on = s === e.currentTarget;
            s.classList.toggle("on", on);
            s.setAttribute("aria-checked", on ? "true" : "false");
          }
        },
      }));
      return h("div", { class: "hb-row" },
        h("div", { class: "hb-label", text: name }),
        h("div", { class: "hb-segs", role: "radiogroup", "aria-label": name }, segs));
    });
    const done = () => { closePanel(); put(box, withProject(fill(text, blanks, picks), project)); };
    const cancel = () => { closePanel(); anchor.focus(); };
    const pop = h("div", { class: "html-brief-pop", role: "dialog", "aria-label": l.title },
      h("div", { class: "hb-title", text: `📄 ${l.title}` }),
      rows,
      h("div", { class: "hb-foot" },
        h("span", { class: "dim hb-hint", text: l.hint }),
        h("button", { type: "button", class: "btn hb-cancel", text: l.cancel, onclick: cancel }),
        h("button", { type: "button", class: "btn primary hb-insert", text: l.insert, onclick: done })));
    const keys = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); cancel(); } };
    const outside = (e) => { if (!pop.contains(e.target) && !anchor.contains(e.target)) closePanel(); };
    pop.addEventListener("keydown", keys);
    document.addEventListener("mousedown", outside, true);
    open = { pop, close: () => { document.removeEventListener("mousedown", outside, true); pop.remove(); open = null; } };
    (anchor.closest("form") || anchor.parentNode).append(pop);
    pop.querySelector(".seg.on")?.focus();
  }

  // Load the text; with choice blanks open the panel, else put it in straight away.
  async function insert(box, project, anchor) {
    const l = L();
    let text;
    try { text = await load(); } catch { text = ""; }
    if (!text) { toast(l.failed); return; }
    const blanks = anchor ? choices(text) : [];
    if (!blanks.length) { put(box, withProject(text, project)); return; }
    panel(box, anchor, text, blanks, project);
  }

  function button(box, project) {
    const label = lang() === "ja" ? "HTMLにまとめる依頼文を入れる（送信はしません）" : "Insert the summarize-as-HTML request (does not send)";
    return h("button", { class: "btn html-brief", type: "button", title: label, "aria-label": label, "aria-haspopup": "dialog",
      onclick: (e) => {
        e.preventDefault();
        // A second press closes the panel; one left behind by a re-built view is just dropped.
        if (open) { const shown = open.pop.isConnected; closePanel(); if (shown) return; }
        insert(box, project, e.currentTarget);
      },
      text: "📄" });
  }

  return { insert, button, choices, fill };
})();
