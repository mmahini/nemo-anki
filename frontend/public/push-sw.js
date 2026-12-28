// Imported into the generated Workbox service worker (see vite.config.ts
// workbox.importScripts) so push notifications work alongside the normal
// precache/update machinery, without switching to injectManifest mode.

// The old domain only sends people on to anki.nemowise.com (src/lib/site.ts), and
// that needs the current version. So there a new version takes over at once,
// without waiting for the "update now" button. The first time, it also reloads
// the windows that are open: they would go on running the old code, which makes
// share links with the old address, until they are closed.
if (self.location.hostname === "anki.nemoapps.xyz") {
  self.addEventListener("install", () => self.skipWaiting());
  self.addEventListener("activate", (event) => event.waitUntil(reloadWindowsOnce()));
}

async function reloadWindowsOnce() {
  const done = await caches.open("legacy-windows-reloaded");
  if (await done.match("/")) return;
  await done.put("/", new Response("1"));
  await self.clients.claim();
  const windows = await self.clients.matchAll({ type: "window" });
  // Not awaited: the reload itself waits for this worker to finish activating.
  for (const w of windows) w.navigate(w.url).catch(() => {});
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
