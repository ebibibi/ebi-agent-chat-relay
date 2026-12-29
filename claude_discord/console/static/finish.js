// Finishing a thread from the detail header. Review Workspace handoffs first; the safety net is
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

  const closeout = `Please wrap up this thread.

1. Record the results in Obsidian and update the tasks, status, and daily note.
2. Verify commits, pushes, CI results, and integration into the authoritative copies.
3. Check for uncommitted changes and untracked files. Preserve anything needed.
4. Safely remove all worktrees created by this thread, including Obsidian worktrees.
5. Check the authoritative copies directly to confirm the changes are present and verify that the worktrees are gone.

Leave other sessions' changes untouched. Never force removal.
If integration is pending, register a wait for automatic resumption and follow through to completion.
Mark this thread as a completion candidate only after all steps are complete.`;

  function insertCloseout(id) {
    if (state.open !== id) openItem(id);
    if (state.open !== id) return;
    const box = document.getElementById("reply");
    if (!box) return;
    if (!box.value.includes(closeout)) {
      box.value = box.value.trim() ? box.value + "\n\n" + closeout : closeout;
      box.dispatchEvent(new Event("input", { bubbles: true }));
    }
    box.focus();
  }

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
  async function review(ids) {
    if (!ids.length || (!window.ConsoleWorkspace?.available() &&
        !ids.some(id => state.byId.get(id)?.workspace_path))) return true;
    const ja = document.documentElement.lang === "ja";
    const [reports, goals] = await Promise.all([
      api("/workspace/handoff", {method:"POST", body:{ids}}).catch(() => null),
      api("/goals").then(data => data.goals).catch(() => null),
    ]);
    const unknown = ja ? "未確認" : "Unverified";
    const title = ja ? "完了前に引き継ぎを確認" : "Review handoff before finishing";
    const link = (href, text) => h("a", {href, text, target:"_blank", rel:"noopener"});
    function section(id, end) {
      const report = reports?.[id];
      const item = state.byId.get(id);
      const related = goals?.filter(g => g.items?.includes(id)) || [];
      const rows = report?.tasks || [];
      const role = row => row.text.includes("🧑") ? (ja ? "本人" : "You") :
            row.text.includes("⏳") ? (ja ? "相手待ち" : "Waiting") :
            row.text.includes("🤖") ? "AI" : (ja ? "担当未指定" : "Unassigned");
      const counts = new Map();
      for (const row of rows.filter(r => !r.done)) {
        const key = role(row);
        counts.set(key, (counts.get(key) || 0) + 1);
        if (!row.due) {
          const missing = ja ? "日付なし" : "No date";
          counts.set(missing, (counts.get(missing) || 0) + 1);
        }
      }
      const summary = report?.open == null ? unknown :
        (ja ? `確認できたTODO ${rows.length}件 · 未完了 ${report.open}件 · 最短期限` :
          `Linked TODOs ${rows.length} · Open ${report.open} · Earliest due`) + " " + (report.earliest || "—");
      return h("section", {}, h("h3", {text:item?.title || item?.thread_name || id}),
        item?.thread_id ? h("button", {type:"button", class:"btn",
          text:ja ? "終了処理の依頼文を挿入" : "Insert wrap-up prompt",
          onclick:()=>{ end(false); insertCloseout(id); }}) : null,
        h("div", {}, "🎯 ", related.length ? related.map(g => link("#page/goals-preview/" + encodeURIComponent("p:" + g.id), g.title)) : unknown),
        h("strong", {text:summary}),
        h("div", {text:[...counts].map(([k,n]) => k + " " + n + (ja ? "件" : "")).join(" · ")}),
        h("ul", {}, rows.map(row => {
          const owner = role(row);
          const path = ["02_Contexts", ...row.path.split("/"), row.file].map(encodeURIComponent).join("/");
          return h("li", {}, row.done ? "✅ " : "□ ", owner + " · " + row.text + " ",
            link("#note/" + path, row.path + "/" + row.file + " L" + row.line));
        })));
    }
    return new Promise(resolve => {
      const end = value => { dialog.remove(); resolve(value); };
      const dialog = h("dialog", {class:"handoff-dialog", "aria-label":title, style:{overflowWrap:"anywhere"},
        onkeydown:event=>{
          event.stopPropagation();
          if (event.key === "Escape") { event.preventDefault(); end(false); }
        }, oncancel:()=>end(false), onclose:()=>end(false)},
        h("button", {type:"button", class:"btn", text:ja ? "戻る" : "Go back", onclick:()=>end(false)}),
        h("h2", {text:title}),
        h("p", {text:ja ? "⚠️ 会話との関連を確認できた行だけを表示しています。登録漏れや担当・期限の抜けがあれば、戻って追記してください。" :
          "⚠️ Only confirmed links are shown. Go back to record missing tasks, owners or deadlines."}),
        ids.map(id => section(id, end)),
        h("button", {type:"button", class:"btn", text:ja ? "確認して完了" : "Confirm and finish", onclick:()=>end(true)}));
      document.body.append(dialog);
      dialog.showModal();
    });
  }

  // `reviewed`: the caller already showed the handoff (confirm.js), so no dialog.
  async function completeMany(ids, progress = () => {}, {reviewed = false} = {}) {
    if (!reviewed && !await review(ids)) return {cancelled:true,completed:[],errors:new Map(),workspace:[]};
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
  async function finish(id, options = {}) {
    if (finishing) return false;
    finishing = true;
    renderDetail();
    try {
      const name = state.byId.get(id)?.title || state.byId.get(id)?.thread_name || id;
      const result = await completeMany(targets([id]), undefined, options);
      if (result.cancelled) return false;
      if (result.completed.includes(id) && state.open === id) closeItem();
      await refresh();
      if (result.errors.size) {
        toast([...result.errors].map(([key,error]) => `${state.byId.get(key)?.title || key}: ${error}`).join(' · '));
      } else if (result.completed.length) undoToast(id,result.completed,name,result.workspace);
      return result.completed.includes(id) ? undefined : false;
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

  // Says how many threads Done would finish, so children never go along unannounced.
  const label = (count) => count > 1
    ? (document.documentElement.lang === "ja" ? `親子${count}件を完了` : `Complete family (${count})`) : T.finish;

  function render(item, count) {
    if (item.bucket === "done") {
      return h("button", { class: "btn d-finish", type: "button", title: T.reopen_hint,
        onclick: () => reopen(item.id), text: `↩ ${T.reopen}` });
    }
    return h("button", { class: "btn d-finish", type: "button",
      title: T.finish_hint, "aria-live": "polite", disabled: finishing,
      onclick: () => finish(item.id),
      text: finishing ? T.loading : `✅ ${label(count)}` });
  }

  return { button, label, finish, reopen, targets, completeMany, undoToast };
})();
