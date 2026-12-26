"use strict";

// A small chat window on an ordinary thread: the first question starts it with the AI picked
// here, the replies go to it, and the window shows its messages as the thread view does.
window.ConsoleQuickAsk = (() => {
  const STRINGS = {
    ja: {ask:"AIに質問", send:"送信", close:"閉じる", model:"モデル", next:"続けて質問",
      fresh:"新しい質問", open:"スレッドを開く", pending:"回答中…", failed:"送信できませんでした。"},
    en: {ask:"Ask AI", send:"Send", close:"Close", model:"Model", next:"Ask a follow-up",
      fresh:"New question", open:"Open thread", pending:"Thinking…", failed:"Could not send."},
  };
  const labels = () => STRINGS[LANG];
  const key = "console.quickAsk.ai";
  const itemKey = "console.quickAsk.item"; // the window's current thread, to come back to
  const POLL_MS = 2000;
  // The AI is picked with the Console's usual picker and remembered here; the relay validates it.
  function stored() {
    try {
      const ai = JSON.parse(localStorage.getItem(key));
      if (ai && ["claude","codex","pi","antigravity"].includes(ai.backend)) return ai;
    } catch { /* fall through to the default */ }
    return {backend:"claude", model:"haiku", effort:null};
  }

  function open() {
    if (!window.ConsoleDevPreview?.enabled("quickask")) return;
    if (document.querySelector(".qa-window") || $("help").dataset.mode === "login") return;
    const t = labels();
    let item = localStorage.getItem(itemKey), sig = null, messages = [], timer = null, sending = false;
    let waitFor = null; // after a send: the agent messages already there, and when it was sent
    const dialog = h("dialog", {class:"qa-window", "aria-label":t.ask});
    const close = h("button", {class:"icon-btn", type:"button", "aria-label":t.close, text:"×", onclick:()=>dialog.close()});
    let ai = stored();
    const model = h("button", {class:"btn qa-ai", type:"button", "aria-label":t.model, "aria-haspopup":"dialog",
      text:window.ConsoleBackend.summary(ai), onclick:()=>window.ConsoleBackend.open(scope, model)});
    const catalog = async () => {
      const c = await api("/quick-ask/ai?backend="+encodeURIComponent(ai.backend));
      if (ai.model === undefined) ai.model = c.model; // a new backend starts on its default
      return {...c, model:ai.model, effort:ai.effort};
    };
    const scope = {title:t.model, note:"", host:dialog, load:catalog,
      apply: async (name, arg) => {
        ai = name === "backend" ? {backend:arg, model:undefined, effort:null} : {...ai, [name]:arg};
        const c = await catalog();
        localStorage.setItem(key, JSON.stringify(ai));
        model.textContent = window.ConsoleBackend.summary(ai);
        return {catalog:c};
      }};
    const log = h("div", {class:"qa-log", role:"log"});
    const status = h("div", {role:"status"});
    const input = h("textarea", {rows:2, maxlength:2000, autofocus:true, autocomplete:"off",
      "data-ephemeral":true, "aria-label":t.ask, placeholder:t.ask});
    const send = h("button", {class:"btn primary", type:"submit", text:t.send});
    const fresh = h("button", {class:"btn qa-fresh", type:"button", text:t.fresh, onclick:reset});
    const view = h("button", {class:"btn qa-open", type:"button", text:t.open,
      onclick:()=>{ const id = item; dialog.close(); openItem(id); }});
    const actions = h("div", {class:"qa-actions"}, fresh, view);
    const form = h("form", {onsubmit:ask}, input, send);
    dialog.append(h("header", {}, h("strong", {text:t.ask}), model, close), log, status, actions, form);
    dialog.addEventListener("close", () => { clearTimeout(timer); dialog.remove(); }, {once:true});
    dialog.addEventListener("keydown", e => {
      e.stopPropagation();
      if (e.target === input && e.key === "Enter" && !e.isComposing && e.keyCode !== 229 && !e.shiftKey) {
        e.preventDefault();
        form.requestSubmit();
      }
    });
    document.body.append(dialog);
    dialog.showModal();
    draw();
    if (item) follow();

    // The thread's AI is fixed once it starts; the picker chooses for the next new question.
    function draw() {
      model.disabled = Boolean(item) || sending;
      actions.hidden = !item;
      input.placeholder = item ? t.next : t.ask;
      send.disabled = input.readOnly = sending;
    }
    function reset() {
      clearTimeout(timer);
      localStorage.removeItem(itemKey);
      item = sig = waitFor = null;
      messages = [];
      log.replaceChildren();
      status.textContent = "";
      draw();
      input.focus();
    }
    // The human spoke last, or nothing is stored yet; a running turn may still write more.
    const answerDue = () => messages.filter(m => m.kind !== "activity").pop()?.kind !== "agent";
    const running = () => { const i = state.byId.get(item); return Boolean(i && (i.running || i.queued)); };
    const agents = () => messages.filter(m => m.kind === "agent").length;
    // A just-sent question may not be stored or marked running yet; wait for a new answer (10 min at most).
    const awaiting = () => Boolean(waitFor && agents() <= waitFor.agents && Date.now() - waitFor.at < 600000);
    async function follow() {
      clearTimeout(timer);
      const id = item;
      try {
        const data = await api(`/items/${encodeURIComponent(id)}/messages?limit=50${sig ? "&since="+encodeURIComponent(sig) : ""}`);
        if (!dialog.open || item !== id) return;
        if (!data.unchanged) {
          messages = data.messages || [];
          const end = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
          log.replaceChildren(...messages.filter(m => m.kind !== "activity").map(messageNode));
          if (end) log.scrollTop = log.scrollHeight;
        }
        sig = data.sig || null;
      } catch (err) {
        if (!dialog.open || item !== id) return;
        if (err.status === 404) { reset(); return; } // the thread is gone: start over
      }
      const due = awaiting() || answerDue() || running();
      status.textContent = due ? t.pending : "";
      if (due) timer = setTimeout(follow, POLL_MS);
    }
    async function ask(e) {
      e.preventDefault();
      const question = input.value.trim();
      if (!question || sending) return;
      sending = true;
      waitFor = {agents:agents(), at:Date.now()};
      draw();
      status.textContent = t.pending;
      try {
        if (item) {
          await api(`/items/${encodeURIComponent(item)}/reply`, {method:"POST", body:{text:question}});
        } else {
          // The agent receives title + note: later lines go in the note, as in the capture box.
          // A first line over the title limit (200) is shortened there and sent whole in the note.
          const [line, ...rest] = question.split("\n");
          const long = Array.from(line).length > 200;
          const title = long ? Array.from(line).slice(0,120).join("")+"…" : line;
          const note = long ? question : rest.join("\n").trim();
          const data = await api("/items", {method:"POST", body:{title, ...(note ? {note} : {}), start:true, ai}});
          item = data.item.id;
          localStorage.setItem(itemKey, item);
          if (data.start_error) throw new Error(data.start_error); // the item stays: Open thread retries it
        }
        input.value = "";
        if (dialog.open) follow();
        refresh();
      } catch (err) {
        waitFor = null;
        status.textContent = `${t.failed} ${err.message || ""}`.trim();
      } finally {
        sending = false;
        if (dialog.open) { draw(); input.focus(); }
      }
    }
  }

  function decorate(node) {
    node.textContent = labels().ask;
    node.title = labels().ask + " (Alt+Q)";
    return node;
  }
  function wire() {
    decorate($("quick-ask")).addEventListener("click", open);
    window.addEventListener("console-language-change", () => decorate($("quick-ask")));
    document.addEventListener("keydown", e => {
      if (e.altKey && !e.metaKey && !e.ctrlKey && e.code === "KeyQ" && !e.isComposing) {
        e.preventDefault();
        open();
      }
    });
  }
  return {wire, button:()=>decorate(h("button", {type:"button", class:"btn qa-detail", onclick:open}))};
})();
