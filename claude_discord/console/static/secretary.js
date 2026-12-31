// The secretary (ADR-0024): a screen built for decisions, not threads. Since ADR-0036 it is
// always in the menu, after Goals and before Focus (#1826); the classic / secretary display-mode switch is gone.
// The server sends it with every board (secretary.py),
// built without a model from the decision requests the asking agents wrote themselves:
//   🔴 Decide now / 👀 To review — cards of at most six lines (what to decide, what it is about,
//      the choices, the deadline), one button per choice, the full request folded under
//      "More". An answer goes to the asking thread through the same reply endpoint as the
//      detail pane, restating the question, and closes the request.
//   🏁 Candidates · 📭 Waiting without a request · ⏸ Stopped threads · 🎯 Unstarted goal tasks —
//      one-tap cards drawn by secquick.js (#1828); the agent's last words quoted, never summarised.
//   🤖 Agents at work (one line each) · ✅ Finished today (🏁 can be confirmed)
// The trial's metrics (which threads were opened, which answers came from a card) are posted
// to /secretary/events as metadata only — never the text.
// Loaded before app.js, which calls on(), rows(), onBoard(), nav(), switcher(), title(), logOpen().
"use strict";

window.ConsoleSecretary = (() => {
  const VIEW = "secretary";
  // The saved display mode (classic / secretary / the retired canvas) means nothing any more.
  localStorage.removeItem("consoleMode");
  const STRINGS = {
    en: {
      title: "🗂 Secretary", mode: "Display mode", classic: "Classic", secretary: "Secretary",
      decide: "🔴 Decide now", review: "👀 To review", working: "🤖 Agents at work", done: "✅ Finished today",
      unexplained: "📭 Waiting on you, without a request",
      unexplained_note: "The agent did not write what it needs. Open the thread to see.",
      calm: "🌿 Nothing to decide right now.", calm_more: "What remains is moving on its own.",
      about: "About: ", deadline: "Deadline: ", sep: ": ", recommended: "recommended", more_detail: "More ▾",
      own_answer: "✏️ Another answer", reply_ph: "Your answer…", send: "Send", open: "Open the thread",
      comment_ph: "Add a note, then tap (optional)", value_ph: "Type it here…", number_ph: "Type a number (e.g. 5,000)…",
      send_checked: "Send the checked ones", pick_one: "Check at least one", need_value: "Type it first",
      value_label: "Value: ", comment_label: "Note: ", list_sep: ", ",
      later: "Later", laterHint: "Move this card to the end of the list; it stays there", laterDone: "Moved to the end of the list",
      defer: "Hold", restore: "Restore", deferred: "⏸ On hold", deferHint: "Take it out of the list, unanswered, until you restore it",
      dismiss: "Dismiss", dismissHint: "Remove this card; no answer is sent",
      sent: "Sent — the agent carries on", since: (r) => `asked ${r}`, confirm: "✓ Confirm done",
      files: "📎 What to look at", preview: "Contents", loading: "Loading…", unreadable: "Could not read this file here; open it.",
      in_thread: "Nothing to look at was attached to this request. Open the thread to check it there.",
      open_to_check: "↗ Open the thread to check",
      show_more: (n) => `Show ${n} more`, answer: (q, a) => `Answer to "${q}": ${a}`,
      files_only: (n) => `(${n} attached file${n === 1 ? "" : "s"})`,
      none_working: "No agent is working right now.", none_done: "Nothing finished yet today.",
      list_more: (n) => `and ${n} more`,
      reasons: { auth: "🔑 sign-in wait", overdue: "overdue", due_soon: "due within 24h", priority: "high priority",
        due: (r) => r.due_at ? `due ${day(r.due_at)}` : "", leverage: (r) => r.ai_minutes ? `unblocks ~${span(r.ai_minutes, "en")} of agent work` : "" },
      kind: { waiting: "❓ question", action: "📋 only you can do it", review: "👀 to review" },
      status: { waiting: "❓ asked you", action: "📋 only you can do it", review: "👀 to review", error: "⚠️ failed" },
      detail_parts: [["about", "What this is about"], ["now", "What is happening, and why now"],
        ["ask", "What to decide"], ["choices", "The choices and what each leads to"],
        ["recommendation", "Recommendation and why"], ["materials", "Material to decide with"],
        ["deadline", "Deadline, and what happens without a decision"]],
    },
    ja: {
      later: "後回し", laterHint: "このカードを一覧の最後に回します。一覧からは消えません", laterDone: "一覧の最後に回しました",
      defer: "保留", restore: "戻す", deferred: "⏸ 保留", deferHint: "未回答のまま一覧から外します。「戻す」を押すまで戻りません",
      dismiss: "消す", dismissHint: "このカードだけを消します。回答は送信しません",
      title: "🗂 秘書", mode: "表示モード", classic: "従来", secretary: "秘書",
      decide: "🔴 今決めること", review: "👀 見てほしいもの", working: "🤖 AIが進めていること", done: "✅ 今日終わったこと",
      unexplained: "📭 説明のない依頼",
      unexplained_note: "AIが判断依頼書を書いていません。スレッドを開いて確かめてください。",
      calm: "🌿 今決めることはありません。", calm_more: "残りはAIが自分で進めています。",
      about: "何の話：", deadline: "期限：", sep: "：", recommended: "おすすめ", more_detail: "詳しく ▾",
      own_answer: "✏️ 別の答え", reply_ph: "答えを書く…", send: "送る", open: "元のスレッドを開く",
      comment_ph: "ひとこと添えて押す（任意）", value_ph: "ここに入力…", number_ph: "数字を入力（例: 5,000）…",
      send_checked: "チェックしたものを送る", pick_one: "1つ以上チェックしてください", need_value: "先に入力してください",
      value_label: "入力: ", comment_label: "ひとこと: ", list_sep: "、",
      sent: "送りました — AIが続きを進めます", since: (r) => `${r}から待ち`, confirm: "✓ 完了にする",
      files: "📎 確認するもの", preview: "中身", loading: "読み込み中…", unreadable: "ここでは読めないファイルです。開いて確認してください。",
      in_thread: "この依頼には確認するものが付いていません。スレッドを開いて、そこで確認してください。",
      open_to_check: "↗ スレッドを開いて確認する",
      show_more: (n) => `ほか ${n} 件を表示`, answer: (q, a) => `「${q}」への回答: ${a}`,
      files_only: (n) => `（添付ファイル ${n} 件）`,
      none_working: "いまAIが進めている作業はありません。", none_done: "今日はまだ終わったものがありません。",
      list_more: (n) => `ほか ${n} 件`,
      reasons: { auth: "🔑 認証待ち", overdue: "期限超過", due_soon: "24時間以内に期限", priority: "優先度が高い",
        due: (r) => r.due_at ? `期限 ${day(r.due_at)}` : "", leverage: (r) => r.ai_minutes ? `解除後 AI 約${span(r.ai_minutes, "ja")}` : "" },
      kind: { waiting: "❓ 質問", action: "📋 本人しかできない作業", review: "👀 確認" },
      status: { waiting: "❓ AIが質問中", action: "📋 本人しかできない作業", review: "👀 確認待ち", error: "⚠️ 失敗" },
      detail_parts: [["about", "1. これは何の話か"], ["now", "2. いま何が起きていて、なぜ今聞くのか"],
        ["ask", "3. 決めてほしいこと"], ["choices", "4. 選択肢と、それぞれ選ぶと何が起きるか"],
        ["recommendation", "5. おすすめと理由"], ["materials", "6. 判断材料"],
        ["deadline", "7. 期限と、決めないとどうなるか"]],
    },
  };
  const S = () => STRINGS[document.documentElement.lang === "ja" ? "ja" : "en"];

  // Since ADR-0036 there is one display mode: the secretary is always in the menu.
  const on = () => true;
  let summary = null;
  // Cards answered here, until the board shows the thread moving: id -> the text sent.
  const sending = new Set();
  const sent = new Map();
  const drafts = {};
  // Per request: the detail is unfolded, the person is writing an answer of their own.
  const openDetail = new Set();
  // Request id -> where its box is drawn: "top" under the card's buttons, "below" under the
  // detail's repeated ones. One box at a time, next to the button that asked for it.
  const writingOwn = new Map();
  // What the person typed into a card's own controls (#1946), per request: the note sent with
  // a tap, the value a field or a value-asking choice takes, the boxes of a multi-select card,
  // and which value-asking choice is open.
  const comments = {};
  const values = {};
  const checked = new Map();
  const asking = new Map();
  // Delivered files the person unfolded, per request (request id -> urls): folded by default,
  // and a redraw (a preview arriving, the board refreshing) keeps whatever the person chose.
  const openFiles = new Map();
  const fileOpen = (card, f) => (openFiles.get(card.request_id) || new Set()).has(f.url);
  function setFileOpen(card, f, open) {
    const urls = new Set(openFiles.get(card.request_id) || []);
    if (open) urls.add(f.url); else urls.delete(f.url);
    if (urls.size) openFiles.set(card.request_id, urls); else openFiles.delete(card.request_id);
  }
  // Card blocks the person expanded past the first few.
  const showAll = new Set();
  const FIRST_CARDS = 3;
  let laterOpen = true;

  function onBoard(next) {
    summary = next;
    // Once a sent card has left "decide now", nothing needs to remember it.
    const live = new Set([...((next && next.decide) || []), ...((next && next.review) || [])].map((c) => c.request_id));
    for (const id of [...sent.keys()]) if (!live.has(id)) sent.delete(id);
    for (const id of [...openDetail]) if (!live.has(id)) openDetail.delete(id);
    for (const map of [writingOwn, checked, asking]) for (const id of [...map.keys()]) if (!live.has(id)) map.delete(id);
    for (const id of [...openFiles.keys()]) if (!live.has(id)) openFiles.delete(id);
  }

  function record(kind, id, extra = {}) {
    // Metrics are best-effort: a failed record never gets in the person's way.
    api("/secretary/events", { method: "POST", quiet: true, body: { kind, item_id: id, mode: on() ? VIEW : "classic", ...extra } })
      .catch((err) => console.warn("secretary: event not recorded", err));
  }
  const logOpen = (id) => { if (id) record("open", id); };

  // The display-mode switch (classic / secretary) was removed with ADR-0036; kept as a no-op
  // so a caller that still asks for it draws nothing.
  const switcher = () => null;

  // The secretary home as a menu entry.
  function nav() {
    const count = summary ? summary.decide.length + (summary.decide_more || 0) + summary.review.length : 0;
    return h("button", { class: state.view === VIEW ? "active" : "", "aria-current": state.view === VIEW ? "page" : null,
      onclick: () => setView(VIEW) }, h("span", { iconText: S().title }),
      h("span", { class: "count" + (count ? " hot" : ""), text: count || "" }));
  }

  const title = () => S().title;

  // The same cards are drawn in the list and in an open family's situation panel.
  function redraw() {
    render();
    const item = state.open && state.items.find((i) => i.id === state.open);
    if (item && window.ConsoleSituation) window.ConsoleSituation.render(item);
  }
  // What the panel's redraw key needs to know about the cards' own state.
  const stateKey = () => JSON.stringify([[...openDetail], [...sent], [...writingOwn], [...asking],
    document.activeElement?.closest(".sec-card")?.dataset.requestId || null]);

  // Retain the connected editing card AND its ancestor chain. Moving even the same
  // textarea into a new card blurs it and cancels IME composition. Surrounding cards
  // and reports still update. A removed, answered or deferred request is not retained.
  // What must stay in place while it is typed in: a decision card's reply box, or any part
  // of a list marked data-keep="<stable key>" (the goals view's forms and pickers) whose
  // text field has the focus. A button with the focus keeps nothing: clicking one is what
  // asks for the redraw.
  const TYPING = "textarea, select, input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit])";
  function keeper(editor) {
    if (!editor || !editor.matches) return null;
    const field = ".sec-reply, .sec-comment, .sec-value";
    const card = editor.matches(field) && editor.closest(".sec-card");
    if (card) return { node: card, find: (root) => [...root.querySelectorAll(".sec-card")].find((n) =>
      n.dataset.requestId === card.dataset.requestId && n.querySelector(field)) };
    const kept = editor.matches(TYPING) && editor.closest("[data-keep]");
    if (kept) return { node: kept, find: (root) => [...root.querySelectorAll("[data-keep]")].find((n) =>
      n.dataset.keep === kept.dataset.keep) };
    return null;
  }

  // Safari never moves the focus to a tapped button, so a field of the tapped card would still
  // hold it and keeper() would keep the card as it was. Let go of it before drawing what the tap
  // asked for; the field's text is kept in its own map.
  function release(card) {
    const active = document.activeElement;
    if (active?.closest?.(".sec-card")?.dataset.requestId === String(card.request_id)) active.blur();
  }

  function replaceContent(container, ...children) {
    const keep = keeper(document.activeElement);
    const card = keep?.node;
    if (!card || !container.contains(card)) { container.replaceChildren(...children); return; }
    const next = document.createDocumentFragment();
    next.append(...children);
    const replacement = keep.find(next);
    if (!replacement) { container.replaceChildren(next); return; }
    const patch = (oldParent, newParent) => {
      if (oldParent === card) return;
      const oldBranch = [...oldParent.children].find((n) => n === card || n.contains(card));
      const newBranch = [...newParent.children].find((n) => n === replacement || n.contains(replacement));
      patch(oldBranch, newBranch);
      const wanted = [...newParent.childNodes].map((n) => n === newBranch ? oldBranch : n);
      for (const n of [...oldParent.childNodes]) if (!wanted.includes(n)) n.remove();
      wanted.forEach((n, i) => {
        if (oldParent.childNodes[i] !== n) oldParent.insertBefore(n, oldParent.childNodes[i] || null);
      });
    };
    patch(container, next);
  }

  // What reaches the thread: the question restated, so the agent knows which one is answered.
  const answerText = (card, text) => S().answer(card.card.title || card.item_title, text);

  // The pasted, dropped or 📎-picked files of a card's own answer wait under this key
  // (paste.js), apart from the thread's chat box, which uses the bare item id.
  const pasteKey = (card) => `card:${card.request_id}`;

  // After a card is answered the person is taken back to the top (the list, or the open
  // family's side panel): the answered card shrinks to one line, so staying where its buttons
  // were would leave them lost in the middle, scrolling back up by hand for the next card.
  // *scroller* is looked up before the answer is sent, while the tapped button is still on the page.
  function scrollerOf(node) {
    for (let el = node && node.parentElement; el; el = el.parentElement) {
      const y = getComputedStyle(el).overflowY;
      if ((y === "auto" || y === "scroll") && el.scrollHeight > el.clientHeight) return el;
    }
    return null;
  }
  function toTop(scroller) {
    if (scroller && scroller.isConnected) scroller.scrollTop = 0;
    // On a phone the page itself may be what scrolls.
    window.scrollTo(0, 0);
  }

  // Resolves true once the answer reached the thread (the focus session moves on only then).
  // *withFiles*: the card's own answer, which may carry attached files (an image, a log).
  // *choice*: what was chosen on the card's own controls; the relay then writes the answer
  // from the stored card and tells the agent it is complete (#1946). *text* is the fallback.
  async function answer(card, text, label, button, withFiles = false, choice = null) {
    text = (text || "").trim();
    const files = withFiles ? window.ConsolePaste.ready(pasteKey(card)) : [];
    if (files === null) { toast(T.paste_wait); return false; }
    if (!text && !files.length) return false;
    if (sending.has(card.request_id) || sent.has(card.request_id)) return false;
    sending.add(card.request_id);
    const inChat = button?.closest("#chat-cards");
    if (button) button.disabled = true;
    const scroller = scrollerOf(button);
    try {
      const body = { text: answerText(card, text || S().files_only(files.length)), request_id: card.request_id };
      if (files.length) body.files = files;
      if (choice) body.choice = choice;
      await api(`/items/${encodeURIComponent(card.id)}/reply`, { method: "POST", body });
      sent.set(card.request_id, label || text || S().files_only(files.length));
      delete drafts[card.request_id];
      if (withFiles) window.ConsolePaste.clear(pasteKey(card));
      const waited = card.since ? Math.max(0, Math.round((Date.now() - Date.parse(card.since)) / 1000)) : null;
      record("answer", card.id, Number.isFinite(waited) ? { waited_seconds: waited } : {});
      toast(S().sent);
      redraw();
      if (!inChat) toTop(scroller);
      refresh();
      return true;
    } catch (err) {
      toast(err.message);
      if (button) button.disabled = false;
      return false;
    } finally {
      sending.delete(card.request_id);
    }
  }

  // The folded full text: the seven parts, Markdown (the draft, the diff, the table) rendered safely.
  function detailBlock(card) {
    const s = S();
    const parts = s.detail_parts.filter(([key]) => card.detail[key]);
    return h("details", { class: "sec-detail", open: openDetail.has(card.request_id) ? "" : null,
      ontoggle: (e) => {
        const was = openDetail.has(card.request_id);
        if (e.target.open) openDetail.add(card.request_id); else openDetail.delete(card.request_id);
        // The controls repeat under an unfolded detail (#1952): draw or drop them.
        if (was !== e.target.open && !sent.has(card.request_id)) { release(card); redraw(); }
      } },
      h("summary", { text: s.more_detail }),
      ...parts.map(([key, heading]) => h("section", { class: "sec-part" },
        h("h4", { text: heading }), h("div", { class: "md" }, MD.render(card.detail[key])))));
  }

  function replyForm(card) {
    const s = S();
    const input = h("textarea", { class: "sec-reply", rows: "6", maxlength: "4000", placeholder: s.reply_ph,
      "aria-label": s.reply_ph, oninput: (e) => { drafts[card.request_id] = e.target.value; twins(e.target, "sec-reply");
        e.target.style.height = `${Math.max(e.target.offsetHeight, e.target.scrollHeight + 2)}px`; } });
    input.value = drafts[card.request_id] || "";
    const sendBtn = h("button", { type: "submit", class: "btn primary", text: s.send });
    // Paste or drop an image (any file) into the box, or pick one with 📎, as in the chat.
    const tray = h("div", { class: "paste-tray", hidden: true });
    const form = h("form", { class: "sec-form", onsubmit: (e) => { e.preventDefault(); answer(card, input.value, null, sendBtn, true); } },
      tray, input, h("div", { class: "sec-form-actions" }, window.ConsolePaste.button(pasteKey(card)), sendBtn));
    window.ConsolePaste.attach(input, pasteKey(card), tray);
    input.addEventListener("keydown", (e) => {
      if (isSendKey(e)) { e.preventDefault(); form.requestSubmit(); }
    });
    return form;
  }

  // The card: at most six lines — what to decide, what it is about, the choices, the deadline —
  // then one button per choice and the folded detail. Answerable without opening anything.
  // What the card asks the person to look at: the files the thread delivered, the first text
  // ones shown inline. Text files are read with the person's own session and drawn as text or
  // sanitised Markdown; anything else is a link (and the Console's preview) as in the chat.
  const TEXT_FILE = /\.(md|markdown|txt|csv|json|ya?ml|log|diff|patch)$/i;
  const MAX_PREVIEW = 6000;
  const previews = new Map(); // url -> text | null (unreadable) | undefined (loading)
  async function loadPreview(url) {
    if (previews.has(url)) return;
    previews.set(url, undefined);
    try {
      const blob = await window.ConsolePreview.fetchBlob(url);
      previews.set(url, (await blob.text()).slice(0, MAX_PREVIEW));
    } catch (err) {
      console.warn("secretary: preview failed", err);
      previews.set(url, null);
    }
    redraw();
  }
  function filesBlock(card) {
    const s = S();
    const files = (card.files || []).filter(f => /^(https?:\/\/|\/(?!\/))/i.test(f.url));
    const P = window.ConsolePreview;
    const attachments = files.map(f => ({ filename: f.name, url: f.url }));
    if (!files.length) return null;
    const shown = files.slice(0, 3).filter((f) => TEXT_FILE.test(f.name));
    // Read a file only once it is unfolded: a long draft stays out of the way until asked for.
    for (const f of shown) if (fileOpen(card, f)) loadPreview(f.url);
    return h("div", { class: "sec-files" },
      h("div", { class: "sec-files-head", text: s.files }),
      ...files.map(f => h("div", { class: "sec-attachment" },
        h("a", { href: f.url, target: "_blank", rel: "noopener noreferrer", text: f.name }),
        P.kind(f.name) ? h("button", { class: "btn", type: "button", text: `👁 ${P.label}`,
          "aria-label": `${P.label} ${f.name}`,
          onclick: () => P.open(f.name, () => P.fetchBlob(f.url),
            () => window.open(f.url, "_blank", "noopener,noreferrer"), { url: f.url, attachments }) }) : null)),
      ...shown.map((f) => {
        const text = previews.get(f.url);
        const body = text === undefined ? h("div", { class: "dim", text: s.loading })
          : text === null ? h("div", { class: "dim", text: s.unreadable })
          : /\.(md|markdown)$/i.test(f.name) ? h("div", { class: "md" }, MD.render(text))
          : h("pre", { class: "sec-preview", text });
        return h("details", { class: "sec-file", open: fileOpen(card, f) ? "" : null,
          ontoggle: (e) => { setFileOpen(card, f, e.target.open); if (e.target.open) loadPreview(f.url); } }, h("summary", { text: `${s.preview}: ${f.name}` }), body);
      }));
  }
  // A review with nothing to look at is not a review: send the person to the thread.
  // A question about a preview is still a decision, even without a file.
  const nothingToSee = (card) => card.kind === "review" && card.material === "none";

  async function dismiss(card, button) {
    button.disabled = true;
    try {
      await api(`/items/${encodeURIComponent(card.id)}/decisions/${card.request_id}`, { method: "DELETE" });
      await refresh();
    } catch (err) { button.disabled = false; toast(err.message); }
  }

  // Later: the order only. The card stays in its list, open, with whatever was typed in it.
  async function postpone(card, button) {
    button.disabled = true;
    try {
      await api(`/items/${encodeURIComponent(card.id)}/decisions/${card.request_id}/later`, { method: "POST" });
      toast(S().laterDone);
      await refresh();
    } catch (err) { toast(err.message); } finally { button.disabled = false; }
  }

  async function defer(card, button) {
    button.disabled = true;
    try {
      await api(`/items/${encodeURIComponent(card.id)}/decisions/${card.request_id}/defer`, {
        method: "POST", body: { deferred: !card.deferred_at },
      });
      writingOwn.delete(card.request_id);
      await refresh();
    } catch (err) { button.disabled = false; toast(err.message); }
  }

  // -- the card's own controls (#1946) --------------------------------------------------
  // A number is a text field with a numeric keyboard (#1963): type=number reports "" for 5,000,
  // 5000円 or full-width digits, so Send would refuse an amount the person did type.
  const INPUT_TYPE = { text: "text", date: "date", time: "time", datetime: "datetime-local", number: "text" };
  function valueField(card, kind, placeholder, multiline) {
    const s = S();
    const hint = placeholder || (kind === "number" ? s.number_ph : s.value_ph);
    const attrs = { class: "sec-value", maxlength: "2000", placeholder: hint, "aria-label": hint,
      inputmode: kind === "number" ? "decimal" : null, oninput: (e) => { values[card.request_id] = e.target.value; twins(e.target, "sec-value"); } };
    const field = multiline ? h("textarea", { ...attrs, rows: "3" }) : h("input", { ...attrs, type: INPUT_TYPE[kind] || "text" });
    field.value = values[card.request_id] || "";
    return field;
  }
  // The same request can be edited in chat, the panel and the secretary list.
  function copies(field, selector) {
    const id = field.closest(".sec-card")?.dataset.requestId;
    return id ? document.querySelectorAll(`.sec-card[data-request-id="${CSS.escape(id)}"] ${selector}`) : [];
  }
  function twins(field, cls) {
    for (const other of copies(field, `.${cls}`)) if (other !== field) other.value = field.value;
  }
  function commentField(card) {
    const s = S();
    const field = h("input", { type: "text", class: "sec-comment", maxlength: "2000", placeholder: s.comment_ph,
      "aria-label": s.comment_ph, oninput: (e) => { comments[card.request_id] = e.target.value; twins(e.target, "sec-comment"); } });
    field.value = comments[card.request_id] || "";
    return field;
  }
  // Send what was chosen. The text is only what the thread shows if the relay cannot write
  // the answer from the card (an older relay); the relay normally replaces it.
  async function choose(card, indices, button) {
    const s = S();
    const rid = card.request_id;
    const picked = indices.map((i) => card.card.options[i]);
    const value = (values[rid] || "").trim();
    const comment = (comments[rid] || "").trim();
    const text = [picked.map((o) => `${o.label} — ${o.effect}`).join(" / ") || value,
      value && picked.length ? `${s.value_label}${value}` : "", comment ? `${s.comment_label}${comment}` : ""]
      .filter(Boolean).join("\n");
    const label = picked.map((o) => o.label).join(s.list_sep) || value;
    const ok = await answer(card, text, label, button, false, { options: indices, value, comment });
    if (ok) { delete values[rid]; delete comments[rid]; checked.delete(rid); asking.delete(rid); }
    return ok;
  }
  function needValue(card, field) {
    if ((values[card.request_id] || "").trim()) return false;
    field.focus();
    toast(S().need_value);
    return true;
  }
  function valueRow(card, field, onSend, lead) {
    const send = h("button", { type: "button", class: "btn primary", text: S().send,
      onclick: (e) => { if (!needValue(card, field)) onSend(e.currentTarget); } });
    if (field.tagName === "INPUT") field.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); send.click(); }
    });
    return h("div", { class: "sec-value-row" }, lead ? h("span", { class: "dim", text: lead }) : null, field, send);
  }
  // "3,000", "¥3,000", "３０００円": a number with a short unit, not a sentence that contains a digit.
  const IS_NUMBER = /^[-+]?[^\s\w]?\s*[0-9０-９][0-9０-９,，.．]*\s*\S{0,4}$/;
  // A choice that asks for a value (another day, which year) opens a field instead of sending.
  function optionButton(card, o, i) {
    const open = asking.get(card.request_id) === i;
    return h("button", { type: "button", class: o.recommended ? "btn primary" : "btn",
      "aria-expanded": o.input ? String(open) : null, text: o.input ? `${o.label} ✎` : o.label,
      onclick: (e) => {
        if (!o.input) { choose(card, [i], e.currentTarget); return; }
        // A note typed first is the text or number this choice asks for: send it, not a second field.
        const rid = card.request_id, note = (comments[rid] || "").trim();
        if (!open && note && (o.input === "text" || (o.input === "number" && IS_NUMBER.test(note)))) {
          const before = values[rid];
          values[rid] = note; comments[rid] = "";
          choose(card, [i], e.currentTarget).then((ok) => { if (!ok) { values[rid] = before; comments[rid] = note; } });
          return;
        }
        if (open) asking.delete(card.request_id); else asking.set(card.request_id, i);
        release(card);
        redraw();
      } });
  }
  // Where the card's own-answer box is: null, "top" or "below". A folded detail has no "below".
  function ownPlace(card) {
    const place = writingOwn.get(card.request_id);
    return place ? (place === "below" && openDetail.has(card.request_id) ? "below" : "top") : null;
  }
  function ownButton(card, place) {
    const writing = ownPlace(card) === place;
    return h("button", { type: "button", class: "chip", "aria-expanded": writing ? "true" : "false",
      onclick: (e) => {
        if (writing) writingOwn.delete(card.request_id); else writingOwn.set(card.request_id, place);
        // The same card may be on screen more than once (chat, panel, list): stay on this one.
        const cards = () => [...document.querySelectorAll(`.sec-card[data-request-id="${card.request_id}"]`)];
        const at = cards().indexOf(e.currentTarget.closest(".sec-card"));
        release(card);
        redraw();
        // Under a long detail the box must be in view and ready to type in.
        if (!writing && place === "below") {
          cards()[at]?.querySelector(".sec-controls-below .sec-reply")?.focus();
        }
      },
      text: S().own_answer });
  }
  function multiControls(card, place) {
    const s = S();
    const c = card.card;
    const rid = card.request_id;
    if (!checked.has(rid)) checked.set(rid, new Set(c.options.flatMap((o, i) => o.recommended ? [i] : [])));
    const set = checked.get(rid);
    const boxes = h("ul", { class: "sec-checks" }, ...c.options.map((o, i) => h("li", {}, h("label", {},
      h("input", { type: "checkbox", checked: set.has(i) ? "" : null,
        "data-box": String(i), onchange: (e) => {
          if (e.target.checked) set.add(i); else set.delete(i);
          for (const box of copies(e.target, `.sec-checks input[data-box="${i}"]`)) box.checked = e.target.checked;
        } }),
      h("b", { text: o.label }), o.effect && o.effect !== o.label ? document.createTextNode(`${s.sep}${o.effect}`) : null))));
    const send = h("button", { type: "button", class: "btn primary", text: s.send_checked, onclick: (e) => {
      const picked = [...set].sort((a, b) => a - b);
      if (!picked.length) { toast(s.pick_one); return; }
      choose(card, picked, e.currentTarget);
    } });
    return [boxes, commentField(card), h("div", { class: "sec-buttons" }, send, ownButton(card, place))];
  }
  function inputControls(card) {
    const c = card.card;
    const spec = c.input || { kind: "text" };
    const field = valueField(card, spec.kind, spec.placeholder, spec.multiline);
    const chips = (spec.suggestions || []).map((t) => h("button", { type: "button", class: "chip sec-suggest", text: t,
      onclick: () => { values[card.request_id] = t; field.value = t; twins(field, "sec-value"); field.focus(); } }));
    return [valueRow(card, field, (button) => choose(card, [], button)),
      chips.length ? h("div", { class: "sec-chips" }, ...chips) : null,
      c.options.length ? h("div", { class: "sec-buttons" }, ...c.options.map((o, i) => optionButton(card, o, i))) : null];
  }
  function choiceControls(card, place) {
    const c = card.card;
    const out = [commentField(card),
      h("div", { class: "sec-buttons" }, ...c.options.map((o, i) => optionButton(card, o, i)), ownButton(card, place))];
    const i = asking.get(card.request_id);
    const o = i === undefined ? null : c.options[i];
    if (o) out.push(valueRow(card, valueField(card, o.input), (button) => choose(card, [i], button), `${o.label}${S().sep}`));
    return out;
  }
  function controls(card, place) {
    const type = card.card.type || "choice";
    if (type === "multi") return multiControls(card, place);
    if (type === "input") return inputControls(card);
    return choiceControls(card, place);
  }

  // Why the card ranks here (ADR-0041): a code, or a function of the card's rank facts.
  function day(iso) {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? "" : `${d.getMonth() + 1}/${d.getDate()}`;
  }
  function span(minutes, lang) {
    if (minutes >= 60) return lang === "ja" ? `${Math.round(minutes / 60)}時間` : `${Math.round(minutes / 60)}h`;
    return lang === "ja" ? `${minutes}分` : `${minutes} min`;
  }
  function reasonTags(card, s) {
    return (card.reasons || [])
      .map((code) => {
        const word = s.reasons[code];
        return typeof word === "function" ? word(card.rank || {}) : word;
      })
      .filter(Boolean)
      .map((text) => h("span", { class: "tag hot", text }));
  }

  function decisionCard(card) {
    const s = S();
    const c = card.card;
    const head = h("div", { class: "sec-meta" },
      h("span", { class: "tag", text: s.kind[card.kind] || card.kind }),
      ...reasonTags(card, s),
      card.since ? h("span", { class: "dim", text: s.since(rel(card.since)) }) : null,
      card.place ? h("span", { class: "tag place", text: `📍 ${card.place}` }) : null,
      h("button", { type: "button", class: "guide-link sec-thread", title: s.open, onclick: () => openItem(card.id),
        text: `↗ ${card.item_title}` }),
      card.deferred_at ? null : h("button", { type: "button", class: "chip sec-postpone", text: s.later,
        title: s.laterHint, onclick: (e) => postpone(card, e.currentTarget) }),
      h("button", { type: "button", class: "chip sec-defer", text: card.deferred_at ? s.restore : s.defer,
        title: s.deferHint, onclick: (e) => defer(card, e.currentTarget) }),
      h("button", { type: "button", class: "chip sec-dismiss", text: s.dismiss, title: s.dismissHint,
        onclick: (e) => dismiss(card, e.currentTarget) }));
    const body = [
      h("h3", { class: "sec-title", text: `${card.kind === "review" ? "👀" : "🔴"} ${c.title}` }),
      h("div", { class: "sec-context" }, h("span", { class: "dim", text: s.about }), document.createTextNode(c.context)),
      // A multi-select card lists its options as the boxes themselves.
      (c.type || "choice") === "multi" || !c.options.length ? null
        : h("ul", { class: "sec-options" }, ...c.options.map((o) => h("li", { class: o.recommended ? "rec" : "" },
          h("b", { text: o.label }), o.recommended ? h("span", { class: "tag rec", text: s.recommended }) : null,
          document.createTextNode(`${s.sep}${o.effect}`)))),
      h("div", { class: "sec-deadline" }, h("span", { class: "dim", text: s.deadline }), document.createTextNode(c.deadline)),
    ];
    if (card.deferred_at) {
      return h("li", { class: "sec-card deferred", "data-item-id": card.id, "data-request-id": String(card.request_id) }, head,
        h("h3", { class: "sec-title", text: c.title }),
        h("div", { class: "sec-context", text: c.context }), detailBlock(card));
    }
    body.push(filesBlock(card));
    if (sent.has(card.request_id)) {
      return h("li", { class: "sec-card sent", "data-item-id": card.id, "data-request-id": String(card.request_id) }, head, ...body,
        h("div", { class: "sec-sent", text: `✅ ${s.sent}: ${sent.get(card.request_id)}` }));
    }
    // Inside its own thread the button would reopen what is already open: answer here instead.
    if (nothingToSee(card) && card.id !== state.open) {
      return h("li", { class: "sec-card no-material", "data-item-id": card.id, "data-request-id": String(card.request_id) }, head, ...body,
        h("div", { class: "sec-note", text: S().in_thread }),
        h("div", { class: "sec-buttons" }, h("button", { type: "button", class: "btn primary",
          onclick: () => openItem(card.id), text: S().open_to_check })));
    }
    const own = ownPlace(card);
    return h("li", { class: "sec-card", "data-item-id": card.id, "data-request-id": String(card.request_id) }, head, ...body,
      ...controls(card, "top"), own === "top" ? replyForm(card) : null, detailBlock(card),
      // Read to the end of the detail, answer there: no scrolling back up (#1952).
      openDetail.has(card.request_id) ? h("div", { class: "sec-controls-below" },
        ...controls(card, "below").filter(Boolean), own === "below" ? replyForm(card) : null) : null);
  }

  function line(entry, extra) {
    return h("li", { class: "sec-line" },
      h("button", { type: "button", class: "guide-link", onclick: () => openItem(entry.id), text: entry.title || entry.id }),
      entry.since ? h("span", { class: "dim", text: rel(entry.since) }) : null, extra || null);
  }

  function block(cls, heading, entries, empty, more, note) {
    const s = S();
    return h("li", { class: `sec-block ${cls}` }, h("div", { class: "sec-head", text: heading }),
      note ? h("div", { class: "dim sec-note", text: note }) : null,
      entries.length ? h("ul", { class: "sec-lines" }, ...entries) : h("div", { class: "dim", text: empty }),
      more ? h("div", { class: "dim", text: s.list_more(more) }) : null);
  }

  function cardBlock(cls, heading, cards, more) {
    const s = S();
    const shown = showAll.has(cls) ? cards : cards.slice(0, FIRST_CARDS);
    const hidden = cards.length - shown.length + (more || 0);
    return h("li", { class: `sec-block ${cls}` }, h("div", { class: "sec-head", text: heading }),
      h("ul", { class: "sec-cards" }, ...shown.map(decisionCard)),
      hidden ? h("button", { type: "button", class: "guide-link", onclick: () => { showAll.add(cls); render(); },
        text: s.show_more(hidden) }) : null);
  }

  // The rows app.js draws for the secretary view: blocks only, no thread rows.
  function rows() {
    const s = S();
    const sum = summary || { decide: [], review: [], unexplained: [], working: [], done_today: [], calm: true };
    const out = [];
    if (sum.decide.length) out.push(cardBlock("sec-decide", s.decide, sum.decide, sum.decide_more));
    else out.push(h("li", { class: "sec-block sec-decide" }, h("div", { class: "sec-head", text: s.decide }),
      h("div", { class: "guide-calm", text: s.calm }), sum.calm ? h("div", { class: "dim", text: s.calm_more }) : null));
    if (sum.review.length) out.push(cardBlock("sec-review", s.review, sum.review, sum.review_more));
    // Candidates, waits without a request, stopped threads and unstarted goal tasks: one-tap
    // cards (secquick.js, #1828).
    const quick = window.ConsoleSecretaryQuick;
    if (quick) out.push(...quick.blocks(sum));
    else if (sum.unexplained.length) {
      out.push(block("sec-unexplained", s.unexplained, sum.unexplained.map((e) => line(e,
        h("span", { class: "tag", text: s.status[e.status] || e.status }))), "", sum.unexplained_more, s.unexplained_note));
    }
    const confirm = (entry) => entry.candidate ? h("button", { type: "button", class: "chip",
      onclick: () => window.ConsoleFinish.finish(entry.id), text: s.confirm }) : null;
    out.push(block("sec-working", s.working, sum.working.map((e) => line(e)), s.none_working, sum.working_more));
    // A candidate with its own card above is not listed again here.
    const carded = quick ? quick.candidateIds(sum) : new Set();
    const hide = hidingDone();
    const doneToday = sum.done_today.filter((e) => !carded.has(e.id) && (!hide || e.candidate));
    if (!hide || doneToday.length) out.push(block("sec-done", s.done, doneToday.map((e) => line(e, confirm(e))), s.none_done, 0));
    // What proceeds when nobody answers (decisiondefaults.js): folded, last.
    const defaults = window.ConsoleDecisionDefaults?.block();
    if (defaults) out.push(defaults);
    // On hold: still open, so shown, but at the very bottom.
    if (sum.deferred?.length) out.push(h("li", { class: "sec-block sec-later" },
      h("details", { open: laterOpen, ontoggle: (e) => { laterOpen = e.currentTarget.open; } }, h("summary", { text: `${s.deferred} · ${sum.deferred.length + (sum.deferred_more || 0)}` }),
        h("ul", {}, cardBlock("sec-deferred", s.deferred, sum.deferred, sum.deferred_more)))));
    return out.map((node) => ({ node }));
  }

  // The open requests of some threads (a family), drawn as the same cards: situation.js shows
  // them as "needed from you", so one request has one card wherever it appears.
  function cardsFor(threadIds) {
    const all = summary ? [...summary.decide, ...summary.review] : [];
    return all.filter((c) => threadIds.has(c.thread_id));
  }
  // Cards put off with "Later": still open, so their thread keeps showing them (folded).
  function deferredFor(threadIds) {
    return (summary?.deferred || []).filter((c) => threadIds.has(c.thread_id));
  }

  return { replaceContent, scrollerOf, toTop, on, onBoard, rows, nav, switcher, title, logOpen, cardsFor, deferredFor, card: decisionCard, stateKey, VIEW,
    answer, filesBlock, nothingToSee, strings: () => S(), all: () => (summary ? [...summary.decide, ...summary.review] : []) };
})();
