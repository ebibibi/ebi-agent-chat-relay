// Leave work at night. The 🌙 beside the capture box starts the night shift (#1511): the server
// picks the threads whose next move is the agent's own and hands them the night instruction
// after a short grace period; what the box holds goes along as the top-priority line, and the
// panel under the box lets the person take threads out before they are sent, then shows how each
// is doing. With an empty box and a recent shift the 🌙 only shows that panel (#2802). The 🌃 beside a
// reply box puts the night-instruction template into that box (#1476), sending nothing. The
// person's quiet hours tell notify.js when to stay silent. Quiet hours are off unless
// the person set them (GET /console/api/night). Loaded before notify.js and app.js.
"use strict";

window.ConsoleNight = (() => {
  const REFRESH_MS = 10 * 60 * 1000;
  const STATUS_MS = 30 * 1000; // how often an open panel re-reads how the threads are doing
  let data = null; // { template, settings }
  let loadedAt = 0;
  let loading = null;

  async function load(force = false) {
    if (!force && data && Date.now() - loadedAt < REFRESH_MS) return data;
    if (!loading) {
      loading = api(`/night?lang=${templateLanguage()}`)
        .then((d) => { data = d; loadedAt = Date.now(); return d; })
        .catch(() => data) // no settings: the button falls back to nothing, notifications ring as before
        .finally(() => { loading = null; });
    }
    return loading;
  }

  async function insert(box) {
    const d = await load();
    if (!d || !d.template) { toast(templateLanguage() === "ja" ? "テンプレートを読めませんでした" : "Could not load the template"); return; }
    insertReplyTemplate(box, d.template, { includeDraft: true });
  }

  function button(box) {
    const label = templateLanguage() === "ja" ? "夜の指示テンプレートを入れる（送信はしません）" : "Insert the night-instruction template (does not send)";
    return h("button", { class: "btn night", type: "button", title: label, "aria-label": label,
      onclick: (e) => { e.preventDefault(); insert(typeof box === "function" ? box() : box); }, text: "🌃" });
  }

  const minutes = (hhmm) => { const [a, b] = hhmm.split(":").map(Number); return a * 60 + b; };

  // Whether the browser's clock is inside the person's quiet window.
  function quietNow(at = new Date()) {
    const s = data && data.settings;
    if (!s || !s.quiet_enabled) return false;
    const now = at.getHours() * 60 + at.getMinutes();
    const start = minutes(s.quiet_start);
    const end = minutes(s.quiet_end);
    return start < end ? now >= start && now < end : now >= start || now < end;
  }

  // Whether *item* still rings inside the quiet window.
  function urgent(item) {
    const s = data && data.settings;
    if (!s) return true;
    if ((s.urgent_statuses || []).includes(item.status)) return true;
    const title = String(item.title || item.thread_name || "").toLowerCase();
    return (s.urgent_keywords || []).some((w) => title.includes(String(w).toLowerCase()));
  }

  // -- the night shift (#1511) ---------------------------------------------------
  const L = () => templateLanguage() === "ja" ? {
    title: "🌙 夜番に任せたもの", none: "今夜AIに任せられるスレッドはありませんでした。判断が要るものは朝の1通に出ます。",
    wait: (s) => `${s}秒後に送ります。外したいものは ✕ を押してください。`, sent: "送りました。いまの状態を下に出しています。結果は朝の1通にも出ます。",
    earlier: (n) => `先に任せたもの（24時間以内・${n}件）`, more: "さらに任せる",
    cancelAll: "全部取り消す", take: "外す", close: "閉じる", note: "最優先の指示",
    st: { planned: "送る前", sent: "送った", cancelled: "取り消し", skipped: "見送り" },
    label: "夜番に任せる：AIが続きを持っているスレッドに夜の指示を送ります（入力欄の文は最優先の指示になります）。任せた後に空欄で押すと状況を見られます",
  } : {
    title: "🌙 Handed to the night shift", none: "No thread for the agents tonight. Decisions wait in the morning brief.",
    wait: (s) => `Sending in ${s}s. Press ✕ to take a thread out.`, sent: "Sent. Their status now is below; results also show in the morning brief.",
    earlier: (n) => `Handed over earlier (last 24 hours, ${n})`, more: "Hand over more",
    cancelAll: "Cancel all", take: "Take out", close: "Close", note: "Top priority",
    st: { planned: "planned", sent: "sent", cancelled: "cancelled", skipped: "skipped" },
    label: "Night shift: hand the agents' own next moves the night instruction (the box text becomes the top priority). Tap again with an empty box to see how they are doing",
  };
  let panel = null;
  let timer = null;

  // What a row says: before sending its place in the shift, afterwards how the thread is doing.
  function stateText(entry, l) {
    if (entry.state !== "sent" || !entry.status) return l.st[entry.state] || entry.state;
    return `${STATUS_ICON[entry.status] || "·"} ${T.st[entry.status] || entry.status}`;
  }

  function row(entry, l) {
    return h("li", { class: `night-item ${entry.state}` },
      h("a", { href: `#focus/${entry.id}`, title: entry.title || entry.id, text: entry.title || entry.id }),
      h("span", { class: "dim night-state", text: stateText(entry, l) }),
      entry.state === "planned" ? h("button", { class: "icon-btn", type: "button", title: l.take, "aria-label": l.take,
        onclick: () => cancel(entry.id), text: "✕" }) : null);
  }

  function foot(shift, planned, items, l) {
    const left = shift.dispatch_at ? Math.max(0, Math.round((Date.parse(shift.dispatch_at) - Date.now()) / 1000)) : 0;
    if (planned.length) return h("div", { class: "night-foot" }, h("span", { text: l.wait(left) }),
      h("button", { class: "btn", type: "button", onclick: () => cancel(null), text: l.cancelAll }));
    return h("div", { class: "night-foot" },
      h("span", { class: "dim", text: items.some((e) => e.state === "sent") ? l.sent : l.none }),
      items.length ? h("button", { class: "btn night-more", type: "button", onclick: () => handOver(null), text: l.more }) : null);
  }

  function drawShift(shift) {
    if (!panel) return;
    const l = L();
    const all = (shift && shift.items) || [];
    const earlier = all.filter((e) => e.state === "sent" && Date.parse(e.sent_at) < Date.parse(shift.started_at));
    const items = all.filter((e) => !earlier.includes(e));
    const planned = items.filter((e) => e.state === "planned");
    const folded = panel.querySelector(".night-earlier");
    const wasOpen = folded ? folded.open : !items.length;
    panel.hidden = false;
    // The countdown and its button stay above the list, so a long list cannot push them away.
    panel.replaceChildren(...[
      h("div", { class: "night-head" }, h("strong", { text: l.title }),
        h("button", { class: "icon-btn", type: "button", "aria-label": l.close, onclick: closePanel, text: "×" })),
      shift && shift.note ? h("div", { class: "dim", text: `${l.note}: ${shift.note}` }) : null,
      shift ? foot(shift, planned, items, l) : h("p", { text: l.none }),
      h("div", { class: "night-scroll" },
        items.length ? h("ul", { class: "night-list" }, ...items.map((e) => row(e, l))) : null,
        earlier.length ? h("details", { class: "night-earlier", ...(wasOpen ? { open: "" } : {}) },
          h("summary", { text: l.earlier(earlier.length) }),
          h("ul", { class: "night-list" }, ...earlier.map((e) => row(e, l)))) : null)].filter(Boolean));
    clearTimeout(timer);
    const left = planned.length ? Date.parse(shift.dispatch_at) - Date.now() : 0;
    if (planned.length) timer = setTimeout(refreshShift, left > 0 ? Math.min(left + 1500, 10000) : 5000);
    else if (all.length) timer = setTimeout(refreshShift, STATUS_MS);
  }

  function closePanel() { clearTimeout(timer); if (panel) panel.hidden = true; }

  async function refreshShift() {
    try {
      const { shift } = await api("/night/shift");
      if (panel && !panel.hidden) drawShift(shift);
    } catch { // the panel keeps what it showed, and asks again
      if (panel && !panel.hidden) timer = setTimeout(refreshShift, STATUS_MS);
    }
  }

  async function cancel(itemId) {
    try {
      const q = itemId ? `?item=${encodeURIComponent(itemId)}` : "";
      drawShift((await api(`/night/shift${q}`, { method: "DELETE" })).shift);
    } catch (err) { toast(err.message); }
  }

  function openPanel(box, shift) {
    if (!panel) {
      panel = h("section", { class: "night-panel", id: "night-panel", "aria-live": "polite" });
      const anchor = document.getElementById("capture-status") || box.closest("form");
      anchor.after(panel);
    }
    drawShift(shift);
  }

  async function handOver(box) {
    const note = box ? box.value.trim() : "";
    try {
      const res = await api("/night/shift", { method: "POST", body: { note: note || null, lang: templateLanguage() } });
      if (note) { box.value = ""; box.dispatchEvent(new Event("input", { bubbles: true })); }
      openPanel(box, res.shift);
    } catch (err) { toast(err.message); }
  }

  // A tap with nothing written, after a recent shift, looks at that shift; it hands nothing over.
  async function startShift(box) {
    if (!box.value.trim()) {
      try {
        const { shift } = await api("/night/shift");
        if (shift && shift.active) { openPanel(box, shift); return; }
      } catch (err) { toast(err.message); return; }
    }
    await handOver(box);
  }

  function shiftButton(box) {
    const l = L();
    return h("button", { class: "btn night", type: "button", title: l.label, "aria-label": l.label,
      onclick: (e) => { e.preventDefault(); startShift(box); }, text: "🌙" });
  }

  return { load, insert, button, shiftButton, quietNow, urgent };
})();
