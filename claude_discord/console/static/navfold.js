// Fold the menu column away on a desktop window to give the list and the conversation its
// width (FullHD, and FullHD at 125% / 150% scaling). « in the menu folds it, ☰ in the list
// header brings it back; the choice is remembered per browser. On a phone the same button
// closes the drawer.
"use strict";

window.ConsoleNavFold = (() => {
  const KEY = "navCollapsed";
  const app = document.getElementById("app");
  const desktop = () => matchMedia("(min-width: 901px)").matches;
  const ja = () => document.documentElement.lang === "ja";

  const stored = () => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } };
  const remember = (on) => { try { localStorage.setItem(KEY, on ? "1" : "0"); } catch { /* private mode */ } };

  function set(on) {
    if (!app) return;
    app.classList.toggle("nav-collapsed", on);
    remember(on);
    const toggle = document.getElementById("nav-toggle");
    if (toggle) toggle.title = on ? (ja() ? "メニューを開く" : "Show menu") : "";
  }

  // ☰ in the list header: on a desktop it unfolds the column; on a phone it is the drawer.
  function header() {
    if (!desktop() || !app?.classList.contains("nav-collapsed")) return false;
    set(false);
    document.querySelector("#nav .nav-fold")?.focus();
    return true;
  }

  function mount() {
    const brand = document.querySelector("#nav .brand");
    if (!brand || brand.querySelector(".nav-fold")) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "nav-fold";
    button.textContent = "«";
    // On a phone the menu is a drawer over the list: the same button (✕, mobile.css) closes it.
    const label = () => {
      const text = desktop() ? (ja() ? "メニューを畳む" : "Hide menu") : (ja() ? "メニューを閉じる" : "Close menu");
      button.title = text;
      button.setAttribute("aria-label", text);
    };
    label();
    matchMedia("(min-width: 901px)").addEventListener("change", label);
    window.addEventListener("console-language-change", label);
    button.addEventListener("click", () => {
      if (!desktop()) {
        document.getElementById("nav").classList.remove("open");
        (document.querySelector(".detail-nav-toggle") || document.getElementById("nav-toggle"))?.focus();
        return;
      }
      set(true);
      document.getElementById("nav-toggle")?.focus();
    });
    brand.appendChild(button);
    if (stored()) set(true);
  }

  mount();
  return { set, header, collapsed: () => Boolean(app?.classList.contains("nav-collapsed")) };
})();
