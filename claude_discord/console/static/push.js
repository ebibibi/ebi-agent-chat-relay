// Web Push for this device (#1812): an opt-in switch in the side bar. When the relay has a
// VAPID key, the person can subscribe this browser; from then on the relay pushes the moments
// that need them (a new card, ❓ 👀 📋 ⚠️, an agent's alert), even with the Console closed.
// Without a key the switch never appears. On iPhone push works only from the home-screen app.
// Loaded before app.js; app.js renders ConsolePush.nav() in the side bar.
"use strict";

window.ConsolePush = (() => {
  let info = null; // { enabled, public_key, subscribed }
  let busy = false;

  const ja = () => typeof LANG === "undefined" || LANG !== "en";
  const L = () => ja() ? {
    on: "📱 この端末にプッシュ：オン", off: "📱 この端末にプッシュ：オフ",
    title: "判断カードや ❓👀📋⚠️ を、Console を閉じていてもこの端末に通知します",
    denied: "通知がブロックされています。ブラウザ（端末）の設定で、このサイトの通知を許可してください。",
    ios: "iPhone/iPad では、共有メニューの「ホーム画面に追加」で開いた Console からだけオンにできます。",
    unsupported: "このブラウザは Web Push に対応していません。",
    subscribed: "この端末でプッシュを受け取ります。テスト通知を送りました。",
    unsubscribed: "この端末へのプッシュを止めました。",
  } : {
    on: "📱 Push to this device: on", off: "📱 Push to this device: off",
    title: "Notify this device of new cards and ❓👀📋⚠️, even with the Console closed",
    denied: "Notifications are blocked. Allow them for this site in the browser (device) settings.",
    ios: "On iPhone/iPad, turn this on from the Console opened via Share → Add to Home Screen.",
    unsupported: "This browser does not support Web Push.",
    subscribed: "This device receives pushes. A test notification is on its way.",
    unsubscribed: "Stopped pushing to this device.",
  };

  const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  const iosBrowser = () => /iPad|iPhone|iPod/.test(navigator.userAgent) &&
    !(window.navigator.standalone || window.matchMedia("(display-mode: standalone)").matches);

  function keyBytes(base64url) {
    const pad = "=".repeat((4 - (base64url.length % 4)) % 4);
    const raw = atob((base64url + pad).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  }

  async function registration() {
    return navigator.serviceWorker.register("/sw.js", { scope: "/" });
  }

  async function current() {
    if (!supported()) return null;
    const reg = await navigator.serviceWorker.getRegistration("/");
    return reg ? reg.pushManager.getSubscription() : null;
  }

  async function load() {
    try {
      const sub = await current();
      const q = sub ? `?endpoint=${encodeURIComponent(sub.endpoint)}` : "";
      info = await api(`/push${q}`);
    } catch { info = { enabled: false }; }
    renderNav();
  }

  async function subscribe() {
    if (!supported()) { toast(iosBrowser() ? L().ios : L().unsupported); return; }
    if (iosBrowser()) { toast(L().ios); return; }
    const permission = await Notification.requestPermission();
    if (permission !== "granted") { toast(L().denied); return; }
    const reg = await registration();
    await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) {
      sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(info.public_key) });
    }
    await api("/push/subscriptions", { method: "POST", body: { subscription: sub.toJSON(), lang: ja() ? "ja" : "en" } });
    await api("/push/test", { method: "POST", body: {} });
    toast(L().subscribed);
  }

  async function unsubscribe() {
    const sub = await current();
    if (sub) {
      await api("/push/subscriptions", { method: "DELETE", body: { endpoint: sub.endpoint } });
      await sub.unsubscribe();
    }
    toast(L().unsubscribed);
  }

  async function toggle() {
    if (busy || !info || !info.enabled) return;
    busy = true;
    try {
      if (info.subscribed) await unsubscribe(); else await subscribe();
    } catch (err) {
      toast(err.message || String(err));
    } finally {
      busy = false;
      await load();
    }
  }

  function nav() {
    if (!info || !info.enabled) return null;
    const on = Boolean(info.subscribed);
    return h("button", { class: "nav-push" + (on ? " on" : ""), title: L().title, onclick: toggle },
      h("span", { iconText: on ? L().on : L().off }));
  }

  // Keep the worker current where the person already subscribed (it is what shows the pushes).
  if (supported()) navigator.serviceWorker.getRegistration("/").then((reg) => reg && reg.update()).catch(() => {});

  return { load, nav, toggle, isOn: () => Boolean(info && info.subscribed) };
})();
