// Console dialogs. Each menu owns its panel and its data loading policy.
"use strict";

window.ConsolePanels = (() => {
  // Page overlays stay mounted between visits. Escape belongs to the focused overlay.
  function page(id, classes = "") {
    const shell = ["ws-shell", "page-shell", classes].filter(Boolean).join(" ");
    let panel = null;
    function hide() { if (panel) panel.hidden = true; }
    function ensure() {
      if (panel) return;
      panel = h("section", { id, class: "workspace-panel page-panel", role: "dialog", "aria-modal": "true", tabindex: "-1" });
      panel.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); hide(); } });
      panel.addEventListener("click", (e) => { if (e.target === panel) hide(); });
      document.body.append(panel);
    }
    function show(label, draw) {
      ensure();
      panel.hidden = false;
      panel.setAttribute("aria-label", label);
      $("nav").classList.remove("open");
      draw();
      panel.focus();
    }
    function render(title, close, ...content) {
      panel.replaceChildren(h("div", { class: shell },
        h("div", { class: "ws-head" },
          h("h1", { text: title }),
          h("button", { type: "button", class: "btn", text: close, onclick: hide })),
        ...content));
      // Redrawing removes the focused button. Keep Escape working, even after a refresh.
      if (!panel.hidden && !panel.contains(document.activeElement)) panel.focus();
    }
    return { ensure, show, hide, render, get visible() { return Boolean(panel && !panel.hidden); } };
  }

  // A picker is removed on dismissal. The backend and parent controls share one picker.
  function picker() {
    let panel = null;
    function close() {
      if (!panel) return;
      panel.remove();
      panel = null;
      document.removeEventListener("keydown", onKey, true);
      document.removeEventListener("click", onOutside, true);
    }
    // preventDefault: Escape closes only the panel, not a modal dialog it sits in.
    function onKey(e) { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); } }
    function onOutside(e) { if (panel && !panel.contains(e.target)) close(); }

    function create(title) {
      close();
      panel = h("div", { class: "backend-picker", role: "dialog", "aria-label": title });
      return panel;
    }
    function header(title) {
      return h("div", { class: "bp-head" }, h("strong", { text: title }),
        h("button", { class: "icon-btn", type: "button", "aria-label": "close", onclick: close, text: "×" }));
    }
    // *host*: an open modal dialog, whose top layer would otherwise hide and disable the panel.
    function mount(anchor, { flip = false, host = document.body } = {}) {
      host.append(panel);
      const r = anchor.getBoundingClientRect();
      // Keep the original anchor even when a choice redraws the menu.
      function place() {
        const below = r.bottom + 6;
        const height = panel.offsetHeight;
        const top = flip
          ? (below + height > window.innerHeight ? r.top - height - 6 : below)
          : Math.min(below, window.innerHeight - height - 8);
        panel.style.top = Math.max(8, top) + "px";
        panel.style.left = Math.max(8, Math.min(r.left, window.innerWidth - panel.offsetWidth - 8)) + "px";
      }
      place();
      // Not in a timer: a dismissal right after opening was ignored (#2768). The click that opens
      // the panel has already passed the document's capture phase, so it cannot close it.
      document.addEventListener("keydown", onKey, true);
      document.addEventListener("click", onOutside, true);
      return place;
    }
    return { create, header, mount, close, get element() { return panel; } };
  }

  return { page, picker };
})();
