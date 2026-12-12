// Decisions for the goals, at the head of the goal tree (ADR-0042 preview, #1886).
// The open decision requests whose thread sits somewhere under a goal of the tree, drawn as
// the secretary's own cards (secretary.js): the same ranking (ADR-0041, the server's order),
// the same reason tags, choices with their effects, answer buttons, "another answer" box and
// "↗ thread" link. Above each card one line says which goal it belongs to and why it is here
// (the path from the goal down to the folder the thread is placed in); tapping it shows that
// place in the tree.
//
// Belonging: a card's thread is placed where the tree placed it (node.items, which already
// carries child threads to their parent's place, goal_tree.place_items); a thread the tree
// did not list is followed up its parent_id chain. A place counts only when its parent chain
// ends at one of the tree's top nodes (folders taken out or not placed yet do not). Each
// request is shown once, however many ways lead to it.
//
// The parent (goaltree.js) gives an empty box and its own data / state, and calls mount()
// whenever it likes: nothing is redrawn unless what is shown changed, and a card being
// answered in its text box stays in place (ConsoleSecretary.replaceContent). An answer marks
// the card sent at once and the board refresh then removes it; both are picked up by a light
// check while the box is on the page.
"use strict";

window.ConsoleGoalDecisions = (() => {
  const FIRST = 3;
  const CHECK_MS = 700;
  const STR = {
    en: {
      title: (n) => `🎯 Decisions for your goals (${n})`,
      hint: "Ranked as on the secretary home. An answer goes straight to the thread that asked.",
      goal: "For the goal:", show: "Show it in the tree", more: (n) => `Show ${n} more`, less: "Show fewer",
      region: "Decisions for your goals",
    },
    ja: {
      title: (n) => `🎯 目標に関わる判断（${n}件）`,
      hint: "秘書と同じ優先順です。ここで答えると、聞いてきたスレッドにそのまま届きます。",
      goal: "目標:", show: "木の中で場所を見る", more: (n) => `ほか ${n} 件を表示`, less: "たたむ",
      region: "目標に関わる判断",
    },
  };
  const L = () => STR[document.documentElement.lang === "ja" ? "ja" : "en"];
  const sec = () => window.ConsoleSecretary;

  let box = null;
  let tree = null;
  let board = null;
  let drawnSig = null;
  let showAll = false;
  let timer = null;

  // -- which goal a card belongs to ---------------------------------------------------------
  function placesOf(data) {
    const where = new Map();
    for (const [id, node] of Object.entries(data.nodes || {})) {
      for (const item of node.items || []) if (!where.has(item)) where.set(item, id);
    }
    return where;
  }

  // The node's chain up to a top node, top first; null when it ends anywhere else.
  function chainOf(data, nodeId) {
    const roots = new Set(data.roots || []);
    const chain = [];
    const seen = new Set();
    for (let id = nodeId; id && data.nodes[id] && !seen.has(id); id = data.nodes[id].parent) {
      seen.add(id);
      chain.unshift(data.nodes[id]);
      if (roots.has(id)) return chain;
    }
    return null;
  }

  function placeOf(card, where, byId) {
    const seen = new Set();
    let id = card.id;
    let parent = card.parent_id || null;
    while (id && !seen.has(id)) {
      seen.add(id);
      if (where.has(id)) return where.get(id);
      const item = byId.get(id);
      id = item ? item.parent_id || null : parent;
      parent = null;
    }
    return null;
  }

  function entries() {
    const s = sec();
    if (!s || !tree || !tree.available || !tree.nodes) return [];
    const where = placesOf(tree);
    const byId = board?.byId || new Map();
    const seen = new Set();
    const out = [];
    for (const card of s.all()) {
      if (card.deferred_at || seen.has(card.request_id)) continue;
      const node = placeOf(card, where, byId);
      const chain = node ? chainOf(tree, node) : null;
      if (!chain) continue;
      seen.add(card.request_id);
      out.push({ card, chain });
    }
    return out;
  }

  // -- drawing -------------------------------------------------------------------------------
  const nodeName = (n) => `${n.number ? `${n.number} ` : ""}${n.title}`;

  function reveal(chain) {
    const scope = box?.closest("#goals-tree") || document;
    const target = [...chain].reverse().map((n) => scope.querySelector(`.gtr-line[data-node="${CSS.escape(n.id)}"]`))
      .find(Boolean) || scope.querySelector(`.gtr-card[data-node="${CSS.escape(chain[0].id)}"]`);
    if (!target) return;
    target.scrollIntoView({ block: "center", behavior: "smooth" });
    target.classList.remove("gdc-flash");
    void target.offsetWidth;
    target.classList.add("gdc-flash");
    setTimeout(() => target.classList.remove("gdc-flash"), 1600);
  }

  function goalLine(chain) {
    const l = L();
    const path = chain.map(nodeName).join(" › ");
    return h("div", { class: "gdc-goal" },
      h("span", { class: "dim", text: l.goal }),
      h("button", { type: "button", class: "gdc-path", title: l.show, "aria-label": `${l.show}: ${path}`,
        onclick: () => reveal(chain), text: path }));
  }

  function cardOf({ card, chain }) {
    const node = sec().card(card);
    node.classList.add("gdc-card");
    node.prepend(goalLine(chain));
    return node;
  }

  function content(list) {
    const l = L();
    const shown = showAll ? list : list.slice(0, FIRST);
    const rest = list.length - shown.length;
    const toggle = list.length > FIRST
      ? h("button", { type: "button", class: "guide-link gdc-more", "aria-expanded": showAll ? "true" : "false",
          onclick: () => { showAll = !showAll; check(true); }, text: showAll ? l.less : l.more(rest) })
      : null;
    return h("section", { class: "gdc", role: "region", "aria-label": l.region },
      h("div", { class: "gdc-head" }, h("strong", { text: l.title(list.length) }),
        h("span", { class: "dim gdc-hint", text: l.hint })),
      h("ul", { class: "sec-cards gdc-list" }, ...shown.map(cardOf)),
      toggle);
  }

  // What the box shows: the cards and their state on this screen (sent, writing an answer),
  // not where the focus is — moving between buttons must not redraw under the person.
  function signature(list) {
    let own = "";
    try { own = JSON.stringify(JSON.parse(sec().stateKey()).slice(0, 2)); } catch { own = ""; }
    return JSON.stringify([document.documentElement.lang, showAll, own,
      list.map(({ card, chain }) => [card.request_id, card.since, card.card, card.files?.length || 0,
        (card.reasons || []).join(","), chain.map((n) => [n.id,n.title])])]);
  }

  function check(force = false) {
    if (!box) return;
    if (!box.isConnected) { stop(); return; }
    if (box.closest("[hidden]:not(.gdc-box)") || document.hidden) return;
    const list = entries();
    const sig = signature(list);
    if (!force && sig === drawnSig) return;
    drawnSig = sig;
    if (!list.length) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    box.hidden = false;
    sec().replaceContent(box, content(list));
  }

  function stop() {
    if (timer) clearInterval(timer);
    timer = null;
  }

  // el: the parent's empty box; data: the goal tree (GET /goals/tree); st: the Console state.
  function mount(el, data, st) {
    if (!el) return;
    if (el !== box) { box = el; drawnSig = null; }
    tree = data || null;
    board = st || null;
    box.classList.add("gdc-box");
    check();
    if (!timer) timer = setInterval(() => check(), CHECK_MS);
  }

  window.addEventListener("console-language-change", () => check(true));

  return { mount, entries, refresh: () => check(true) };
})();
