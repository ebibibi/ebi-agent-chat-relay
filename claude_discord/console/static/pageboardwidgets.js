// The widgets of a board page (ADR-0048): what each type looks like. Text is drawn as text or by
// the Markdown renderer (HTML off), and a link is http(s) or a Console link, checked here again.
//
// Each function answers entries, not elements: {key, sig, draw, inner}. sync() (pageboard.js)
// redraws an entry only when its `sig` changed, so a refresh leaves the rest of the page alone.
"use strict";

window.ConsoleBoardWidgets = (() => {
  const L = () => document.documentElement.lang === "ja" ? {
    unsupported: (t) => `この部品（${t}）は、いまの Console では表示できません`,
    detail: "詳細", more: (n) => `＋ 絞り込みで隠した ${n} 件を表示`, less: (n) => `− 絞り込み対象の ${n} 件を隠す`,
    nothing: "ここには何もありません", target: "目標", previous: "前回", open: "開く", close: "閉じる",
  } : {
    unsupported: (t) => `This Console cannot show this part (${t})`,
    detail: "Details", more: (n) => `+ Show ${n} filtered out`, less: (n) => `− Hide ${n} filtered out`,
    nothing: "Nothing here", target: "target", previous: "before", open: "Open", close: "Close",
  };
  const tone = (t) => (t ? ` tone-${t}` : "");
  const plain = (key, sig, draw) => ({ key, sig: JSON.stringify([document.documentElement.lang, sig]), draw });

  const SAFE = /^(https?:\/\/[^\s/]|\/#[a-z0-9]+\/\S)/i;
  function link(url, attrs, ...children) {
    if (!SAFE.test(url || "")) return h("span", attrs, ...children);
    const away = !url.startsWith("/#");
    return h("a", { ...attrs, href: url, target: away ? "_blank" : null, rel: away ? "noopener noreferrer" : null }, ...children);
  }

  function bar(done, total, cls = "") {
    const share = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
    return h("span", { class: `pb-bar ${cls}`, "aria-hidden": "true" }, h("i", { style: { width: `${share}%` } }));
  }

  // -- simple widgets --------------------------------------------------------------------------
  function monthly(w) {
    const peak = Math.max(1, w.threshold || 0, ...w.history.map(r => r.parts.reduce((a,b) => a+b, 0)));
    const colors = ["#158e85", "#e69a31", "#7283d9", "#c85d83", "#73ab51", "#9773c1"];
    return h("div", {class:"pb-months"}, ...w.history.map(r =>
      h("details", {},
        h("summary", {},
          h("span", {text:r.month}),
          h("span", {class:"pb-track", "aria-hidden":"true"},
            ...r.parts.map((v,i) => h("i", {style:{width:100*v/peak+"%", background:colors[i]}})),
            w.threshold ? h("b", {style:{left:100*w.threshold/peak+"%"}}) : null),
          h("strong", {text:r.value})),
        ...r.details.split("\n").map((line,i) => h("div", {},
          h("i", {style:{background:colors[i]}}), h("span", {text:line}))))));
  }

  function stat(w) {
    const l = L();
    const facts = [w.target && `${l.target} ${w.target}`, w.previous && `${l.previous} ${w.previous}`, w.change, w.hint];
    return h("div", { class: `pb-stat${tone(w.tone)}` },
      h("div", { class: "pb-stat-label", text: w.label }),
      h("div", { class: "pb-stat-value", text: w.value }),
      w.history?.length ? monthly(w) : null,
      w.bar ? bar(w.bar.done, w.bar.total, "wide") : null,
      facts.some(Boolean) ? h("div", { class: "pb-stat-more dim", text: facts.filter(Boolean).join(" · ") }) : null);
  }
  const heading = (w) => (w.title ? h("h3", { class: "pb-title", text: w.title }) : null);
  const text = (w) => h("div", { class: "pb-text" }, heading(w), h("div", { class: "md" }, MD.render(w.text)));
  const links = (w) => h("div", { class: "pb-links" }, heading(w),
    h("ul", {}, w.items.map((i) => h("li", {}, link(i.url, { class: "pb-link", text: i.label }),
      i.hint ? h("span", { class: "dim", text: ` ${i.hint}` }) : null))));

  // -- the cells of a node ---------------------------------------------------------------------
  function cell(c, node, board) {
    if (c.type === "chip") {
      const attrs = { class: `pb-chip${tone(c.tone)}`, title: c.hint, text: c.text };
      if (c.action) return board.button(c.action,c.text);
      if (c.url) return link(c.url, attrs);
      if (!c.detail) return h("span", attrs);
      return h("button", { ...attrs, type: "button", "data-focus": `chip:${node.id}:${c.detail}`,
        onclick: () => board.openDetail(node.id, c.detail) });
    }
    if (c.type === "stat") {
      return h("span", { class: `pb-cell-stat${tone(c.tone)}`, title: c.hint }, h("span", { class: "dim", text: `${c.label} ` }),
        h("b", { text: c.value }), c.target ? h("span", { class: "dim", text: ` / ${c.target}` }) : null);
    }
    if (c.type === "bar") {
      return h("span", { class: "pb-cell-bar", title: c.hint }, bar(c.done, c.total), h("span", { text: `${c.done}/${c.total}` }));
    }
    if (c.type === "tally") {
      return h("span", { class: "pb-tally" }, c.items.map((i) => h("span", { title: `${i.label} ${i.count}`, "aria-label": `${i.label} ${i.count}`,
        text: `${i.icon}${i.count}` })));
    }
    return null;
  }

  // -- the tree --------------------------------------------------------------------------------
  // One line. `state` is all that is drawn besides the node's own data, so it is in the sig.
  function line(node, depth, state, board) {
    const { children, detail, ...own } = node;
    const l = L();
    const toggles = Boolean(children?.length) && !state.fixed;
    return plain(`n:${node.id}`, [own, board.references(node), depth, state, Boolean(children?.length), Boolean(detail)], () => {
      const title = [h("span", { class: "pb-caret", "aria-hidden": "true", text: toggles ? (state.open ? "▾" : "▸") : "" }),
        node.icon ? h("span", { class: "pb-icon", text: node.icon }) : null, h("span", { class: "pb-name", text: node.title })];
      return h("li", { class: `pb-line depth-${Math.min(depth, 6)}${state.head ? " head" : ""}${state.off ? " off" : ""}${tone(node.tone)}`,
        "data-node": node.id },
        h("div", { class: "pb-main" },
          toggles ? h("button", { type: "button", class: "pb-node", "aria-expanded": state.open ? "true" : "false",
            "data-focus": `node:${node.id}`, onclick: () => board.toggle(node.id, !state.open) }, title)
            : h("span", { class: "pb-node" }, title),
          (node.cells || []).map((c) => cell(c, node, board)),
          node.compose && board.compose ? h("button", {type:"button", class:"btn pb-chip tone-accent",
            "aria-expanded": String(state.composing), "aria-pressed": String(state.composing),
            text:board.action(node.compose).label, onclick:()=>board.compose(state.composing ? null : node.id)}) : null,
          ...(node.actions || []).map(id => board.button(id)),
          detail ? h("button", { type: "button", class: "pb-chip pb-detail-btn", "aria-expanded": state.detail ? "true" : "false",
            "aria-label": `${l.detail}: ${node.title}`, "data-focus": `detail:${node.id}`, text: `${state.detail ? "▾" : "▸"} ${l.detail}`,
            onclick: () => board.openDetail(node.id, null) }) : null),
        node.sub ? h("div", { class: "pb-sub dim" },
          ...node.sub.split("\n").map(text => h("div", { text }))) : null);
    });
  }

  function lines(node, depth, board, { cards = false } = {}) {
    const head = cards && depth === 0;
    const seen = board.filtered.get(node.id);
    // The first level under a card is always in sight; a card itself does not fold.
    const open = head || board.isOpen(node);
    const inline = board.goalBoard && node.detail?.[0]?.id === "goal-decisions";
    const detail = !inline && node.detail ? board.detailOf(node.id) : null;
    const composing = Boolean(node.compose && board.composing === node.id);
    const out = [line(inline ? {...node, detail:null} : node, depth, { composing, head, fixed: head, open, off: Boolean(seen?.off), detail: Boolean(detail) }, board)];
    if (inline) {
      const ids = node.detail[0].widgets.flatMap(w => w.ids);
      const cards = ConsoleSecretary.cardsFor(new Set(ids));
      if (cards.length) out.push(plain("decisions:"+node.id, [cards,ConsoleSecretary.stateKey()], () =>
        h("li", {class:"pb-detail", "data-goal-cards":node.id},
          h("ul", {class:"pb-decisions"}, cards.map(c=>ConsoleSecretary.card(c))))));
    }
    if (composing) {
      const action = board.action(node.compose);
      out.push(plain("compose:" + node.id, action, () =>
        h("li", {class:"pb-compose pb-detail"}, board.form(action, () => board.compose(null)))));
    }
    if (detail) {
      out.push({ ...plain(`d:${node.id}`, "", () => h("li", { class: "pb-detail", "data-detail": node.id }, h("div", { class: "pb-inner" }))),
        inner: sections(node.detail, board, `${node.id}\n`) });
    }
    if (open) out.push(...level(node.children || [], depth + 1, board, node.id, cards));
    return out;
  }

  // The nodes of one level, with those filtered out behind a single line that names them.
  function level(nodes, depth, board, parent, cards) {
    const away = nodes.filter((n) => board.filtered.get(n.id)?.hidden);
    const shown = away.length && board.showsMore(parent);
    const out = nodes.filter((n) => shown || !away.includes(n)).flatMap((n) => lines(n, depth, board, { cards }));
    if (!away.length) return out;
    const named = [...window.ConsoleBoardFilter.tally(away, board.filtered)].map(([key, n]) => `${board.valueName(key)} ${n}`).join(" · ");
    out.push(plain(`more:${parent}`, [away.length, shown, named, depth], () => h("li", { class: `pb-line pb-more-line depth-${Math.min(depth, 6)}` },
      h("button", { type: "button", class: "pb-more", "data-focus": `more:${parent}`, "aria-expanded": shown ? "true" : "false",
        onclick: () => board.toggleMore(parent) }, h("span", { text: shown ? L().less(away.length) : L().more(away.length) }),
      named ? h("span", { class: "dim", text: ` (${named})` }) : null))));
    return out;
  }

  const list = (cls) => h("ul", { class: `pb-lines pb-inner ${cls}` });
  function tree(w, board, scope) {
    const cards = w.layout === "cards";
    const inner = !w.nodes.length ? [plain("empty", w.empty, () => h("p", { class: "pb-empty dim", text: w.empty || L().nothing }))]
      : cards ? w.nodes.map((n) => ({ ...plain(`c:${n.id}`, n.tone, () => h("div", { class: `pb-card${tone(n.tone)}` }, list(""))),
        inner: lines(n, 0, board, { cards }) }))
        : [{ ...plain("rows", "", () => h("div", { class: "pb-rows" }, list(""))), inner: level(w.nodes, 0, board, `${scope}${w.id}`, false) }];
    return { draw: () => h("div", { class: "pb-tree" }, heading(w), h("div", { class: "pb-inner" })), sig: w.title || "", inner };
  }

  // -- sections --------------------------------------------------------------------------------
  function widget(w, board, scope) {
    const key = `w:${w.id}`;
    const cls = (el) => { el.classList.add("pb-widget"); return el; };
    if (w.type === "tree" && !w.unsupported) {
      const { draw, sig, inner } = tree(w, board, scope);
      return { ...plain(key, ["tree", sig], () => cls(draw())), inner };
    }
    if (!w.unsupported && ["threads","ask","decisions","form","buttons"].includes(w.type)) {
      const live = board.live(w,scope+w.id);
      return plain(key,[w,live.sig],()=>cls(h("div",{class:"pb-live"},heading(w),live.draw())));
    }
    const draw = w.unsupported ? null : { stat, text, links }[w.type];
    return plain(key, w, () => cls(draw ? draw(w) : h("p", { class: "pb-unsupported dim", text: L().unsupported(w.type) })));
  }

  // `scope` keeps the folded state of a detail's section apart from the page's own.
  function sections(list, board, scope = "") {
    return list.map((s) => {
      const id = `${scope}${s.id}`;
      // Keep secretary ranking across batches of ids (500 per widget).
      const widgets = s.widgets.length > 1 && s.widgets.every(w => w.type === "decisions" && !w.title)
        ? [{...s.widgets[0], ids: s.widgets.flatMap(w => w.ids)}] : [...s.widgets];
      if (s.id === "overview" && board.goalBoard) {
        const activity = widgets.filter(w => w.type === "decisions" && w.id.startsWith("goal-activity-"));
        if (activity.length > 1) {
          widgets.splice(widgets.indexOf(activity[0]), activity.length,
            {...activity[0], ids: [...new Set(activity.flatMap(w => w.ids))]});
        }
      }
      const closed = Boolean(s.title) && board.isFolded(id, Boolean(s.fold));
      return { ...plain(`s:${s.id}`, [s.title, s.hint, closed], () => h("section", { class: "pb-section", "data-section": s.id },
        s.title ? h("h2", { class: "pb-section-head" }, h("button", { type: "button", "aria-expanded": closed ? "false" : "true",
          "data-focus": `section:${id}`, onclick: () => board.fold(id, !closed) },
        h("span", { class: "pb-caret", "aria-hidden": "true", text: closed ? "▸" : "▾" }), h("span", { text: s.title }))) : null,
        s.hint && !closed ? h("p", { class: "pb-hint dim", text: s.hint }) : null,
        h("div", { class: "pb-widgets pb-inner" }))),
      inner: closed ? [] : widgets.map((w) => widget(w, board, `${id}\n`)) };
    });
  }

  return { sections, plain };
})();
