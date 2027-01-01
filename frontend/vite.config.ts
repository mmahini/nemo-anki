import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

import topicsSeo from "./build/topicsSeo";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const backendUrl = env.VITE_BACKEND_URL ?? "http://backend:8000";

  return {
    plugins: [
      react(),
      // Public /learn URLs, SEO <head>, topic list pages and sitemap for the
      // Learn topics. Must stay before VitePWA, whose precache list it feeds.
      topicsSeo(),
      VitePWA({
        // "prompt": a detected update waits for the user — the UpdateToast
        // shows "new version available" with an update button — instead of
        // yanking the page out from under them mid-review.
        registerType: "prompt",
        // We register the service worker ourselves (src/pwa.ts) so we can also
        // poll for updates while the app stays open — installed PWAs (desktop/
        // Android) are often left running for a long time, and a plain SW only
        // checks for updates on navigation.
        injectRegister: null,
        // vite-plugin-pwa doesn't run the service worker under `vite dev` by
        // default — without this, navigator.serviceWorker.ready (src/pwa.ts,
        // src/push.ts, src/lib/pushNotifications.ts) never resolves, so any
        // push opt-in hangs forever in local dev.
        devOptions: { enabled: true, type: "module" },
        includeAssets: ["cards.svg", "favicon.ico", "apple-touch-icon-180x180.png"],
        manifest: {
          name: "Nemo Anki",
          short_name: "Nemo Anki",
          description: "Spaced-repetition flashcards for German and English.",
          theme_color: "#4c6ef5",
          background_color: "#f6f7fb",
          display: "standalone",
          // Installed app opens straight into the app, not the marketing
          // landing (LandingPage also redirects when running standalone, for
          // installs that predate this manifest).
          start_url: "/app",
          icons: [
            { src: "pwa-64x64.png", sizes: "64x64", type: "image/png" },
            { src: "pwa-192x192.png", sizes: "192x192", type: "image/png" },
            { src: "pwa-512x512.png", sizes: "512x512", type: "image/png" },
            {
              src: "maskable-icon-512x512.png",
              sizes: "512x512",
              type: "image/png",
              purpose: "maskable",
            },
          ],
        },
        workbox: {
          // Topic pages load in an iframe — a navigation request — so they must
          // reach the real file, not the SPA shell. /learn is their public,
          // shareable URL (real files written by build/topicsSeo.ts), and the
          // sitemap/robots are for crawlers.
          navigateFallbackDenylist: [/^\/api\//, /^\/media\//, /^\/topics\//, /^\/learn(\/|$)/, /^\/sitemap\.xml$/, /^\/robots\.txt$/],
          // The /learn copies are for visitors from outside; the app reads
          // the same pages from /topics. Those exist in every interface
          // language, so they're cached when read (below), not all up front.
          globIgnores: ["learn/**", "topics/**/*.html"],
          // Adds push/notificationclick handlers to the generated SW without
          // switching off generateSW mode (see public/push-sw.js).
          importScripts: ["push-sw.js"],
          runtimeCaching: [
            {
              // Network first: a page and its precached script belong together.
              urlPattern: ({ url, sameOrigin }) => sameOrigin && /^\/topics\/.*\.html$/.test(url.pathname),
              handler: "NetworkFirst",
              options: {
                cacheName: "topics-cache",
                networkTimeoutSeconds: 4,
                expiration: { maxEntries: 60 },
                cacheableResponse: { statuses: [200] },
              },
            },
            {
              // Podcasts are left out on purpose. Audio/PDFs: the endpoint
              // redirects to a short-lived storage URL and the player sends
              // Range requests there, so the service worker must not touch them.
              // Lists: they can name a private folder, and this cache is shared
              // by whoever signs in on the browser.
              urlPattern: ({ url }) =>
                url.pathname.startsWith("/api/") && !url.pathname.startsWith("/api/podcasts/"),
              handler: "NetworkFirst",
              options: {
                cacheName: "api-cache",
                networkTimeoutSeconds: 5,
                cacheableResponse: { statuses: [0, 200] },
              },
            },
            {
              urlPattern: ({ url }) => url.pathname.startsWith("/media/"),
              handler: "CacheFirst",
              options: {
                cacheName: "media-cache",
                expiration: { maxEntries: 200, maxAgeSeconds: 30 * 24 * 60 * 60 },
                cacheableResponse: { statuses: [0, 200] },
              },
            },
          ],
        },
      }),
    ],
    server: {
      host: "0.0.0.0",
      port: 5173,
      watch: { usePolling: true },
      // changeOrigin stays off: Django builds absolute media URLs from the
      // Host header (see ReelSerializer._media_url), and a rewritten Host
      // would make it emit http://backend:8000/… — unreachable from the
      // browser. ALLOWED_HOSTS defaults to * in dev, so the real Host is fine.
      proxy: {
        "/api": {
          target: backendUrl,
        },
        "/media": {
          target: backendUrl,
        },
      },
    },
    preview: {
      host: "0.0.0.0",
      port: 5173,
      proxy: {
        "/api": {
          target: backendUrl,
        },
        "/media": {
          target: backendUrl,
        },
      },
    },
  };
});
