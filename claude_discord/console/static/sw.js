// The Console's service worker (#1812): shows the Web Push messages the relay sends when a
// thread needs the person, and opens the thread when the notification is tapped. It caches
// nothing; the Console works exactly as before without it.
"use strict";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch { data = { body: event.data && event.data.text() }; }
  const title = data.title || "Ebi AI Console";
  event.waitUntil(self.registration.showNotification(title, {
    body: data.body || "",
    tag: data.tag || "relay",
    // A newer message about the same thread replaces the old one, and still alerts.
    renotify: Boolean(data.tag),
    icon: "/static/icon.svg",
    data: { url: typeof data.url === "string" && data.url.startsWith("/") ? data.url : "/" },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL(event.notification.data && event.notification.data.url || "/", self.location.origin).href;
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of windows) {
      if (new URL(client.url).origin !== self.location.origin) continue;
      await client.focus();
      if ("navigate" in client) return client.navigate(url);
      return undefined;
    }
    return self.clients.openWindow(url);
  })());
});
