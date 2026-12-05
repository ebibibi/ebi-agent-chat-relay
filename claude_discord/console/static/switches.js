// Console switches (ADR-0038): on/off settings that scripts register over /api/switches and a
// person flips here. Like pages, everything a group's owner registered is drawn as text: a
// script can add a switch, never code. The menu shows the entry once any group exists.
"use strict";

window.ConsoleSwitches = (() => {
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja() ? {
    heading: "⚙️ スイッチ", close: "閉じる", on: "オン", off: "オフ", empty: "登録されたスイッチはありません",
    default: (v) => `既定: ${v ? "オン" : "オフ"}`, untouched: "未変更（既定のまま）",
    changed: (who, when) => `最終変更: ${who}・${when}`, saved: (label, v) => `${label} を${v ? "オン" : "オフ"}にしました`,
  } : {
    heading: "⚙️ Switches", close: "Close", on: "On", off: "Off", empty: "No switches registered",
    default: (v) => `Default: ${v ? "on" : "off"}`, untouched: "Unchanged (default)",
    changed: (who, when) => `Last changed by ${who}, ${when}`, saved: (label, v) => `${label}: ${v ? "on" : "off"}`,
  };
  const REFETCH_MS = 60_000;

  let groups = [];
  let fetchedAt = 0;
  let loading = null;
  let panel = null;
  const busy = new Set(); // "slug/id" being saved, so a double tap does not send twice

  async function load() {
    if (loading) return loading;
    loading = (async () => {
      try {
        const data = await api("/switches");
        groups = Array.isArray(data?.groups) ? data.groups : [];
        fetchedAt = Date.now();
      } catch { /* the menu simply keeps what it had */ }
      finally { loading = null; }
    })();
    return loading;
  }

  // Called with every board poll; the groups themselves are fetched at most once a minute.
  function onBoard() {
    if (Date.now() - fetchedAt < REFETCH_MS) return;
    const before = groups.length;
    load().then(() => { if (groups.length !== before) renderNav(); });
  }

  function nav() {
    if (!groups.length) return null;
    const count = groups.reduce((n, g) => n + (g.switches?.length || 0), 0);
    return h("div", { class: "nav-switches" },
      h("div", { class: "sep" }),
      h("button", { type: "button", class: "nav-page nav-switch", onclick: show },
        h("span", { text: L().heading }), h("span", { class: "count", text: String(count) })));
  }

  function ensurePanel() {
    if (panel) return;
    panel = h("section", { id: "switch-panel", class: "workspace-panel page-panel", role: "dialog", "aria-modal": "true", tabindex: "-1" });
    panel.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); hide(); } });
    panel.addEventListener("click", (e) => { if (e.target === panel) hide(); });
    document.body.append(panel);
  }

  async function show() {
    ensurePanel();
    panel.hidden = false;
    panel.setAttribute("aria-label", L().heading);
    $("nav").classList.remove("open");
    draw();
    panel.focus();
    await load();
    draw();
  }

  function hide() { if (panel) panel.hidden = true; }

  const when = (stamp) => {
    const d = new Date(stamp);
    return Number.isNaN(d.getTime()) ? stamp : d.toLocaleString(ja() ? "ja-JP" : undefined,
      { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
  };

  async function flip(group, sw) {
    const key = `${group.slug}/${sw.id}`;
    if (busy.has(key)) return;
    busy.add(key);
    const wanted = !sw.value;
    try {
      const data = await api(`/switches/${encodeURIComponent(group.slug)}/${encodeURIComponent(sw.id)}`,
        { method: "PATCH", body: { value: wanted } });
      const fresh = data?.switch || { ...sw, value: wanted };
      groups = groups.map((g) => g.slug !== group.slug ? g
        : { ...g, switches: g.switches.map((s) => s.id === sw.id ? fresh : s) });
      toast(L().saved(sw.label, fresh.value));
    } catch (err) { toast(err.message); }
    finally { busy.delete(key); draw(); }
  }

  function row(group, sw) {
    const l = L();
    const id = `sw-${group.slug}-${sw.id}`.replace(/[^\w-]/g, "_");
    return h("li", { class: "switch-row" },
      h("div", { class: "switch-text" },
        h("label", { class: "switch-label", for: id, text: sw.label }),
        sw.description ? h("div", { class: "switch-desc dim", text: sw.description }) : null,
        h("div", { class: "switch-meta dim", text: [
          l.default(sw.default),
          sw.set && sw.changed_at ? l.changed(sw.changed_by || "?", when(sw.changed_at)) : l.untouched,
        ].join(" · ") })),
      h("button", {
        id, type: "button", role: "switch", class: "switch-toggle" + (sw.value ? " on" : ""),
        "aria-checked": sw.value ? "true" : "false", disabled: busy.has(`${group.slug}/${sw.id}`),
        onclick: () => flip(group, sw),
      }, h("span", { class: "switch-knob" }), h("span", { class: "switch-state", text: sw.value ? l.on : l.off })));
  }

  function draw() {
    if (!panel || panel.hidden) return;
    const l = L();
    panel.replaceChildren(h("div", { class: "ws-shell page-shell switch-shell" },
      h("div", { class: "ws-head" },
        h("h1", { text: l.heading }),
        h("button", { type: "button", class: "btn", text: l.close, onclick: hide })),
      groups.length
        ? h("div", { class: "switch-groups" }, groups.map((g) => h("section", { class: "switch-group" },
          h("h2", { class: "switch-group-title", text: g.title }),
          g.description ? h("p", { class: "switch-group-desc dim", text: g.description }) : null,
          h("ul", { class: "switch-list" }, (g.switches || []).map((s) => row(g, s))))))
        : h("p", { class: "empty page-empty", text: l.empty })));
    if (!panel.contains(document.activeElement)) panel.focus();
  }

  return { onBoard, nav, show, hide, load };
})();
