// Review decks (ADR-0030): a thread asks the person to look at many small things; the person
// goes through the cards one at a time — swipe right to approve, left to send back with a
// reason, or write an instruction — and the answers go back to the thread as one result.
// Route: #review/<deck id>. Open decks come with every board and are listed in the menu.
//
// Everything an agent wrote is drawn as text, except two contents drawn the way file previews
// are (ADR-0021): Markdown through markdown-it (HTML off) and DOMPurify, and HTML inside an
// iframe with an empty sandbox (no scripts, forms, popups or same-origin access).
// Progress is kept in this browser per deck, so closing the screen loses nothing.
"use strict";

window.ConsoleReview = (() => {
  const PREFIX = "#review/";
  const STORED = /^\/console\/api\/reviews\/files\/[0-9a-f]{32}\/[^/?#]+$/;
  const SWIPE_PX = 90;
  const ja = () => document.documentElement.lang === "ja";
  const REASONS_JA = { layout: "表示崩れ", wording: "文言が違う", spec: "仕様と違う", data: "データがおかしい", other: "その他" };
  const REASONS_EN = { layout: "Layout broken", wording: "Wrong wording", spec: "Not the spec", data: "Wrong data", other: "Other" };
  const L = () => ja() ? {
    heading: "🃏 目視レビュー", approve: "承認", reject: "差し戻し", instruct: "指示", undo: "戻す",
    close: "閉じる", send_early: "ここまで送る", check: "確かめること", open_link: "リンクを開く",
    reasons: "理由（複数可）", comment: "ひとこと（任意）", instruction: "このカードへの指示",
    cancel: "やめる", confirm_reject: "差し戻す", confirm_instruct: "指示を残す",
    need_reason: "理由を選ぶか、ひとこと書いてください", need_text: "指示を書いてください",
    summary: "結果", overall: "全体への指示（任意）", send: "AIに送る", sending: "送信中…",
    sent: "送りました。スレッドのAIが続きを始めます。", loading: "読み込み中…",
    missing: "このレビューは見つかりません", closed: (s) => `このレビューは${s === "submitted" ? "送信済み" : "終了"}です`,
    counts: (c) => `承認 ${c.approve} ・ 差し戻し ${c.reject} ・ 指示 ${c.instruct} ・ 未確認 ${c.unreviewed}`,
    zoom_open: "タップで拡大", zoom_fit: "画面に合わせる", zoom_in: "拡大", zoom_out: "縮小",
    image_failed: "画像を読み込めませんでした", keys: "← 差し戻し ・ → 承認 ・ ↑ 指示 ・ Z 戻す",
    back_to_cards: "カードに戻る", nothing: "まだ何も答えていません",
    withdraw: "取り下げ", withdraw_confirm: "このレビューを答えずに取り下げます。AIには何も送りません。",
  } : {
    heading: "🃏 Reviews", approve: "Approve", reject: "Send back", instruct: "Instruct", undo: "Undo",
    close: "Close", send_early: "Send so far", check: "What to check", open_link: "Open link",
    reasons: "Reasons (any)", comment: "A word (optional)", instruction: "Instruction for this card",
    cancel: "Cancel", confirm_reject: "Send back", confirm_instruct: "Keep instruction",
    need_reason: "Pick a reason or write a word", need_text: "Write the instruction",
    summary: "Result", overall: "Instructions for the whole deck (optional)", send: "Send to the AI", sending: "Sending…",
    sent: "Sent. The thread's AI continues from it.", loading: "Loading…",
    missing: "This review was not found", closed: (s) => `This review is ${s}`,
    counts: (c) => `Approved ${c.approve} · Sent back ${c.reject} · Instructions ${c.instruct} · Not reviewed ${c.unreviewed}`,
    zoom_open: "Tap to enlarge", zoom_fit: "Fit to screen", zoom_in: "Zoom in", zoom_out: "Zoom out",
    image_failed: "The image could not be loaded", keys: "← send back · → approve · ↑ instruct · Z undo",
    back_to_cards: "Back to the cards", nothing: "Nothing answered yet",
    withdraw: "Withdraw", withdraw_confirm: "Withdraw this review without answering? Nothing is sent to the AI.",
  };
  const reasonLabel = (code) => (ja() ? REASONS_JA : REASONS_EN)[code] || code;

  let decks = [];
  let panel = null;
  let deck = null; // the deck being answered
  let answers = []; // in the order given; undo pops the last
  let index = 0; // the card shown
  let sheet = null; // "reject" | "instruct" | null
  let ending = false; // the summary screen
  let sending = false;
  let returnHash = "";
  let libs = null;
  let zoom = null; // the full-screen image viewer, while open
  let dragged = false; // the last pointer gesture on a card moved it (a swipe, not a tap)

  // -- menu -----------------------------------------------------------------------------------
  function onBoard(list) { decks = Array.isArray(list) ? list : []; }
  function nav() {
    if (!decks.length) return null;
    return h("div", { class: "nav-reviews" },
      h("div", { class: "sep" }),
      h("div", { class: "dim nav-heading", iconText: L().heading }),
      ...decks.map((d) => h("button", { type: "button", class: "nav-review", onclick: () => open(d.id) },
        h("span", { text: d.title }), h("span", { class: "count hot", text: String(d.count) }))));
  }

  // -- progress kept in this browser ----------------------------------------------------------
  const saveKey = (id) => `review:${id}`;
  function save() {
    if (!deck) return;
    try { localStorage.setItem(saveKey(deck.id), JSON.stringify({ answers, index })); } catch { /* full */ }
  }
  function restore() {
    try {
      const saved = JSON.parse(localStorage.getItem(saveKey(deck.id)) || "null");
      const ids = new Set(deck.cards.map((c) => c.id));
      answers = Array.isArray(saved?.answers) ? saved.answers.filter((a) => ids.has(a.card_id)) : [];
      index = nextIndex();
    } catch { answers = []; index = 0; }
  }
  const answered = () => new Set(answers.map((a) => a.card_id));
  function nextIndex() {
    const done = answered();
    const i = deck.cards.findIndex((c) => !done.has(c.id));
    return i < 0 ? deck.cards.length : i;
  }

  // -- answering --------------------------------------------------------------------------------
  function record(answer) {
    answers = [...answers.filter((a) => a.card_id !== answer.card_id), answer];
    sheet = null;
    index = nextIndex();
    ending = index >= deck.cards.length;
    save();
    draw();
  }
  function approve() { const c = card(); if (c) record({ card_id: c.id, verdict: "approve" }); }
  function undo() {
    if (!answers.length) return;
    const last = answers[answers.length - 1];
    answers = answers.slice(0, -1);
    index = deck.cards.findIndex((c) => c.id === last.card_id);
    sheet = null; ending = false;
    save(); draw();
  }
  const card = () => (deck && !ending && index < deck.cards.length ? deck.cards[index] : null);

  function counts() {
    const c = { approve: 0, reject: 0, instruct: 0, unreviewed: 0 };
    for (const a of answers) c[a.verdict] += 1;
    c.unreviewed = deck.cards.length - answers.length;
    return c;
  }

  async function submit(instructions) {
    if (sending) return;
    sending = true; draw();
    const order = new Map(deck.cards.map((c, i) => [c.id, i]));
    const body = {
      answers: [...answers].sort((a, b) => order.get(a.card_id) - order.get(b.card_id)),
      instructions,
    };
    try {
      await api(`/reviews/${encodeURIComponent(deck.id)}/submit`, { method: "POST", body });
      localStorage.removeItem(saveKey(deck.id));
      decks = decks.filter((d) => d.id !== deck.id);
      deck = { ...deck, state: "submitted" };
      sending = false; draw(L().sent);
    } catch (err) {
      sending = false; draw();
      const problems = err.data?.problems;
      toast(problems?.length ? problems.join(" / ") : err.message);
    }
  }

  // -- drawing ----------------------------------------------------------------------------------
  function ensurePanel() {
    if (panel) return;
    panel = h("section", { id: "review-panel", class: "review-panel", role: "dialog", "aria-modal": "true", tabindex: "-1" });
    panel.addEventListener("keydown", onKey);
    document.body.append(panel);
  }

  function header() {
    const total = deck?.cards?.length || 0;
    const progress = deck && deck.state === "open" ? `${Math.min(answers.length, total)} / ${total}` : "";
    return h("header", { class: "review-head" },
      h("button", { type: "button", class: "icon-btn review-close", "aria-label": L().close, text: "✕", onclick: close }),
      h("div", { class: "review-title" }, h("strong", { text: deck?.title || L().heading }),
        progress ? h("span", { class: "dim review-progress", text: progress }) : null),
      deck && deck.state === "open"
        ? h("button", { type: "button", class: "btn review-withdraw", text: L().withdraw, disabled: sending ? true : null,
          onclick: withdraw })
        : null,
      deck && deck.state === "open" && !ending
        ? h("button", { type: "button", class: "btn review-early", text: L().send_early, disabled: answers.length ? null : true,
          onclick: () => { ending = true; sheet = null; draw(); } })
        : null);
  }

  function draw(notice) {
    if (!panel) return;
    zoom = null; // redrawing the panel removes an open viewer with it
    const body = h("div", { class: "review-body" });
    if (!deck) body.append(h("p", { class: "review-note", text: L().loading }));
    else if (deck.missing) body.append(h("p", { class: "review-note", text: L().missing }));
    else if (deck.state !== "open") body.append(h("p", { class: "review-note", text: notice || L().closed(deck.state) }));
    else if (ending) body.append(summary());
    else body.append(cardView(card()), sheet ? sheetView(card()) : actions());
    panel.replaceChildren(header(), body);
    if (sheet) panel.querySelector(".review-sheet textarea, .review-chip")?.focus({ preventScroll: true });
    else panel.focus({ preventScroll: true });
  }

  function cardView(c) {
    const el = h("article", { class: "review-card", "aria-label": c.title },
      h("div", { class: "review-stamp review-stamp-ok", text: L().approve }),
      h("div", { class: "review-stamp review-stamp-ng", text: L().reject }),
      h("h2", { class: "review-card-title", text: c.title }),
      h("div", { class: "review-check" }, h("span", { class: "dim", text: L().check }), h("p", { text: c.check })),
      c.image ? imageView(c) : null,
      c.markdown ? markdownView(c.markdown) : null,
      c.html ? htmlView(c) : null,
      c.url ? h("a", { class: "review-link", href: c.url, target: "_blank", rel: "noopener noreferrer", text: `🔗 ${L().open_link}` }) : null);
    swipeable(el);
    return el;
  }

  function imageView(c) {
    const img = h("img", { class: "review-image", alt: c.title, title: L().zoom_open, role: "button", tabindex: "0" });
    img.referrerPolicy = "no-referrer";
    // The card swipes, so it cannot also pinch: a tap opens the image full screen instead.
    img.addEventListener("click", () => { if (!dragged && img.src) openZoom(img.src, c.title); });
    img.addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && img.src) { e.preventDefault(); e.stopPropagation(); openZoom(img.src, c.title); }
    });
    const failed = () => img.replaceWith(h("p", { class: "review-note", text: L().image_failed }));
    img.addEventListener("error", failed, { once: true });
    if (STORED.test(c.image)) {
      // A stored image needs the Console's sign-in; the CSP allows data:, not blob:.
      const token = localStorage.getItem("token");
      fetch(c.image, { credentials: "same-origin", headers: token ? { Authorization: `Bearer ${token}` } : {} })
        .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
        .then((blob) => new Promise((resolve, reject) => {
          const reader = new FileReader(); reader.onload = () => resolve(reader.result); reader.onerror = reject;
          reader.readAsDataURL(blob);
        }))
        .then((data) => { img.src = data; })
        .catch(failed);
    } else if (/^https:\/\//.test(c.image)) img.src = c.image;
    else failed();
    return img;
  }

  // -- full-screen image viewer ---------------------------------------------------------------
  // Fit to the screen first; tap toggles actual size, the buttons and the wheel step the scale,
  // and the box scrolls both ways (touch-action lets a finger pan and pinch here).
  function openZoom(src, title) {
    closeZoom();
    let scale = 0; // 0 = fit to the screen
    const img = h("img", { class: "review-zoom-img", alt: title });
    img.src = src;
    const stage = h("div", { class: "review-zoom-stage" }, img);
    const fit = () => Math.min(1, stage.clientWidth / (img.naturalWidth || 1), stage.clientHeight / (img.naturalHeight || 1));
    const apply = (next, cx, cy) => {
      const before = scale || fit();
      scale = next;
      const now = scale || fit();
      stage.classList.toggle("is-fit", !scale);
      img.style.width = scale ? `${Math.round(img.naturalWidth * scale)}px` : "";
      if (scale && cx !== undefined) { // keep the point under the finger in place
        const r = stage.getBoundingClientRect();
        const x = (stage.scrollLeft + cx - r.left) * (now / before), y = (stage.scrollTop + cy - r.top) * (now / before);
        stage.scrollLeft = x - (cx - r.left); stage.scrollTop = y - (cy - r.top);
      }
    };
    const step = (factor, cx, cy) => apply(Math.max(0.1, Math.min(8, (scale || fit()) * factor)), cx, cy);
    let moved = null;
    stage.addEventListener("pointerdown", (e) => { moved = { x: e.clientX, y: e.clientY }; });
    stage.addEventListener("click", (e) => {
      if (moved && Math.hypot(e.clientX - moved.x, e.clientY - moved.y) > 8) return; // a pan, not a tap
      if (e.target !== img) return;
      apply(scale ? 0 : Math.max(1, fit() * 2), e.clientX, e.clientY);
    });
    stage.addEventListener("wheel", (e) => {
      if (!e.ctrlKey && !e.metaKey && scale) return; // plain wheel scrolls a zoomed image
      e.preventDefault(); step(e.deltaY < 0 ? 1.25 : 0.8, e.clientX, e.clientY);
    }, { passive: false });
    const btn = (cls, text, label, onclick) => h("button", { type: "button", class: `btn ${cls}`, text, "aria-label": label, onclick });
    zoom = h("div", { class: "review-zoom", role: "dialog", "aria-modal": "true", "aria-label": title, tabindex: "-1" },
      stage,
      h("div", { class: "review-zoom-bar" },
        btn("review-zoom-out", "−", L().zoom_out, () => step(0.8)),
        btn("review-zoom-fit", "⤢", L().zoom_fit, () => apply(0)),
        btn("review-zoom-in", "+", L().zoom_in, () => step(1.25)),
        btn("review-zoom-close", "✕", L().close, closeZoom)));
    zoom.addEventListener("keydown", (e) => {
      const keys = { Escape: closeZoom, "+": () => step(1.25), "=": () => step(1.25), "-": () => step(0.8), 0: () => apply(0) };
      const act = keys[e.key];
      e.stopPropagation(); // the card's keys (approve, send back) stay off while looking
      if (act) { e.preventDefault(); act(); }
    });
    img.addEventListener("load", () => apply(scale), { once: true });
    (panel || document.body).append(zoom);
    zoom.focus({ preventScroll: true });
  }
  function closeZoom() {
    if (!zoom) return;
    zoom.remove(); zoom = null;
    panel?.focus({ preventScroll: true });
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src; s.onload = resolve; s.onerror = reject; document.head.append(s);
    });
  }
  function ensureLibs() {
    libs ||= Promise.all([
      window.markdownit ? null : loadScript("/static/vendor-markdown-it.min.js"),
      window.DOMPurify ? null : loadScript("/static/vendor-purify.min.js"),
    ]).catch((err) => { libs = null; throw err; });
    return libs;
  }
  function markdownView(text) {
    const box = h("div", { class: "review-doc md" });
    box.textContent = text; // readable at once, and if the libraries never load
    ensureLibs().then(() => {
      const parser = window.markdownit({ html: false, linkify: true, breaks: true });
      // A card shows its own image; a document's images are not fetched.
      const fragment = window.DOMPurify.sanitize(parser.render(text), {
        RETURN_DOM_FRAGMENT: true, FORBID_TAGS: ["style", "form", "iframe", "object", "embed", "img"],
      });
      for (const a of fragment.querySelectorAll("a[href]")) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
      box.replaceChildren(fragment);
    }).catch(() => { /* the plain text stays */ });
    return box;
  }
  function htmlView(c) {
    const frame = h("iframe", { class: "review-frame", title: c.title, referrerpolicy: "no-referrer" });
    frame.setAttribute("sandbox", ""); // everything off: no scripts, forms, popups or same-origin
    frame.srcdoc = c.html;
    return frame;
  }

  function actions() {
    return h("div", { class: "review-actions" },
      h("button", { type: "button", class: "btn review-ng", text: `← ${L().reject}`, onclick: () => openSheet("reject") }),
      h("button", { type: "button", class: "btn review-undo", text: `↩ ${L().undo}`, disabled: answers.length ? null : true, onclick: undo }),
      h("button", { type: "button", class: "btn review-instruct", text: `✎ ${L().instruct}`, onclick: () => openSheet("instruct") }),
      h("button", { type: "button", class: "btn primary review-ok", text: `${L().approve} →`, onclick: approve }),
      h("p", { class: "dim review-keys", text: L().keys }));
  }

  async function withdraw() {
    if (!deck || sending || !window.confirm(L().withdraw_confirm)) return;
    const id = deck.id;
    sending = true; draw();
    try {
      await api(`/reviews/${encodeURIComponent(id)}/withdraw`, { method: "POST", body: {} });
    } catch (err) {
      toast(err.message);
      // Answered or withdrawn elsewhere (409): show what the deck is now.
      if (deck?.id === id) show(id);
      return;
    }
    decks = decks.filter((d) => d.id !== id);
    localStorage.removeItem(saveKey(id));
    if (deck?.id === id) close();
  }
  function openSheet(kind) { sheet = kind; draw(); }

  function sheetView(c) {
    const previous = answers.find((a) => a.card_id === c.id);
    const comment = h("textarea", { class: "review-comment", rows: "3", maxlength: "500",
      placeholder: sheet === "reject" ? L().comment : L().instruction });
    comment.value = previous?.comment || "";
    const chosen = new Set(previous?.verdict === "reject" ? previous.reasons : []);
    const chips = sheet === "reject" ? h("div", { class: "review-chips", role: "group", "aria-label": L().reasons },
      ...c.reasons.map((code) => {
        const chip = h("button", { type: "button", class: "review-chip" + (chosen.has(code) ? " on" : ""),
          "aria-pressed": chosen.has(code) ? "true" : "false", text: reasonLabel(code) });
        chip.addEventListener("click", () => {
          if (chosen.has(code)) chosen.delete(code); else chosen.add(code);
          chip.classList.toggle("on", chosen.has(code));
          chip.setAttribute("aria-pressed", chosen.has(code) ? "true" : "false");
        });
        return chip;
      })) : null;
    const confirm = () => {
      const text = comment.value.trim();
      if (sheet === "reject") {
        if (!chosen.size && !text) { toast(L().need_reason); return; }
        record({ card_id: c.id, verdict: "reject", reasons: c.reasons.filter((r) => chosen.has(r)), comment: text });
      } else {
        if (!text) { toast(L().need_text); return; }
        record({ card_id: c.id, verdict: "instruct", comment: text });
      }
    };
    comment.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); confirm(); }
    });
    return h("div", { class: "review-sheet" + (sheet === "reject" ? " is-reject" : "") },
      sheet === "reject" ? h("div", { class: "dim", text: L().reasons }) : null,
      chips, comment,
      h("div", { class: "review-sheet-actions" },
        h("button", { type: "button", class: "btn", text: L().cancel, onclick: () => { sheet = null; draw(); } }),
        h("button", { type: "button", class: "btn primary", text: sheet === "reject" ? L().confirm_reject : L().confirm_instruct, onclick: confirm })));
  }

  function summary() {
    const c = counts();
    const titles = new Map(deck.cards.map((x) => [x.id, x.title]));
    const overall = h("textarea", { class: "review-comment", rows: "4", maxlength: "4000", placeholder: L().overall });
    const mark = { approve: "✅", reject: "↩️", instruct: "✎" };
    const list = answers.length
      ? h("ul", { class: "review-summary-list" }, ...answers.map((a) => h("li", {},
        h("span", { text: `${mark[a.verdict]} ${titles.get(a.card_id) || a.card_id}` }),
        a.reasons?.length ? h("span", { class: "dim", text: ` — ${a.reasons.map(reasonLabel).join(", ")}` }) : null,
        a.comment ? h("div", { class: "dim review-summary-comment", text: a.comment }) : null)))
      : h("p", { class: "dim", text: L().nothing });
    return h("div", { class: "review-summary" },
      h("h2", { text: L().summary }), h("p", { class: "review-counts", text: L().counts(c) }), list, overall,
      h("div", { class: "review-sheet-actions" },
        c.unreviewed ? h("button", { type: "button", class: "btn", text: L().back_to_cards,
          onclick: () => { ending = false; index = nextIndex(); draw(); } }) : null,
        answers.length ? h("button", { type: "button", class: "btn review-undo", text: `↩ ${L().undo}`, onclick: undo }) : null,
        h("button", { type: "button", class: "btn primary review-send", text: sending ? L().sending : L().send,
          disabled: sending ? true : null, onclick: () => submit(overall.value.trim()) })));
  }

  // -- swiping ----------------------------------------------------------------------------------
  // Horizontal only: vertical movement stays the page's own scroll (touch-action: pan-y).
  function swipeable(el) {
    let start = null;
    el.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.target.closest("a, button, iframe, textarea")) return;
      start = { x: e.clientX, y: e.clientY, id: e.pointerId };
      dragged = false;
    });
    el.addEventListener("pointermove", (e) => {
      if (!start || e.pointerId !== start.id) return;
      const dx = e.clientX - start.x;
      if (Math.abs(dx) < 8 || Math.abs(dx) < Math.abs(e.clientY - start.y)) return;
      dragged = true;
      if (!el.hasPointerCapture(e.pointerId)) el.setPointerCapture(e.pointerId);
      el.style.transform = `translateX(${dx}px) rotate(${dx / 24}deg)`;
      el.classList.toggle("going-ok", dx > SWIPE_PX);
      el.classList.toggle("going-ng", dx < -SWIPE_PX);
    });
    const end = (e) => {
      if (!start || e.pointerId !== start.id) return;
      const dx = e.clientX - start.x;
      start = null;
      el.style.transform = "";
      el.classList.remove("going-ok", "going-ng");
      if (e.type === "pointercancel") return;
      if (dx > SWIPE_PX) approve();
      else if (dx < -SWIPE_PX) openSheet("reject");
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
  }

  function onKey(e) {
    if (e.key === "Escape") {
      e.preventDefault(); e.stopPropagation();
      if (sheet) { sheet = null; draw(); } else close();
      return;
    }
    if (e.target.closest("textarea, input") || sheet || !card()) return;
    const actions = { ArrowRight: approve, ArrowLeft: () => openSheet("reject"), ArrowUp: () => openSheet("instruct"),
      z: undo, Backspace: undo };
    const act = actions[e.key];
    if (act) { e.preventDefault(); e.stopPropagation(); act(); }
  }

  // -- routing ----------------------------------------------------------------------------------
  function decodeHash() {
    if (!location.hash.startsWith(PREFIX)) return null;
    const id = location.hash.slice(PREFIX.length);
    return /^[0-9a-f]{16}$/.test(id) ? id : null;
  }
  function open(id) {
    if (!location.hash.startsWith(PREFIX)) returnHash = location.hash;
    $("nav")?.classList.remove("open");
    location.hash = PREFIX + id;
  }
  async function show(id) {
    ensurePanel();
    panel.hidden = false;
    document.body.classList.add("review-open");
    deck = null; answers = []; index = 0; sheet = null; ending = false; sending = false;
    draw();
    try {
      const data = await api(`/reviews/${encodeURIComponent(id)}`);
      if (decodeHash() !== id) return;
      deck = data.deck;
      if (deck.state === "open") restore();
      ending = deck.state === "open" && index >= deck.cards.length;
    } catch (err) {
      deck = { id, missing: true, cards: [] };
      if (err.status !== 404) toast(err.message);
    }
    draw();
  }
  function hidePanel() {
    closeZoom();
    if (panel) panel.hidden = true;
    document.body.classList.remove("review-open");
    deck = null;
  }
  function close() {
    hidePanel();
    const here = typeof state === "object" && state.view ? viewHash() : returnHash;
    history.replaceState(null, "", here || "#focus");
  }
  function route() {
    const id = decodeHash();
    if (id) { if (deck?.id !== id) show(id); }
    else if (panel && !panel.hidden) hidePanel();
  }
  window.addEventListener("hashchange", route);
  window.addEventListener("load", () => { if (decodeHash()) { returnHash = "#focus"; route(); } });

  return { onBoard, nav, open, isOpen: () => Boolean(panel && !panel.hidden) };
})();
