// Finishing a thread from the detail header. One click marks it done; the safety net is
// the toast that follows every finish (button or the "e" key), whose Undo reopens it, and
// a done thread's header offers Reopen for later. While a finish is in flight the button
// is disabled, so the second click of a double-click changes nothing.
// Finishing the open item also leaves it, as the back button would: on a phone that is
// one tap saved per task. With Ebi Workspace the server checks the Obsidian task off
// (or logs the conversation) and the toast says so.
// Loaded before app.js, which pins button() to the header's top-right corner and calls finish() for "e".
"use strict";

window.ConsoleFinish = (() => {
  const UNDO_MS = 10000;

  // Snapshot a post-order list: descendants must finish before their parent.
  function targets(ids) {
    const seen = new Set(), result = [];
    const visit = id => {
      if (seen.has(id)) return;
      seen.add(id);
      for (const item of state.items) if (item.parent_id === id) visit(item.id);
      if (state.byId.get(id)?.bucket !== "done") result.push(id);
    };
    ids.forEach(visit);
    return result;
  }
  async function completeMany(ids, progress = () => {}) {
    const parents = new Map(state.items.map(i => [i.id,i.parent_id]));
    const errors = new Map(), completed = [], workspace = [];
    for (const id of ids) {
      const failedBelow = [...errors.keys()].some(child => {
        const seen = new Set();
        for (let parent = parents.get(child); parent && !seen.has(parent); parent = parents.get(parent)) {
          if (parent === id) return true;
          seen.add(parent);
        }
        return false;
      });
      if (failedBelow) {
        errors.set(id, document.documentElement.lang === 'ja' ? '子の完了に失敗したため未完了のままです' : 'A child failed; parent remains open');
      } else {
        try {
          const result = await api(`/items/${encodeURIComponent(id)}/done`, {method:'POST',body:{}});
          completed.push(id);
          if (result?.workspace) workspace.push(result.workspace);
        }
        catch (err) { errors.set(id,err.message); }
      }
      progress(completed.length+errors.size);
    }
    return {completed,errors,workspace};
  }
  let finishing = false;
  async function finish(id) {
    if (finishing) return;
    finishing = true;
    renderDetail();
    try {
      const name = state.byId.get(id)?.title || state.byId.get(id)?.thread_name || id;
      const result = await completeMany(targets([id]));
      if (result.completed.includes(id) && state.open === id) closeItem();
      await refresh();
      if (result.errors.size) {
        toast([...result.errors].map(([key,error]) => `${state.byId.get(key)?.title || key}: ${error}`).join(' · '));
      } else if (result.completed.length) undoToast(id,result.completed,name,result.workspace);
    } finally { finishing = false; renderDetail(); }
  }

  async function reopen(id) {
    try {
      await api(`/items/${encodeURIComponent(id)}/reopen`, { method: "POST", body: {} });
      toast(T.reopened);
      await refresh();
    } catch (err) { toast(err.message); }
  }

  // One line on what happened to the notes: checked off, logged, or why not.
  function workspaceNote(results) {
    const ja = document.documentElement.lang === "ja";
    const failed = results.find(r => r.error);
    if (failed) return ja ? `⚠️ Obsidian未更新: ${failed.error}` : `⚠️ Obsidian not updated: ${failed.error}`;
    const changed = results.filter(r => r.changed);
    if (!changed.length) return "";
    if (changed.some(r => r.task)) return ja ? "🗂️ Obsidianのタスクを完了に" : "🗂️ Obsidian task checked";
    return ja ? "🗂️ Obsidianに記録" : "🗂️ Logged in Obsidian";
  }

  function undoToast(id, ids = [id], name = null, workspace = []) {
    const item = state.byId.get(id);
    name ||= (item && (item.title || item.thread_name)) || id;
    const note = workspaceNote(workspace);
    const t = h("div", { class: "toast undo", role: "status" },
      h("span", { text: `✅ ${T.finished}: ${name.slice(0, 40)}` + (note ? ` · ${note}` : "") }),
      h("button", { class: "btn", type: "button", text: `↩ ${T.undo}`,
        onclick: async () => { t.remove(); for (const key of ids) await reopen(key); } }));
    showToast(t);
    setTimeout(() => t.remove(), UNDO_MS);
  }

  // The same state hands back the same node, so a board poll cannot replace the
  // button while it is being pressed.
  let cached = { key: null, node: null };
  function button(item) {
    const count = item.bucket === "done" ? 0 : targets([item.id]).length;
    const key = [item.id, item.bucket === "done", count, finishing, document.documentElement.lang].join("|");
    if (cached.key !== key) cached = { key, node: render(item, count) };
    return cached.node;
  }

  function render(item, count) {
    if (item.bucket === "done") {
      return h("button", { class: "btn d-finish", type: "button", title: T.reopen_hint,
        onclick: () => reopen(item.id), text: `↩ ${T.reopen}` });
    }
    const label = count > 1 ? (document.documentElement.lang === "ja" ? `親子${count}件を完了` : `Complete family (${count})`) : T.finish;
    return h("button", { class: "btn d-finish", type: "button",
      title: T.finish_hint, "aria-live": "polite", disabled: finishing,
      onclick: () => finish(item.id),
      text: finishing ? T.loading : `✅ ${label}` });
  }

  return { button, finish, reopen, targets, completeMany, undoToast };
})();
