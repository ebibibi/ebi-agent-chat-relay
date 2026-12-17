// Declarative pages: screens that automation adds by registering data over /api/pages. The
// definitions and open counts come with every board. Everything here is drawn as text, and a
// link only ever opens in a new tab, so a page's owner cannot run code in the Console.
//
// A page doubles as a manual posting queue for any network (#1518): an item may name where it
// goes (a free label), carry images or videos, and declare a character limit. Nothing here
// knows a network by name. The link to share is kept apart from the text (#1530): some networks
// limit posts with links, so the person copies it only when they choose to.
//
// Items sharing a group are one card per piece of content (#1564, pagecards.js). The list is
// fetched as cards; an item without a group is a card of its own and is drawn as before.
// Files are saved with a normal download and picked in the posting app; nothing reads a file
// into memory to hand it to a share sheet (#1589).
//
// Cards are listed newest first unless the person flips the order with one tap; the choice is
// kept on this device per page. The server sorts (and limits) in that order, so the list
// the person works down is the list they see.
"use strict";

window.ConsolePages = (() => {
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    open: "開く", done: "完了", skip: "見送り", reopen: "未処理に戻す", copy: "本文をコピー", copied: "コピーしました",
    close: "閉じる", tab_open: "未処理", tab_done: "完了", tab_skipped: "見送り", empty: "ここには何もありません",
    by_person: "手動", by_auto: (who) => `自動確認（${who}）`, result: "結果を開く", heading: "📋 ページ",
    all: "すべて", no_target: "投稿先なし", targets: "投稿先で絞り込む",
    over: (n) => `${n} 超過`, save: "保存", play: "再生", unplayable: "再生できませんでした", result_url: "投稿URL（任意）",
    bad_url: "投稿URLは http(s) で始まるリンクにしてください", attachments: "添付",
    copy_link: "リンクをコピー", link: "共有リンク",
    posted_by_hand: "投稿済み", posted_auto: "自動で投稿済み", expired: "期限切れで見送り",
    auto_pending: "自動で投稿中", auto_silent: "自動投稿の結果が届いていません。手で投稿してください",
    auto_failed: (e) => `自動投稿できませんでした（${e}）。手で投稿してください`, not_posted: "未投稿",
    text: "本文", text_and_files: "本文と添付",
    save_kind: (kind, size) => `${kind === "video" ? "動画" : kind === "image" ? "画像" : "ファイル"}を保存${size ? `（${size}）` : ""}`,
    large: (size) => `大きいファイル${size ? `（${size}）` : ""}です。スマホに保存すると時間と容量を使います。PC で保存するか、PC・iPhone のブラウザで投稿画面を開いて添付してください。`,
    howto: "上の動画を一度保存 → 媒体ごとに「本文をコピー」→ アプリで保存した動画を選び、本文を貼り付けて投稿 →「投稿した」",
    card_files: "このカードの動画（一度保存すれば全部の媒体で使えます）",
    used_by: (t) => `${t} で使う`, saved_here: "この端末に保存済み",
    uses: (m) => m ? `🎬 ${m} の動画を使う` : "🎬 上の動画を使う",
    newest: "新しい順", oldest: "古い順", order: (now) => `並び順: ${now}（タップで切り替え）`,
  } : {
    open: "Open", done: "Done", skip: "Skip", reopen: "Back to open", copy: "Copy text", copied: "Copied",
    close: "Close", tab_open: "Open", tab_done: "Done", tab_skipped: "Skipped", empty: "Nothing here",
    by_person: "by hand", by_auto: (who) => `checked automatically (${who})`, result: "Open result", heading: "📋 Pages",
    all: "All", no_target: "No target", targets: "Filter by target",
    over: (n) => `${n} over`, save: "Save", play: "Play", unplayable: "could not be played", result_url: "Post URL (optional)",
    bad_url: "The post URL must start with http(s)", attachments: "Attachments",
    copy_link: "Copy link", link: "Link to share",
    posted_by_hand: "Posted", posted_auto: "Posted automatically", expired: "Skipped: too old",
    auto_pending: "Posting automatically", auto_silent: "No result from the automatic post. Post it by hand",
    auto_failed: (e) => `Automatic post failed (${e}). Post it by hand`, not_posted: "Not posted",
    text: "Text", text_and_files: "Text and files",
    save_kind: (kind, size) => `Save the ${kind === "video" ? "video" : kind === "image" ? "image" : "file"}${size ? ` (${size})` : ""}`,
    large: (size) => `A large file${size ? ` (${size})` : ""}: saving it on a phone takes time and space. Save it on a computer, or open the composer in a browser on a computer or iPhone and attach it there.`,
    howto: "Save the video above once → per target, \"Copy text\" → in the app, pick the saved video and paste → \"Posted\"",
    card_files: "Videos on this card (save once, use on every target)",
    used_by: (t) => `used on ${t}`, saved_here: "saved on this device",
    uses: (m) => m ? `🎬 uses video ${m}` : "🎬 uses the video above",
    newest: "Newest first", oldest: "Oldest first", order: (now) => `Order: ${now} (tap to switch)`,
  };
  const STORED = "/console/api/pages/";

  let pages = [];
  let panel = null;
  let current = null;
  let tab = "open";
  let cards = []; // the tab's cards; a card is a group of items, or one item without a group
  let target = null; // null = every target
  let order = "newest"; // "newest" | "oldest", remembered per page on this device
  const blobs = new Map(); // stored image URL -> Promise<Blob>; videos are too large to keep

  function onBoard(list) {
    pages = Array.isArray(list) ? list : [];
    if (!panel || panel.hidden || !current) return;
    const fresh = pages.find((p) => p.slug === current.slug);
    if (!fresh) { hide(); return; }
    const changed = fresh.open_count !== current.open_count;
    current = fresh;
    // Automation may have resolved something while the panel was open.
    if (changed) load();
  }

  const onScreen = (p) => p.kind === "board" && state.view === window.ConsoleBoards.keyOf(p.slug);

  function nav() {
    if (!pages.length) return null;
    let shortcut=0;
    return h("div", { class: "nav-pages" },
      h("div", { class: "sep" }),
      h("div", { class: "dim nav-heading", text: L().heading }),
      ...pages.map((p) => h("button", {
        type: "button", class: "nav-page" + (onScreen(p) ? " active" : ""), "aria-current": onScreen(p) ? "page" : null,
        // A board page is a view of its own (pageboard.js); a list opens over the one on screen.
        onclick: () => (p.kind === "board" ? window.ConsoleBoards.open({ slug: p.slug }) : show(p.slug)),
      }, h("span", { text: p.title }), p.kind==="board" && ++shortcut<=9 ? h("kbd",{class:"dim",text:"g "+shortcut}) : null, h("span", {
        class: "count" + (p.open_count ? " hot" : ""), text: p.open_count ? String(p.open_count) : "",
      }))));
  }

  function ensurePanel() {
    if (panel) return;
    panel = h("section", { id: "page-panel", class: "workspace-panel page-panel", role: "dialog", "aria-modal": "true", tabindex: "-1" });
    panel.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); hide(); } });
    panel.addEventListener("click", (e) => { if (e.target === panel) hide(); });
    document.body.append(panel);
  }

  const targetKey = (slug) => `page-target:${slug}`;
  const orderKey = (slug) => `page-order:${slug}`;
  const ORDERS = ["newest", "oldest"];
  function storedOrder(slug) {
    let saved = null;
    try { saved = localStorage.getItem(orderKey(slug)); } catch { /* storage blocked */ }
    return ORDERS.includes(saved) ? saved : "newest";
  }

  function show(slug) {
    const page = pages.find((p) => p.slug === slug);
    if (!page) return;
    ensurePanel();
    current = page;
    tab = "open";
    cards = [];
    target = localStorage.getItem(targetKey(slug));
    order = storedOrder(slug);
    panel.hidden = false;
    panel.setAttribute("aria-label", page.title);
    $("nav").classList.remove("open");
    draw();
    panel.focus();
    load();
  }

  function hide() { if (panel) panel.hidden = true; }

  async function load() {
    const slug = current.slug;
    const wanted = tab;
    const sorted = order;
    try {
      const data = await api(`/pages/${encodeURIComponent(slug)}/cards?state=${wanted}&order=${sorted}`);
      // A tab or page changed while this was on its way: the newer request will draw.
      if (current?.slug !== slug || tab !== wanted || order !== sorted) return;
      cards = sortCards(data.cards || []);
      draw();
    } catch (err) { toast(err.message); }
  }

  // Which tab a card belongs on, from its rows (as the server decides it).
  const tabOf = (card) => card.items.some((i) => i.state === "open") ? "open"
    : card.items.some((i) => i.state === "done") ? "done" : "skipped";

  // Answers the updated item, or null when the change failed (already shown as a toast).
  async function change(item, state, resultUrl = "") {
    try {
      const body = resultUrl ? { state, result_url: resultUrl } : { state };
      const data = await api(`/pages/${encodeURIComponent(current.slug)}/items/${encodeURIComponent(item.key)}`,
        { method: "PATCH", body });
      const updated = { ...item, ...(data?.item || {}), state };
      cards = cards.map((c) => ({ ...c, items: c.items.map((i) => i.key === item.key ? updated : i) }))
        .filter((c) => tabOf(c) === tab);
      draw();
      refresh();
      return updated;
    } catch (err) { toast(err.message); return null; }
  }

  async function copy(text) {
    try { await navigator.clipboard.writeText(text); toast(L().copied); }
    catch (err) { toast(err.message); }
  }

  // -- attachments ----------------------------------------------------------------------------
  const stored = (a) => typeof a.url === "string" && a.url.startsWith(STORED);
  const icon = (kind) => kind === "image" ? "🖼️" : kind === "video" ? "🎬" : "📎";

  function blobOf(a) {
    const url = a.url;
    if (a.kind === "video") return window.ConsolePreview.fetchBlob(url);
    if (!blobs.has(url)) {
      const pending = window.ConsolePreview.fetchBlob(url);
      blobs.set(url, pending);
      pending.catch(() => blobs.delete(url));
    }
    return blobs.get(url);
  }

  // A data: URL, not a blob: one: the Console's CSP allows img-src 'self' data: only.
  const dataUrl = (blob) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });

  // Signed in with a session cookie, the browser fetches a stored video itself: in ranges, so
  // it plays at once, seeks, resumes a broken download and never holds a gigabyte in memory.
  // A bearer token cannot ride on <video src> or a plain link; that sign-in keeps the blob.
  const streams = (a) => a.kind === "video" && !localStorage.getItem("token");

  async function save(a) {
    if (streams(a)) {
      const link = h("a", { href: `${a.url}?download=1`, download: a.name });
      document.body.append(link);
      link.click();
      link.remove();
      return;
    }
    try {
      const href = URL.createObjectURL(await blobOf(a));
      const link = h("a", { href, download: a.name });
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(href), 10000);
    } catch (err) { toast(err.message); }
  }

  function imageTile(a) {
    const tile = h("button", { type: "button", class: "page-thumb", title: a.name, "aria-label": a.name },
      h("span", { class: "page-thumb-wait", text: icon("image") }));
    blobOf(a).then(dataUrl).then((src) => {
      tile.replaceChildren(h("img", { src, alt: a.name }));
    }).catch(() => tile.replaceChildren(h("span", { class: "page-thumb-wait", text: "⚠️" })));
    tile.addEventListener("click", () => {
      const lightbox = window.ConsoleLightbox;
      if (lightbox) lightbox(a.name, blobOf(a).then(dataUrl), () => save(a));
    });
    return tile;
  }

  // Videos are fetched only when asked for: a phone should not download every clip on open.
  function videoTile(a) {
    const tile = h("button", { type: "button", class: "page-thumb page-video", title: a.name },
      h("span", { text: `▶ ${L().play}` }), h("span", { class: "page-thumb-name", text: a.name }));
    tile.addEventListener("click", async () => {
      try {
        const src = streams(a) ? a.url : URL.createObjectURL(await blobOf(a));
        const video = h("video", { class: "page-player", src, controls: "", playsinline: "", preload: "metadata" });
        video.addEventListener("error", () => toast(`${a.name}: ${L().unplayable}`));
        tile.replaceWith(video);
        video.play().catch(() => { /* a click is not always enough to autoplay */ });
      } catch (err) { toast(err.message); }
    });
    return tile;
  }

  function attachment(a) {
    if (!stored(a)) {
      return h("div", { class: "page-file" },
        h("a", { class: "page-file-link", href: a.url, target: "_blank", rel: "noopener noreferrer",
          text: `${icon(a.kind)} ${a.name} ↗` }));
    }
    return h("div", { class: "page-file" },
      a.kind === "video" ? videoTile(a) : a.kind === "image" ? imageTile(a)
        : h("span", { class: "page-file-name", text: `${icon(a.kind)} ${a.name}` }),
      h("button", { type: "button", class: "btn page-save", text: `⬇ ${L().save}`,
        "aria-label": `${L().save}: ${a.name}`, onclick: () => save(a) }));
  }

  // -- rows -----------------------------------------------------------------------------------
  const button = (text, onclick, cls = "btn") => h("button", { type: "button", class: cls, text, onclick });
  const link = (text, url, cls) => h("a", { class: cls, href: url, target: "_blank", rel: "noopener noreferrer", text });
  const when = (iso) => {
    const moment = new Date(iso);
    return Number.isNaN(moment.getTime()) ? "" : moment.toLocaleString(ja() ? "ja-JP" : "en-US",
      { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
  };

  function resolution(item) {
    const l = L();
    const who = item.resolved_by === "person" ? l.by_person : item.resolved_by ? l.by_auto(item.resolved_by) : "";
    return [when(item.resolved_at), who].filter(Boolean).join(" · ");
  }

  function counter(item) {
    if (!item.limit) return null;
    const over = item.length - item.limit;
    return h("span", { class: "page-count" + (over > 0 ? " over" : ""),
      text: `${item.length} / ${item.limit}` + (over > 0 ? ` · ⚠ ${L().over(over)}` : "") });
  }

  function openActions(item, labels) {
    const l = L();
    const posted = h("input", { type: "url", class: "page-result", placeholder: l.result_url,
      "aria-label": l.result_url, inputmode: "url", autocomplete: "off" });
    const done = () => {
      const url = posted.value.trim();
      if (url && !/^https?:\/\/\S+$/i.test(url)) { toast(l.bad_url); posted.focus(); return; }
      change(item, "done", url);
    };
    posted.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); done(); } });
    return [item.url ? link(labels.open, item.url, "btn primary page-open") : null,
      item.body ? button(l.copy, () => copy(item.body), "btn page-copy") : null,
      item.link ? button(`🔗 ${l.copy_link}`, () => copy(item.link), "btn page-copy-link") : null,
      posted,
      button(labels.done, done, "btn page-done"),
      button(labels.skip, () => change(item, "skipped"))];
  }

  function row(item) {
    const l = L();
    const labels = {
      open: current.open_label || l.open, done: current.done_label || l.done, skip: current.skip_label || l.skip,
    };
    const actions = tab === "open"
      ? openActions(item, labels)
      : [item.result_url ? link(l.result, item.result_url, "btn") : null,
         button(l.reopen, () => change(item, "open"))];
    const files = item.attachments || [];
    return h("li", { class: "page-item", "data-key": item.key },
      item.target || item.title ? h("div", { class: "page-item-head" },
        item.target ? h("span", { class: "page-target", text: item.target }) : null,
        item.title ? h("span", { class: "page-item-title", text: item.title }) : null) : null,
      item.body ? h("div", { class: "page-item-body", text: item.body }) : null,
      item.link ? h("div", { class: "page-item-link", "aria-label": l.link },
        h("span", { class: "dim", text: `🔗 ${l.link}: ` }), link(item.link, item.link, "page-link")) : null,
      files.length ? h("div", { class: "page-files", "aria-label": l.attachments }, files.map(attachment)) : null,
      h("div", { class: "page-item-meta dim" },
        counter(item),
        h("span", { text: [when(item.created_at), item.source, tab === "open" ? "" : resolution(item)]
          .filter(Boolean).join(" · ") })),
      h("div", { class: "page-item-actions" }, actions));
  }

  function tabButton(key, text) {
    return h("button", {
      type: "button", class: "page-tab" + (tab === key ? " on" : ""), "aria-pressed": tab === key ? "true" : "false",
      text, onclick: () => { tab = key; cards = []; draw(); load(); },
    });
  }

  // -- the order ------------------------------------------------------------------------------
  // The server sorts and limits in the asked order; the list is sorted here too, the same way,
  // so the order holds even against a server that does not know `order` yet (a static file is
  // served fresh while the process may still run older code).
  const latest = (card) => card.latest_at
    || card.items.reduce((max, i) => (i.created_at > max ? i.created_at : max), card.created_at || "");
  function sortCards(list) {
    const time = tab !== "open" ? (c) => c.resolved_at || ""
      : order === "newest" ? latest : (c) => c.created_at || "";
    const sign = order === "newest" ? -1 : 1;
    // A stable sort: cards at the same time keep the server's order.
    return list.map((card, i) => ({ card, i, t: time(card) }))
      .sort((a, b) => (a.t < b.t ? -sign : a.t > b.t ? sign : a.i - b.i)).map((x) => x.card);
  }

  function flipOrder() {
    order = order === "newest" ? "oldest" : "newest";
    try { localStorage.setItem(orderKey(current.slug), order); } catch { /* storage blocked */ }
    cards = sortCards(cards); // at once; the server's list replaces it
    draw();
    load();
  }

  function orderButton() {
    const l = L();
    const now = order === "newest" ? l.newest : l.oldest;
    return h("button", {
      type: "button", class: "page-order", "data-order": order, title: l.order(now),
      "aria-label": l.order(now), onclick: flipOrder,
    }, h("span", { "aria-hidden": "true", text: "⇅" }), h("span", { text: now }));
  }

  // -- the target filter ----------------------------------------------------------------------
  // On the open tab a card also shows rows already finished; the filter counts what is left.
  const counted = (item) => tab !== "open" || item.state === "open";
  const rowsOf = () => cards.flatMap((c) => c.items).filter(counted);

  function targetCounts() {
    const counts = new Map();
    for (const item of rowsOf()) counts.set(item.target || "", (counts.get(item.target || "") || 0) + 1);
    return counts;
  }

  const kit = {
    L, tab: () => tab, order: () => order, labels: () => ({
      open: current.open_label || L().open, done: current.done_label || L().done, skip: current.skip_label || L().skip,
    }),
    change, copy, toast: (text) => toast(text), attachment, counter, when, save,
    storedFiles: (item) => (item.attachments || []).filter(stored),
    button: (...args) => button(...args), link: (...args) => link(...args), redraw: () => draw(),
  };

  function choose(value) {
    target = value;
    if (value === null) localStorage.removeItem(targetKey(current.slug));
    else localStorage.setItem(targetKey(current.slug), value);
    draw();
  }

  function targetBar(counts, active) {
    // Only worth a row when the list holds more than one target.
    if (counts.size < 2) return null;
    const l = L();
    const chip = (value, text, n) => h("button", {
      type: "button", class: "page-chip" + (active === value ? " on" : ""),
      "aria-pressed": active === value ? "true" : "false", onclick: () => choose(value),
    }, h("span", { text }), h("span", { class: "count", text: String(n) }));
    const named = [...counts.keys()].filter(Boolean).sort((a, b) => a.localeCompare(b));
    return h("div", { class: "page-targets", role: "group", "aria-label": l.targets },
      chip(null, l.all, rowsOf().length),
      ...named.map((value) => chip(value, value, counts.get(value))),
      counts.has("") ? chip("", l.no_target, counts.get("")) : null);
  }

  function draw() {
    if (!panel || !current) return;
    const l = L();
    const counts = targetCounts();
    // A remembered target with nothing in this list shows everything rather than an empty page.
    const active = target !== null && counts.has(target) && counts.size > 1 ? target : null;
    const matches = (i) => active === null || ((i.target || "") === active && counted(i));
    const shown = cards.map((c) => ({ card: c, rows: c.items.filter(matches) })).filter((c) => c.rows.length);
    const count = tab === "open" && current.open_count ? ` · ${current.open_count}` : "";
    panel.replaceChildren(h("div", { class: "ws-shell page-shell" },
      h("div", { class: "ws-head" },
        h("h1", { text: current.title + count }),
        button(l.close, hide)),
      h("div", { class: "page-tabs" },
          tabButton("open", l.tab_open), tabButton("done", l.tab_done), tabButton("skipped", l.tab_skipped),
          orderButton()),
      targetBar(counts, active),
      shown.length
        ? h("ul", { class: "page-items" }, shown.map(({ card, rows }) => card.group
          ? window.ConsolePageCards.card(card, rows, kit) : row(rows[0])))
        : h("p", { class: "empty page-empty", text: l.empty })));
    // Redrawing removes the focused button; keep focus inside so Escape still closes the panel.
    if (!panel.hidden && !panel.contains(document.activeElement)) panel.focus();
  }

  return { onBoard, nav, show, hide };
})();
