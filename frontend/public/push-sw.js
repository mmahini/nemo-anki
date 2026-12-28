// Imported into the generated Workbox service worker (see vite.config.ts
// workbox.importScripts) so push notifications work alongside the normal
// precache/update machinery, without switching to injectManifest mode.

// On the old domain a new version takes over at once instead of waiting for the
// "update now" button: until it does, the cached app keeps opening there and
// never sends anyone to anki.nemowise.com (see src/lib/site.ts).
if (self.location.hostname === "anki.nemoapps.xyz") {
  self.addEventListener("install", () => self.skipWaiting());
}

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    // Non-JSON payload — fall back to the defaults below.
  }
  const title = data.title || "Nemo Anki";
  const options = {
    body: data.body || "",
    icon: "/pwa-192x192.png",
    badge: "/pwa-64x64.png",
    data: { url: data.url || "/" },
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((list) => {
      for (const client of list) {
        if (client.url === url && "focus" in client) return client.focus();
      }
      if (self.clients.openWindow) return self.clients.openWindow(url);
    }),
  );
});
