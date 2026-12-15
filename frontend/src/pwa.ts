import { registerSW } from "virtual:pwa-register";

// How often an already-open tab re-checks for a new deployment. Installed
// PWAs (desktop/Android) are frequently left running for hours, and a
// service worker only checks for updates on its own when the page navigates
// — without this, those sessions would keep running stale code until the
// user happened to close and reopen the app.
const UPDATE_CHECK_INTERVAL_MS = 60 * 60 * 1000;

/** Fired on window when a new version is downloaded and waiting. */
export const PWA_UPDATE_EVENT = "nemo:pwa-update";

let updateSW: ((reloadPage?: boolean) => Promise<void>) | null = null;
let updateReady = false;
let swRegistration: ServiceWorkerRegistration | null = null;

/** Register the service worker and keep it fresh. `registerType: "prompt"`
 * (see vite.config.ts) parks a detected update in "waiting" until the user
 * accepts it — UpdateToast listens for PWA_UPDATE_EVENT and offers an
 * "update now" button that calls applyPwaUpdate(). */
export function initPwaUpdates(): void {
  if (!("serviceWorker" in navigator)) return;

  updateSW = registerSW({
    immediate: true,
    onNeedRefresh() {
      updateReady = true;
      window.dispatchEvent(new CustomEvent(PWA_UPDATE_EVENT));
    },
    onRegisteredSW(_url, registration) {
      if (!registration) return;
      swRegistration = registration;
      window.setInterval(() => {
        registration.update().catch(() => {});
      }, UPDATE_CHECK_INTERVAL_MS);

      // Installed PWAs are often reopened from a home-screen/desktop icon
      // rather than freshly navigated to, so also check the moment the app
      // regains focus (e.g. switching back to it after a while).
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") {
          registration.update().catch(() => {});
        }
      });
    },
  });
}

/** An update is downloaded and waiting (for components that mount after the
 * event already fired). */
export function pwaUpdateReady(): boolean {
  return updateReady;
}

/** How long to wait for the new service worker to take over before
 * reloading anyway. */
const UPDATE_FALLBACK_MS = 4000;

/** Activate the waiting service worker and reload onto the new version.
 *
 * Never leaves the app stuck on "Updating…": when several deploys land in a
 * row, the worker the prompt was raised for can be replaced by a newer one
 * while it waits, and the plugin's own skip-waiting message then goes to a
 * discarded worker, so the "controlling" event it reloads on never fires.
 * So also tell whichever worker is waiting now to take over, reload as soon
 * as any new worker controls the page, and reload regardless after a few
 * seconds (a plain reload is enough once the new worker is active, and at
 * worst shows the current version again). */
export function applyPwaUpdate(): Promise<void> {
  let reloaded = false;
  const reload = () => {
    if (reloaded) return;
    reloaded = true;
    window.location.reload();
  };
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.addEventListener("controllerchange", reload, { once: true });
  }
  swRegistration?.waiting?.postMessage({ type: "SKIP_WAITING" });
  window.setTimeout(reload, UPDATE_FALLBACK_MS);
  return (updateSW ? updateSW(true) : Promise.resolve()).catch(() => reload());
}
