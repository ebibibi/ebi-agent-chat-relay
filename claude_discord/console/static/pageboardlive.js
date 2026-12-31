// Interactive widgets. Only a human gesture can start or finish work. A queued
// result can navigate, show information or offer another declared action.
"use strict";

window.ConsoleBoardLive = (() => {
  let sequence = 0;
  const lang = (ja, en) => (document.documentElement.lang === "ja" ? ja : en);
  const paste = () => window.ConsolePaste;
  // The Secretary home draws the goals that need the person with the Goals board's own actions.
  const atHome = (slug) => slug === "goals-preview" && state.view === window.ConsoleSecretary.VIEW;
  const current = (slug) => atHome(slug) || (state.view === window.ConsoleBoards.keyOf(slug) && $("page-board").querySelector(".pb-inner"));
  const reload = (slug) => (atHome(slug) ? window.ConsoleSecretaryQuick.reloadAttention() : ConsoleBoards.reload());
  const byThread = (id) => state.items.find((i) => i.thread_id === id);
  const button = (text, run, cls = "btn") =>
    h("button", {
      type: "button",
      class: cls,
      text,
      onclick: async (e) => {
        const b = e.currentTarget;
        b.disabled = true;
        try {
          await run(b);
        } catch (err) {
          toast(err.message);
        } finally {
          b.disabled = false;
        }
      },
    });

  function open(slug, a) {
    document.querySelectorAll("dialog.pb-dialog").forEach(d => d.close());
    if (a.kind === "thread") openItem(byThread(a.target)?.id || "t" + a.target);
    if (a.kind === "note") window.ConsoleNotes.open(a.target);
    if (a.kind === "node") window.ConsoleBoards.open({ slug, node: a.target }, true);
  }

  async function start(text, files) {
    const prepared = await paste().prepareText(text, files);
    const title = text.split("\n")[0].slice(0, 200) || lang("添付ファイル", "Attachments");
    const data = await api("/items", {
      method: "POST",
      body: { title, auto_title: true, note: prepared.text, files: prepared.files, start: true },
    });
    toast(window.ConsoleAnonymize?.refused(data) || data.start_error || (data.item.thread_id ? T.started : T.captured));
    await refresh();
  }

  async function operation(slug, a, origin) {
    if (a.kind === "start") {
      if (
        confirm(
          lang("この内容で新しいスレッドを開始しますか？", "Start a thread with this prompt?") + "\n\n" + a.prompt,
        )
      )
        await start(a.prompt, []);
    } else if (a.kind === "finish") {
      const items = a.ids.map(byThread);
      if (items.some((i) => !i)) throw Error(lang("対象が見つかりません", "Missing thread"));
      const ids = ConsoleFinish.targets(items.map((i) => i.id));
      if (!ids.length) return;
      const names = ids.map((id) => id + "  " + state.byId.get(id)?.title);
      if (
        !confirm(
          lang("子を含む次のスレッドを完了しますか？", "Finish these threads, including children?") +
            "\n" +
            names.join("\n"),
        )
      )
        return;
      const result = await ConsoleFinish.completeMany(ids);
      // Only dismiss the initiating panel. Another panel may have opened while saving.
      if (result.completed.length && origin?.open) origin.close();
      await refresh();
      if (result.errors.size) toast([...result.errors.values()].join(" · "));
      if (result.completed.length)
        ConsoleFinish.undoToast(
          result.completed[0],
          result.completed,
          lang("完了", "Finished") + " × " + result.completed.length,
          result.workspace,
        );
    } else open(slug, a);
  }

  function panel(content) {
    const dialog = h(
      "dialog",
      { class: "pb-dialog", "data-board": state.view },
      button(lang("閉じる", "Close"), () => dialog.close()),
      content,
    );
    document.body.append(dialog);
    dialog.onclose = () => dialog.remove();
    dialog.showModal();
    return dialog;
  }

  function showSections(slug, sections, actions = [], scope = "") {
    const root = h("div", { class: "page-board" });
    const folded = new Map(), opened = new Map();
    const ctx = {
      ...context(slug, actions, scope),
      filtered: new Map(),
      isFolded: (id, initial) => folded.get(id) ?? initial,
      isOpen: node => opened.get(node.id) ?? Boolean(node.open),
      detailOf: () => true,
      toggle: (id, value) => { opened.set(id, value); draw(); },
      fold: (id, value) => {
        folded.set(id, value);
        draw();
      },
      openDetail: () => {},
    };
    const draw = () => ConsoleBoards.sync(root, ConsoleBoardWidgets.sections(sections, ctx));
    draw();
    panel(root);
  }

  function effects(slug, list) {
    for (const e of list) {
      if (!current(slug)) return;
      if (e.type === "reload") reload(slug);
      if (e.type === "open") open(slug, e);
      if (e.type === "panel") showSections(slug, [{ id: "result", widgets: e.widgets }]);
      if (e.type === "confirm" && confirm(e.text + "\n" + e.action.label))
        invoke(slug, e.action).catch((err) => toast(err.message));
      if (e.type === "toast") {
        if (e.thread) {
          const el = h("div", {class:"toast", role:"status"}, h("span",{text:e.text + " "}),
            h("a", {href:"#focus/t"+e.thread, text:lang("スレッドを開く","Open thread")}));
          showToast(el);
          setTimeout(()=>el.remove(),15000);
        } else if (!e.undo) toast(e.text);
        else {
          const el = h(
            "div",
            { class: "toast undo", role: "status" },
            h("span", { text: e.text }),
            button("↩ " + e.undo.label, () => {
              el.remove();
              return invoke(slug, e.undo);
            }),
          );
          showToast(el);
          setTimeout(() => el.remove(), 15000);
        }
      }
    }
  }

  async function poll(slug, path, n = 0) {
    if (!current(slug)) return;
    try {
      const data = await api(path);
      if (data.effects) effects(slug, data.effects);
      else if (n < 60) setTimeout(() => poll(slug, path, n + 1), Math.min(1000 * (n + 1), 10000));
    } catch (err) {
      toast(err.message);
    }
  }

  async function invoke(slug, a, values, origin) {
    if (!current(slug)) return;
    if (a.form && !values) {
      const d = panel(form(slug, a, () => d.close()));
      const input = d.querySelector("input,textarea,select");
      input?.focus();
      if (slug === "goals-preview" && a.id.startsWith("discuss/") && input instanceof HTMLTextAreaElement) {
        input.setSelectionRange(0, 0);
        input.scrollTop = 0;
      }
      return;
    }
    if (a.confirm && !confirm(a.confirm)) return;
    const path = "/pages/" + slug + "/actions";
    try {
      const query = ConsoleBoards.isPull(slug) ? "?lang=" + document.documentElement.lang : "";
      const body = {id: a.id, token: a.token, values: values || {}};
      if (a.scope) body.scope = a.scope;
      const data = await api(path + query, {method: "POST", body});
      if (!current(slug)) return;
      if (data.panel) showSections(slug, data.panel.sections, data.panel.actions, data.scope);
      if (data.effects) {
        if (data.effects.some(e => ["open","reload","panel","confirm"].includes(e.type)))
          document.querySelectorAll("dialog.pb-dialog").forEach(d=>d.close());
        effects(slug,data.effects);
      }
      if (data.operation) await operation(slug, data.operation, origin);
      if (data.key) {
        toast(lang("受け付けました", "Queued"));
        poll(slug, path + "/" + data.key);
      }
      return true;
    } catch (err) {
      if (err.status !== 409) throw err;
      reload(slug);
      if (values && a.form) throw err;
      toast(lang("内容が変わりました。再確認してください", "Changed. Review the latest version."));
    }
  }

  function attachments(area) {
    const key = "board-" + String(++sequence);
    const tray = h("div", { class: "paste-tray", hidden: true });
    paste().attach(area, key, tray);
    return {
      attach: box => paste().attach(box, key, tray),
      nodes: [tray, paste().button(key)],
      clear: () => paste().clear(key),
      read: () => {
        const urls = paste().ready(key);
        if (!urls) throw Error(T.paste_wait);
        return urls;
      },
    };
  }

  function form(slug, a, close) {
    const fields = a?.form || [{ type: "multiline", id: "ask", label: lang("依頼内容", "Request") }];
    const entries = fields.map((f) => {
      const list = f.type === "search" ? "pb-" + String(++sequence) : null;
      const options = () => f.options.map((v) => h("option", { value: v, text: v }));
      const attrs = { "aria-label": f.label, required: f.required && f.type !== "files" };
      const input =
        f.type === "files"
          ? h("div", { role: "group", tabindex: "0", ...attrs })
          : f.type === "choice"
            ? h("select", attrs, h("option", { value: "", text: "—" }), options())
            : f.type === "multiline"
              ? h("textarea", { rows: Math.min(6, Math.max(2, Math.ceil((f.initial || "").length / 18))), ...attrs })
              : h("input", {
                  type: f.type === "datetime" ? "datetime-local" : f.type,
                  list,
                  step: f.type === "number" ? "any" : null,
                  ...attrs,
                });
      if (f.initial != null) input.value = f.initial;
      const draft = a && f.type !== "files" ? JSON.stringify(["board-draft", slug, a.scope, a.id, a.token, f.id]) : null;
      if (draft) {
        try { input.value = sessionStorage.getItem(draft) ?? input.value; } catch {}
        input.addEventListener("input", () => { try { sessionStorage.setItem(draft, input.value); } catch {} });
      }
      const files = !a || f.type === "files" ? attachments(input) : null;
      if (f.type === "files") input.append(...files.nodes);
      return {
        f, draft,
        files,
        input,
        node: h(
          "div",
          { class: "pb-field" },
          h("span", { text: f.label }),
          input,
          list ? h("datalist", { id: list }, options()) : null,
          !a ? files.nodes : null,
        ),
      };
    });
    // A single files field can receive paste/drop on the text box as well.
    const fileFields = entries.filter(e => e.f.type === "files");
    if (fileFields.length === 1)
      entries.filter(e => e.f.type === "multiline").forEach(e => fileFields[0].files.attach(e.input));
    const submit = button(
      a?.submit || a?.label || lang("スレッドを開始", "Start thread"),
      async () => {
        if (!root.reportValidity()) return;
        if (!current(slug)) return;
        if (!a) {
          const { input, files } = entries[0];
          const text = input.value.trim(),
            urls = files.read();
          if (!text && !urls.length) return input.focus();
          await start(text, urls);
          if (input.value.trim() === text) input.value = "";
        } else {
          const values = Object.fromEntries(
            entries.map(({ f, input, files }) => [f.id, files ? files.read() : input.value]),
          );
          if (a.require_any && !Object.values(values).some(v => Array.isArray(v) ? v.length : v.trim())) {
            toast(a.require_any);
            return entries[0].input.focus();
          }
          feedback.hidden = true;
          try {
            if (!(await invoke(slug, a, values))) return;
          } catch (err) {
            feedback.textContent = err.status === 409
              ? lang("内容が変わったため送信できませんでした。入力をコピーして、最新の画面から開き直してください。",
                  "Not sent. The content changed. Copy your draft and reopen the form from the latest view.")
              : err.message;
            feedback.hidden = false;
            return;
          }
          if (slug === "goals-preview" && a.id === "goal-request") {
            for (const {input, f} of entries) if (input.value === values[f.id]) input.value = "";
          }
        }
        entries.forEach(e => { e.files?.clear(); if(e.draft) { try { sessionStorage.removeItem(e.draft); } catch {} } });
        close?.();
      },
      "btn primary",
    );
    const feedback = h("div", { role: "alert", hidden: true });
    const root = h(
      "form",
      { class: "pb-form", onsubmit: (e) => e.preventDefault() },
      entries.map((e) => e.node),
      submit, feedback,
    );
    root.addEventListener("keydown", e => {
      if (!e.isComposing && e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        submit.click();
      }
    });
    return root;
  }

  function threads(w, key, items, children) {
    const list = h("ul", { class: "pb-threads" });
    const done = new Set([...items, ...children].filter(i => i.bucket === "done").map(i => i.id));
    const count = done.size;
    const draw = () => {
      const show = localStorage.getItem(key) === "1";
      list.replaceChildren();
      // Build selected rows first so a child keeps its controls even when nested.
      const rows = new Map();
      for (const i of items) {
        if (!show && i.bucket === "done") continue;
        const line =
          w.style === "full"
            ? rowNode({ item: i, depth: 0, children: false, rowKey: key + i.id })
            : h(
                "li",
                {},
                button(i.title || i.thread_name || i.id, () => openItem(i.id), "guide-link"),
                h("span", {
                  class: i.running ? "live" : "dim",
                  text: [T.st[i.status] || i.status, i.last_activity_at && rel(i.last_activity_at)]
                    .filter(Boolean)
                    .join(" · "),
                }),
              );
        rows.set(i.id, line);
        list.append(line);
      }
      const groups = new Map();
      for (const child of children) {
        const parent = rows.get(child.parent_id);
        if (!parent || (!show && child.bucket === "done")) continue;
        const row = rows.get(child.id);
        if (row?.contains(parent)) continue; // Invalid cyclic parent links.
        if (!groups.has(parent)) {
          const group = h("ul", {class: "pb-threads"});
          groups.set(parent, group);
          parent.append(h("details", {onclick: e => e.stopPropagation()},
            h("summary", {class: "tag"}), group));
        }
        const group = groups.get(parent);
        group.append(row || h("li", {}, button(
          (T.st[child.status] || child.status) + " · " + (child.title || child.id),
          () => openItem(child.id), "guide-link")));
        group.previousElementSibling.textContent = "↳ " + group.childElementCount;
      }
      if (count)
        list.append(
          h(
            "li",
            {},
            button((show ? "▾ " : "▸ ") + T.done + " " + count, () => {
              localStorage.setItem(key, show ? "0" : "1");
              draw();
            }),
          ),
        );
    };
    draw();
    return list;
  }

  function context(slug, actions, scope = "") {
    actions = actions.map(a => ({...a, scope}));
    const map = new Map(actions.map((a) => [a.id, a]));
    const actionButton = (id, label) => {
      const a = map.get(id);
      return button(label || a.label,
        b => invoke(slug, a, undefined, b.closest("dialog.pb-dialog")),
        "btn pb-chip tone-" + (a.tone || "accent"));
    };
    function live(w, key) {
      if (w.type === "decisions") {
        const cards = ConsoleSecretary.cardsFor(new Set(w.ids));
        if (slug === "goals-preview" && w.id.startsWith("goal-activity-")) {
          const ids = new Set(w.ids);
          const items = state.items.filter(i => ids.has(i.thread_id) && !i.archived);
          const monday = new Date();
          monday.setHours(0,0,0,0);
          monday.setDate(monday.getDate() - (monday.getDay()+6)%7);
          const running = items.filter(i => i.running || i.status === "running");
          const done = items.filter(i => i.bucket === "done" && new Date(i.updated_at) >= monday);
          const ja = document.documentElement.lang === "ja";
          const group = (label, list, render) => h("details", {},
            h("summary", {text: label+" "+list.length+(ja?"件":"")}), list.map(render));
          const row = i => h("a", {href:"#focus/"+encodeURIComponent(i.id), text:i.title, style:{display:"block"}});
          return {sig:[running,done,cards,ConsoleSecretary.stateKey()],draw:()=>h("div",
            {class:"pb-facet",title:ja?"目標に紐づく会話。今週完了は月曜以降に更新された完了会話":"Linked threads. Done counts completed threads updated since Monday."},
            group(ja?"🤖 実行中":"🤖 Running", running,row),
            group(ja?"✅ 今週完了（概数）":"✅ Done this week (approx.)",done,row),
            group(ja?"🙋 判断待ち":"🙋 Decisions",cards,c=>row({id:c.id,title:c.card.title})))};
        }
        return {
          sig: [cards, ConsoleSecretary.stateKey()],
          draw: () =>
            h(
              "ul",
              { class: "pb-decisions" },
              cards.map((c) => ConsoleSecretary.card(c)),
            ),
        };
      }
      if (w.type === "threads") {
        if (w.ids.length) window.ConsoleBoards.needHistory();
        const items = w.ids.map(byThread).filter(Boolean);
        const parents = new Set(items.map((i) => i.id));
        const children = state.items.filter(i => parents.has(i.parent_id));
        return {
          sig: [items, children, state.selected, ConsoleBoards.placements()],
          draw: () => threads(w, "pb-done:" + slug + ":" + key, items, children),
        };
      }
      if (w.type === "buttons")
        return {
          sig: w.actions.map((id) => map.get(id)),
          draw: () =>
            h(
              "div",
              { class: "pb-buttons" },
              w.actions.map((id) => actionButton(id)),
            ),
        };
      return { sig: map.get(w.action), draw: () => form(slug, map.get(w.action)) };
    }
    return {
      live,
      goalBoard: slug === "goals-preview",
      action: id => map.get(id),
      form: (action, close) => form(slug, action, close),
      button: actionButton,
      references: (n) => [n.compose, ...(n.actions || []), ...(n.cells || []).map((c) => c.action)].map((id) => map.get(id)),
    };
  }
  return { context };
})();
