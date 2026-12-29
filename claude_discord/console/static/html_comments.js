// Only the document and anchor metadata cross into the sandbox.
"use strict";
window.ConsoleHtmlComments = (() => {
  const enabled = () => Boolean(window.ConsoleDevPreview?.enabled("html_comments"));
  const tr = (jp, en) => document.documentElement.lang === "ja" ? jp : en;
  const btn = (text, onclick) => h("button", { type: "button", class: "btn", text, onclick });
  const endpoint = "/html-comments";
  let settings;

  function owner(path) {
    const match = typeof path === "string" && /^\/console\/api\/files\/([1-9]\d{0,18})\/[0-9a-f]{32}\/([^/?#]+)$/.exec(path);
    if (!match || BigInt(match[1]) >= 2n ** 63n) return null;
    try {
      const name = decodeURIComponent(match[2]);
      return !/[/\\\x00-\x1f]/.test(name) && /\.html?$/i.test(name) ? "t" + match[1] : null;
    } catch { return null; }
  }

  function button(path, name) {
    if (!enabled() || !owner(path)) return null;
    const action = btn("💬 " + tr("コメント", "Comments"), () => open(path, name));
    action.title = name;
    return action;
  }

  // Deep links can render before the preview settings arrive.
  function attachment(path, name) {
    if (!owner(path)) return null;
    if (enabled()) return button(path, name);
    const slot = h("span", { hidden: true });
    (settings ||= window.ConsoleDevPreview.load().catch(() => {})).then(() => {
      slot.replaceWith(button(path, name) || "");
    });
    return slot;
  }

  const within = (s, max) => typeof s === "string" && s.length <= max * 2 && [...s].length <= max;
  function selection(type, anchor) {
    if (type === "select" && anchor?.kind === "text") {
      const { exact, prefix = "", suffix = "", start } = anchor;
      if (within(exact, 1000) && exact.trim() && within(prefix, 64) && within(suffix, 64) &&
          Number.isSafeInteger(start) && start >= 0) return { kind: "text", exact, prefix, suffix, start };
    }
    if (type === "pick" && anchor?.kind === "element") {
      const { selector, tag, text = "", box } = anchor;
      if (within(selector, 500) && selector.trim() && within(tag, 32) && tag.trim() && within(text, 200) &&
          Array.isArray(box) && box.length === 4 && [...box].every(n => Number.isFinite(n) && n >= 0 && n <= 1)) {
        return { kind: "element", selector, tag, text, box: [...box] };
      }
    }
    return null;
  }

  const quote = a => h("blockquote", { text: a.kind === "text"
    ? [...a.exact].slice(0, 200).join("") : "<" + a.tag + "> " + a.text });

  function open(path, name) {
    const thread = owner(path);
    if (!enabled() || !thread) return;
    const cards = new Map();
    let frame, acknowledge, ready = false, mode = "text", ratio = 0, restore, timer, revision = "", writes = 0;
    const inner = () => frame?.contentWindow;
    const send = data => inner()?.postMessage(data, "*");
    const stage = h("div", { class: "hc-stage" });
    const lost = h("h3", { text: tr("場所が分からなくなったコメント", "Lost their place"), hidden: true });
    const list = h("div", { class: "hc-list" }, lost);
    const compose = h("div", { class: "hc-compose", hidden: true });
    const side = h("div", { class: "hc-side" }, compose, list);
    const error = h("div", { class: "hc-error", role: "alert" });
    let busy = false;
    const working = h("div", { class: "hc-working", role: "status", hidden: true },
      h("span", { class: "hc-working-bar", "aria-hidden": "true" }), h("span", { text: tr("AIが作業中…", "AI is working…") }));
    const toggle = btn(tr("コメント", "Comments"), () => show(!side.classList.contains("shown")));
    toggle.classList.add("hc-toggle");
    const text = btn(tr("文字を選択", "Select text"), () => setMode("text"));
    const pick = btn(tr("要素を選択", "Pick element"), () => setMode("pick"));
    const dialog = h("dialog", { class: "hc-dialog", "aria-label": name },
      h("div", { class: "hc-bar" }, h("strong", { text: name }), text, pick, toggle,
        h("a", { class: "btn", text: tr("スレッド", "Thread"), href: "/#focus/" + thread, target: "_blank", rel: "noopener" }),
        btn(tr("閉じる", "Close"), () => dialog.close())),
      working, error, h("div", { class: "hc-main" }, stage, side));

    function show(visible) {
      side.classList.toggle("shown", visible);
      toggle.setAttribute("aria-expanded", String(visible));
    }
    function setMode(next) {
      mode = next;
      text.setAttribute("aria-pressed", String(mode === "text"));
      pick.setAttribute("aria-pressed", String(mode === "pick"));
      if (ready) send({ action: "mode", mode });
    }
    function cancel() {
      if (compose.querySelector("textarea:disabled")) return;
      compose.hidden = true;
      compose.replaceChildren();
    }

    function editor(container, id, anchor) {
      const label = id ? tr("返信", "Reply") : tr("コメント", "Comment");
      // Generic recovery cannot restore the selected anchor or reopen this dialog.
      const box = h("textarea", { "data-ephemeral": "", name: "hc:" + path + ":" + (id || ""), rows: id ? 2 : 4, placeholder: label, "aria-label": label });
      const submit = btn(tr("送信", "Send"), submitBody);
      const actions = h("div", { class: "hc-actions" }, id ? null : btn(tr("キャンセル", "Cancel"), cancel), submit);
      container.append(box, actions);
      box.addEventListener("keydown", e => {
        if (!e.isComposing && e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
          e.preventDefault();
          submitBody();
        }
      });
      async function submitBody() {
        const body = box.value.trim();
        if (!body || box.disabled) return;
        if (!within(body, 10000)) {
          error.textContent = tr("10,000文字以内で入力してください", "Limit your message to 10,000 characters");
          return;
        }
        box.disabled = submit.disabled = true;
        const ok = await post(id ? "/" + id + "/replies" : "", id ? { body } : { path, anchor, body });
        box.disabled = submit.disabled = false;
        if (ok) {
          box.value = "";
          if (!id) cancel();
          setBusy(true); // until the next poll says whether the turn has started
        }
      }
      return box;
    }

    async function post(suffix, body) {
      try {
        const { comment, delivery } = await api(endpoint + suffix, { method: "POST", body });
        if (!dialog.open) return;
        writes++;
        update(comment);
        cards.get(comment.id).warning.textContent = delivery === "failed"
          ? tr("保存済み・AIへの送信に失敗しました", "Saved, but not delivered to AI") : "";
        highlight();
        error.textContent = "";
        return true;
      } catch (err) { error.textContent = err.message; }
    }

    function update(comment) {
      const { id, anchor, replies, status } = comment;
      if (!cards.has(id)) {
        const chip = h("span", { class: "hc-chip" });
        const history = h("div");
        const warning = h("div", { class: "hc-error", role: "alert" });
        const resolve = btn(tr("解決", "Resolve"), async () => {
          resolve.disabled = true;
          await post("/" + id + "/resolve", {});
          resolve.disabled = false;
        });
        const node = h("article", {}, h("div", { class: "hc-actions" }, chip, resolve), quote(anchor), history, warning);
        editor(node, id);
        node.addEventListener("click", e => {
          if (e.target.closest("button, textarea")) return;
          send({ action: "scroll", id });
          show(false);
        });
        lost.before(node);
        cards.set(id, { node, chip, history, warning, resolve });
      }
      const card = cards.get(id);
      if (card.comment?.status === status && card.comment.replies.length === replies.length) return false;
      card.comment = comment;
      card.resolve.hidden = status === "resolved";
      card.chip.dataset.status = status;
      card.chip.textContent = chipText(status);
      card.history.replaceChildren(...replies.map(r => h("p", {},
        h("b", { text: r.role === "agent" ? "AI" : tr("あなた", "You") }), " " + r.body)));
      return true;
    }

    function chipText(status) {
      if (status === "needs_agent" && busy) return tr("AIが作業中", "AI is working");
      return { needs_agent: tr("AIの番", "AI's turn"), needs_person: tr("あなたの番", "Your turn"),
        resolved: tr("解決済み", "Resolved") }[status];
    }
    function setBusy(next) {
      if (busy === next) return;
      busy = next;
      working.hidden = !busy;
      for (const card of cards.values()) if (card.comment) card.chip.textContent = chipText(card.comment.status);
    }

    function highlight() {
      if (ready) send({ action: "anchors", comments: Array.from(cards.values(), ({ comment }) => {
        const { id, anchor, status } = comment;
        return { id, anchor, status };
      }) });
    }

    function receive({ source, data }) {
      if (!dialog.open || !source || !data) return;
      if (source !== inner()) return;
      switch (data.type) {
        case "ready":
          if (ready) return;
          ready = true;
          acknowledge?.(true);
          send({ action: "scroll", ratio });
          setMode(mode);
          highlight();
          break;
        case "scroll":
          if (Number.isFinite(data.ratio) && data.ratio >= 0 && data.ratio <= 1) restore?.(data.ratio);
          break;
        case "cancel": setMode("text"); break;
        case "pick":
        case "select": {
          const anchor = selection(data.type, data.anchor);
          if (!anchor) return;
          if (data.type === "pick") setMode("text");
          if (!compose.hidden || document.activeElement instanceof HTMLTextAreaElement) return;
          compose.hidden = false;
          compose.append(quote(anchor));
          show(true);
          side.scrollTop = 0;
          editor(compose, null, anchor).focus();
          break;
        }
        case "placed": {
          if (!Array.isArray(data.missing) || data.missing.length > cards.size) return;
          for (const id of data.missing) {
            if (typeof id !== "string" || !cards.has(id)) return;
          }
          const missing = new Set(data.missing);
          const focused = document.activeElement;
          let count = 0;
          for (const [id, card] of cards) {
            const absent = missing.has(id);
            if (absent) count++;
            if (absent !== Boolean(card.missing)) {
              if (absent) list.append(card.node);
              else lost.before(card.node);
              card.missing = absent;
              if (card.node.contains(focused)) focused.focus({ preventScroll: true });
            }
          }
          lost.hidden = !count;
          break;
        }
        case "focus": {
          const card = cards.get(data.id);
          if (!card || !compose.hidden || document.activeElement instanceof HTMLTextAreaElement) return;
          show(true);
          for (const c of cards.values()) c.node.classList.toggle("selected", c === card);
          card.node.scrollIntoView({ block: "nearest" });
          break;
        }
      }
    }

    // One frame loaded by URL: iOS Safari left a srcdoc frame nested in a sandboxed frame blank.
    async function replace(next) {
      if (ready) {
        ratio = await new Promise(resolve => {
          const fallback = setTimeout(() => resolve(ratio), 400);
          restore = value => { clearTimeout(fallback); resolve(value); };
          send({ action: "getScroll" });
        });
        restore = null;
      }
      if (!dialog.open) return;
      ready = false;
      const src = "/console/api" + endpoint + "/view?" + new URLSearchParams({ path, rev: next });
      // The overlay reports ready on the document's load; an error page never does.
      for (let attempt = 0; attempt < 2; attempt++) {
        const loader = h("iframe", { title: name, sandbox: "allow-scripts", src });
        frame = loader;
        const accepted = await new Promise(resolve => {
          let timeout = setTimeout(() => finish(false), 15000);
          function finish(ok) {
            clearTimeout(timeout);
            acknowledge = null;
            resolve(ok);
          }
          acknowledge = finish;
          loader.addEventListener("load", () => {
            if (!dialog.open || loader !== frame || !acknowledge) return;
            clearTimeout(timeout);
            timeout = setTimeout(() => finish(false), 1500);
          }, { once: true });
          stage.replaceChildren(loader);
        });
        if (!dialog.open) return false;
        if (accepted) return true;
      }
      frame = null;
      stage.replaceChildren(h("div", { class: "hc-error", role: "alert",
        text: tr("HTMLを読み込めませんでした", "Could not load HTML") }),
        btn(tr("再試行", "Retry"), () => {
          stage.replaceChildren();
          revision = "";
          poll();
        }));
      return false;
    }

    async function poll() {
      const version = writes;
      try {
        const data = await api(endpoint + "?" + new URLSearchParams({ path, since: revision }));
        if (!dialog.open) return;
        setBusy(data.working === true);
        let changed = false;
        if (version === writes) for (const comment of data.comments) changed = update(comment) || changed;
        if (typeof data.html === "string") {
          if (!await replace(data.revision)) return;
          revision = data.revision;
        } else if (changed) highlight();
      } catch (err) { error.textContent = err.message; }
      if (dialog.open) timer = setTimeout(poll, 2500);
    }

    dialog.addEventListener("keydown", e => e.stopPropagation());
    dialog.addEventListener("cancel", e => {
      if (!compose.hidden || mode === "pick") {
        e.preventDefault();
        if (mode === "pick") setMode("text");
        else cancel();
      }
    });
    const unregister = window.ConsoleNet.busy(() =>
      Array.from(dialog.querySelectorAll("textarea")).some(box => box.value.length > 0));
    dialog.addEventListener("close", () => {
      unregister();
      acknowledge?.(false);
      clearTimeout(timer);
      window.removeEventListener("message", receive);
      dialog.remove();
    });
    document.body.append(dialog);
    dialog.showModal();
    show(false);
    setMode("text");
    window.addEventListener("message", receive);
    poll();
  }

  return { enabled, button, attachment, open };
})();
