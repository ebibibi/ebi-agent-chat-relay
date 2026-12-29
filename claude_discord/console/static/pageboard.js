// A page of kind "board" (ADR-0048): a screen a session, a script or a job supplies as JSON and
// the Console draws from its own parts (pageboardwidgets.js). It is a view like the goals screen,
// beside the thread pane, and its address is #page/<slug> or #page/<slug>/<node id>.
//
// What the person opened, folded and filtered is kept in this browser per page, by node id, so it
// survives a new board. The board is fetched when the page list says it was written again.
"use strict";

window.ConsoleBoards = (() => {
  const L = () => document.documentElement.lang === "ja" ? {
    missing: "このページは見つかりません", missing_more: "削除されたか、「🧪 開発プレビュー」の「🧩 差し込みページ」がオフになっています。",
    loading: "読み込んでいます…", empty: "まだ内容がありません", empty_more: "データを書き込むと、ここに表示されます。",
    failed: "新しい内容を読み込めませんでした", retry: "もう一度", updated: (when) => `更新: ${when}`,
    hidden: (n, names) => `絞り込みで ${n} 件を隠しています${names ? `（${names}）` : ""}`, all: "すべて表示",
    no_node: "その項目は、このページにありません", setup: "設定が必要です", error: "データの提供側でエラーが起きています",
  } : {
    missing: "Page not found", missing_more: "It was removed, or “🧩 Board pages” is off in “🧪 Development preview”.",
    loading: "Loading…", empty: "Nothing here yet", empty_more: "It shows as soon as data is written to it.",
    failed: "Could not load the latest board", retry: "Try again", updated: (when) => `Updated ${when}`,
    hidden: (n, names) => `${n} filtered out${names ? ` (${names})` : ""}`, all: "Show all",
    no_node: "That entry is not on this page", setup: "This page needs to be set up", error: "The provider of this page reported an error",
  };
  const VIEW = /^page:([a-z0-9][a-z0-9-]{0,39})$/;
  const ROUTE = /^#page\/([a-z0-9][a-z0-9-]{0,39})(?:\/(.+))?$/;
  const W = () => window.ConsoleBoardWidgets;
  const F = () => window.ConsoleBoardFilter;

  let pages = null; // null until the first page list arrives
  let shown = null; // {slug, sig, version, board, updatedAt, error, missing, loading}
  let ui = null;
  let dirty = true; // something to draw changed since the last paint
  let target = null; // a node to go to once its board is here
  let drawnAt = "";

  // -- the address -----------------------------------------------------------------------------
  // Retain both the original view key and the preview slug (links and saved settings).
  const home = "goals-preview";
  const keyOf = (slug) => slug === home ? "goals" : `page:${slug}`;
  const inMenu = (p) => p.slug !== home;
  const isKey = (key) => key === "goals" || VIEW.test(key || "");
  const slugOf = (key) => key === "goals" ? home : VIEW.exec(key || "")?.[1] || null;
  const active = () => isKey(state.view);
  const pageOf = (slug) => (pages || []).find((p) => p.slug === slug && p.kind === "board") || null;
  const title = () => pageOf(slugOf(state.view))?.title || shown?.title || "";

  function parse(hash) {
    const match = ROUTE.exec(hash || "");
    if (!match) return null;
    try { return { slug: match[1], node: match[2] ? decodeURIComponent(match[2]) : null }; } catch { return null; }
  }
  // Only a link to this Console; the rest of the address (a token in the query) is never copied.
  function route(href) {
    try {
      const url = new URL(href, location.href);
      return url.origin === location.origin && url.pathname === "/" && !url.username ? parse(url.hash) : null;
    } catch { return null; }
  }
  // A thread opened beside a board has the address of the thread: a board has no list of its own.
  const hash = (view, item) => view === "goals" ? (item ? `#goals/${item}` : "#goals") : (item ? `#focus/${item}` : `#page/${slugOf(view)}`);

  function open(to, push = false) {
    if (push) history.pushState(null, "", `#page/${to.slug}${to.node ? `/${encodeURIComponent(to.node)}` : ""}`);
    target = to.node || null;
    if (state.view !== keyOf(to.slug) || state.open) setView(keyOf(to.slug));
    dirty = true;
    paint();
  }

  // -- what this browser remembers -------------------------------------------------------------
  const stored = (slug) => `page-board:${slug}`;
  function remembered(slug) {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(stored(slug))); } catch { /* blocked or broken */ }
    const part = (name) => (saved && typeof saved[name] === "object" && !Array.isArray(saved[name]) && saved[name]) || {};
    return { open: { ...part("open") }, folded: { ...part("folded") }, more: { ...part("more") }, detail: { ...part("detail") }, facets: { ...part("facets") } };
  }
  function change(part, key, value) {
    ui = { ...ui, [part]: { ...ui[part], [key]: value } };
    try { localStorage.setItem(stored(shown.slug), JSON.stringify(ui)); } catch { /* it works until the reload */ }
    dirty = true;
    paint();
  }

  // -- loading ---------------------------------------------------------------------------------
  function onBoard(list) {
    pages = Array.isArray(list) ? list : [];
    if (active()) { dirty = true; check(); }
  }
  // The server leaves out the placements this browser already holds (``kept``). *held* is the
  // list the request was made with: an answer to another request may have replaced it since.
  function withKept(list, held) {
    const before = new Map((held || []).map((p) => [p.slug, p]));
    return list.map(({ kept, ...page }) => {
      const { targets, placements } = (kept && before.get(page.slug)) || {};
      return kept ? { ...page, ...(targets && { targets }), ...(placements && { placements }) } : page;
    });
  }
  // A thread list on a board shows finished work of any age. Everything else on a board is
  // drawn from the recent items, so opening the Console does not wait for the whole history.
  let historyView = null;
  const wantsHistory = () => active() && historyView === state.view;
  function needHistory() {
    if (!active() || wantsHistory()) return;
    historyView = state.view;
    syncBoardScope();
  }
  // Fetch when this page is new on screen, or was written again since it was fetched.
  function check() {
    const slug = slugOf(state.view);
    if (!shown || shown.slug !== slug) {
      shown = { slug, sig: null, version: null, board: null, updatedAt: "", error: null, missing: false, loading: false };
      ui = remembered(slug);
      dirty = true;
    }
    const page = pageOf(slug);
    if (!page) {
      if (pages && !shown.missing) { shown.missing = true; dirty = true; }
      return;
    }
    shown.title = page.title;
    if (shown.missing) { shown.missing = false; shown.version = null; dirty = true; }
    const version = page.pull ? page.board_version + ":" + document.documentElement.lang : page.board_version;
    if (!shown.loading && !shown.error && shown.version !== version) load(version);
  }
  async function load(version) {
    const mine = shown;
    mine.loading = true;
    try {
      const since = mine.sig ? `?since=${encodeURIComponent(mine.sig)}` : "";
      const language = pageOf(mine.slug)?.pull ? (since ? "&" : "?") + "lang=" + document.documentElement.lang : "";
      const data = await api(`/pages/${encodeURIComponent(mine.slug)}/board${since}${language}`);
      if (!data.unchanged) Object.assign(mine, { board: data.board || null, updatedAt: data.updated_at || "" });
      Object.assign(mine, { sig: data.sig, version, error: null });
    } catch (err) { mine.error = err.message; }
    finally { mine.loading = false; }
    if (shown !== mine) return;
    dirty = true;
    // It may have been written again while this was on its way.
    if (active()) { check(); paint(); }
  }

  // -- drawing ---------------------------------------------------------------------------------
  // Keep what did not change: an entry whose sig is the same keeps its element, and with it the
  // focus, the selection and the scroll position inside it.
  function sync(parent, entries) {
    const old = new Map([...parent.children].map((el) => [el.pbKey, el]));
    entries.forEach((entry, n) => {
      let el = old.get(entry.key);
      old.delete(entry.key);
      if (!el || el.pbSig !== entry.sig) {
        const fresh = entry.draw();
        fresh.pbKey = entry.key;
        fresh.pbSig = entry.sig;
        if (el && el.contains(document.activeElement) && el.querySelector(".sec-card") && fresh.querySelector(".sec-card")) {
          window.ConsoleSecretary.replaceContent(el,...fresh.childNodes);
          el.pbSig=entry.sig;
          return;
        }
        if (el) el.replaceWith(fresh);
        el = fresh;
      }
      if (parent.children[n] !== el) parent.insertBefore(el, parent.children[n] || null);
      if (entry.inner) sync(el.matches(".pb-inner") ? el : el.querySelector(".pb-inner"), entry.inner);
    });
    old.forEach((el) => el.remove());
  }

  function trees(board) {
    const result=[];
    const visit=n=>{ if(n.detail) sections(n.detail); (n.children||[]).forEach(visit); };
    function sections(list) {
      for(const s of list) for(const w of s.widgets) if(w.type==="tree" && !w.unsupported) {
        result.push(w); w.nodes.forEach(visit);
      }
    }
    sections(board.sections);
    return result;
  }

  function context(board) {
    const facets = board.facets || [];
    const on = F().selection(facets, ui.facets);
    const filtered = new Map(trees(board).flatMap((t) => [...F().apply(t.nodes, on)]));
    const value = (key) => {
      for (const f of facets) for (const v of f.values) if (`${f.id}/${v.id}` === key) return v;
      return null;
    };
    return {
      facets, on, filtered, value,
      ...window.ConsoleBoardLive.context(shown.slug, board.actions || []),
      valueName: (key) => { const v = value(key); return v ? [v.icon, v.label].filter(Boolean).join(" ") : key; },
      isOpen: (node) => ui.open[node.id] ?? Boolean(node.open),
      toggle: (id, to) => change("open", id, to),
      isFolded: (id, byDefault) => ui.folded[id] ?? byDefault,
      fold: (id, to) => change("folded", id, to),
      showsMore: (id) => Boolean(ui.more[id]),
      toggleMore: (id) => change("more", id, !ui.more[id]),
      composing: shown.composing,
      compose: (id) => {
        shown.composing = id;
        dirty = true;
        paint();
        if (id) box().querySelector(".pb-compose textarea, .pb-compose input")?.focus();
      },
      detailOf: (id) => Boolean(ui.detail[id]),
      openDetail,
    };
  }
  // The button opens and closes a node's details; a chip opens them at its own section.
  function openDetail(id, section) {
    change("detail", id, section ? true : !ui.detail[id]);
    if (!section) return;
    const key = `${id}\n${section}`;
    // Said outright: the section may come folded without the person having touched it.
    if (ui.folded[key] !== false) change("folded", key, false);
    const detail = [...box().querySelectorAll(".pb-detail")].find((el) => el.dataset.detail === id);
    mark([...(detail?.querySelectorAll(".pb-section") || [])].find((el) => el.dataset.section === section));
  }

  function filterBar(board, ctx) {
    const counts = F().counts(trees(board).flatMap((t) => t.nodes));
    const set = (facet, ids) => change("facets", facet.id, ids);
    const rows = ctx.facets.map((f) => h("div", { class: "pb-facet", role: "group", "aria-label": f.label },
      h("span", { class: "dim pb-facet-label", text: f.label }),
      f.values.map((v) => {
        const on = ctx.on.get(f.id).has(v.id);
        return h("button", { type: "button", class: `pb-chip pb-toggle${on ? " on" : ""}${v.tone ? ` tone-${v.tone}` : ""}`,
          "aria-pressed": on ? "true" : "false", title: v.hint, "data-focus": `facet:${f.id}/${v.id}`,
          onclick: () => set(f, f.values.map((x) => x.id).filter((id) => (id === v.id ? !on : ctx.on.get(f.id).has(id)))),
        }, h("span", { text: [v.icon, v.label].filter(Boolean).join(" ") }),
        h("span", { class: "dim", text: ` ${counts.get(`${f.id}/${v.id}`) || 0}` }));
      })));
    const away = hiddenNodes(board, ctx);
    const names = [...F().tally(away, ctx.filtered)].map(([key, n]) => `${ctx.valueName(key)} ${n}`).join(" · ");
    return h("div", { class: "pb-filter" }, rows, away.length ? h("div", { class: "pb-notice", role: "status" },
      h("span", { text: L().hidden(away.length, names) }),
      h("button", { type: "button", class: "btn", text: L().all, "data-focus": "facet-all", onclick: () => {
        ui = { ...ui, facets: Object.fromEntries(ctx.facets.map((f) => [f.id, f.values.map((v) => v.id)])) };
        change("more", "", false);
      } })) : null);
  }
  // The nodes a folded line stands for right now: the topmost ones, not what is below them. The
  // cards themselves are never folded.
  function hiddenNodes(board, ctx) {
    const out = [];
    const visit = (nodes, parent, roots) => nodes.forEach((n) => {
      if (!roots && ctx.filtered.get(n.id)?.hidden) { if (!ctx.showsMore(parent)) out.push(n); return; }
      visit(n.children || [], n.id, false);
      for(const section of n.detail||[]) for(const w of section.widgets) {
        if(w.type==="tree" && !w.unsupported) visit(w.nodes,n.id+"\n"+section.id+"\n"+w.id,w.layout==="cards");
      }
    });
    for (const s of board.sections) {
      for (const w of s.widgets) if (w.type === "tree" && !w.unsupported) visit(w.nodes, `${s.id}\n${w.id}`, w.layout === "cards");
    }
    return out;
  }

  const note = (cls, ...lines) => h("div", { class: `pb-note ${cls}`, role: "status" }, lines);
  const line = (text, cls = "") => h("p", { class: cls, text });

  function entries() {
    const l = L();
    const { plain, sections } = W();
    const out = [];
    const say = (key, sig, draw) => out.push(plain(key, sig, draw));
    if (shown.missing) {
      say("missing", "", () => note("", line(l.missing), line(l.missing_more, "dim")));
      return out;
    }
    if (shown.error) {
      say("failed", shown.error, () => note("bad", line(`${l.failed}: ${shown.error}`),
        h("button", { type: "button", class: "btn", text: l.retry, "data-focus": "retry", onclick: () => {
          shown.error = null; shown.version = null; check();
        } })));
    }
    const { board } = shown;
    if (!board) {
      if (!shown.error) say("wait", shown.sig, () => (shown.sig ? note("", line(l.empty), line(l.empty_more, "dim")) : note("", line(l.loading, "dim"))));
      return out;
    }
    const home=localStorage.getItem("pb-home")===shown.slug;
    const ja=document.documentElement.lang==="ja";
    say("home",home,()=>h("button",{class:"guide-link pb-home",type:"button","aria-pressed":String(home),
      text:home ? (ja?"★ 最初の画面を既定に戻す":"★ Restore default home") : (ja?"☆ 最初の画面にする":"☆ Make this my home"),
      onclick:()=>{
        if(home) localStorage.removeItem("pb-home"); else localStorage.setItem("pb-home",shown.slug);
        dirty=true; paint();
      }}));
    const when = shown.updatedAt ? l.updated(rel(shown.updatedAt)) : "";
    say("when", when, () => h("div", { class: "pb-when dim", text: when }));
    if (board.state !== "ready" || board.message) {
      say("state", [board.state, board.message], () => note(board.state === "error" ? "bad" : board.state === "setup" ? "attention" : "",
        board.state === "ready" ? null : line(l[board.state]), board.message ? line(board.message) : null));
    }
    const ctx = context(board);
    const shared = shown.slug === "goals-preview" && syncGoalCapture(board.actions?.find(a => a.id === "goal-request"));
    const visible = shared ? board.sections.filter(s => s.id !== "request") : board.sections;
    const parts = sections(visible, ctx);
    if (ctx.facets.length) {
      // Keep unfiltered summaries ahead of the controls for the first filterable tree.
      const tagged = n => n.facets || (n.children || []).some(tagged);
      const first = visible.findIndex(s => trees({sections:[s]}).some(w => w.nodes.some(tagged)));
      const filter = plain("filter", [board, ui.facets, ui.more], () => filterBar(board, ctx));
      parts.splice(Math.max(0, first), 0, filter);
    }
    out.push({ ...plain("sections", "", () => h("div", { class: "pb-inner" })), inner: parts });
    return out;
  }

  const box = () => $("page-board");
  function hide() { if (!box().hidden) { box().hidden = true; dirty = true; } }

  function paint() {
    for (const d of document.querySelectorAll("dialog.pb-dialog")) {
      if (d.dataset.board !== state.view || (active() && !pageOf(slugOf(state.view)))) d.close();
    }
    if (!active()) { syncGoalCapture(); hide(); return; }
    check();
    const key = `${window.ConsoleSecretary.stateKey()} ${document.documentElement.lang} ${shown.updatedAt && rel(shown.updatedAt)}`;
    if (!dirty && drawnAt === key) return;
    if (shown.slug !== "goals-preview" || !shown.board || shown.missing) syncGoalCapture();
    const el = box();
    el.hidden = false;
    if (el.dataset.slug !== shown.slug) { el.replaceChildren(); el.scrollTop = 0; el.dataset.slug = shown.slug; }
    const focus = el.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
    const top = el.scrollTop;
    sync(el, entries());
    el.scrollTop = top;
    // A button that was redrawn by its own tap keeps the keyboard on it.
    if (focus && !el.contains(document.activeElement)) {
      [...el.querySelectorAll("[data-focus]")].find((b) => b.dataset.focus === focus)?.focus({ preventScroll: true });
    }
    dirty = false;
    drawnAt = key;
    if (shown.board || shown.missing || shown.error) window.ConsoleTiming?.drawn(state.view);
    if (target && shown.board) { const id = target; target = null; reveal(id); }
  }

  // -- going to a node -------------------------------------------------------------------------
  function mark(el) {
    if (!el) return;
    el.scrollIntoView({ block: "center" });
    el.classList.add("pb-mark");
    setTimeout(() => el.classList.remove("pb-mark"), 2500);
  }
  // The way to a node: [{parent, node, detail section}], outermost first.
  function wayTo(id) {
    const inSections = (sections, scope, owner) => {
      for (const s of sections) {
        for (const w of s.widgets) {
          if (w.type !== "tree" || w.unsupported) continue;
          const found = inNodes(w.nodes, `${scope}${s.id}\n${w.id}`);
          if (found) return [{ section: `${scope}${s.id}`, owner }, ...found];
        }
      }
      return null;
    };
    const inNodes = (nodes, parent) => {
      for (const n of nodes) {
        if (n.id === id) return [{ node: n.id, parent }];
        const below = inNodes(n.children || [], n.id) || (n.detail && inSections(n.detail, `${n.id}\n`, n.id));
        if (below) return [{ node: n.id, parent, opens: !below[0].owner }, ...below];
      }
      return null;
    };
    return inSections(shown.board.sections, "", null);
  }
  function reveal(id) {
    const way = wayTo(id);
    if (!way) { toast(L().no_node); return; }
    const { filtered } = context(shown.board);
    for (const step of way) {
      if (step.section) {
        ui = { ...ui, folded: { ...ui.folded, [step.section]: false }, detail: step.owner ? { ...ui.detail, [step.owner]: true } : ui.detail };
        continue;
      }
      if (step.opens) ui = { ...ui, open: { ...ui.open, [step.node]: true } };
      if (filtered.get(step.node)?.hidden) ui = { ...ui, more: { ...ui.more, [step.parent]: true } };
    }
    change("open", "", false);
    mark([...box().querySelectorAll("[data-node]")].find((el) => el.dataset.node === id));
  }

  const menu = () => (pages || []).filter(p=>inMenu(p) && p.kind==="board").slice(0,9);
  function shortcut(key) {
    const page = /^[1-9]$/.test(key) && menu()[Number(key)-1];
    if (!page) return false;
    open({slug:page.slug});
    return true;
  }
  function chips(item) {
    return (pages||[]).flatMap(page=>{
      const place=page.kind==="board" && page.placements?.[item.id];
      if(!place) return [];
      const picker=place.token ? h("select",{class:"pb-place","aria-label":page.title,
        onchange:async e=>{
          const field=e.currentTarget;
          field.disabled=true;
          try {
            await api("/pages/"+page.slug+"/place",{method:"POST",body:{item:item.id,node:field.value,token:place.token}});
          } catch(err) { field.value=place.node; toast(err.message); }
          finally { field.disabled=false; await refresh(); }
        }},Object.entries(page.targets).map(([id,name])=>h("option",{value:id,text:name,selected:id===place.node}))) : null;
      return [h("span",{class:"pb-slot",title:place.reason,onclick:e=>e.stopPropagation()},
        h("button",{type:"button",class:"pb-chip",text:page.title+" · "+page.targets[place.node],
          onclick:()=>open({slug:page.slug,node:place.jump || place.node},true)}),picker)];
    });
  }
  const placements = () => (pages || []).filter(p=>p.placements);
  return { isPull: slug => pageOf(slug)?.pull, chips, placements, shortcut, sync, reload: () => { if (active()) { shown.version = null; shown.error = null; check(); } }, active, isKey, title, parse, route, hash, open, onBoard, paint, hide, pages: () => pages, withKept, wantsHistory, needHistory,
    keyOf, inMenu, homeCount: () => pageOf(home)?.open_count || 0 };
})();
