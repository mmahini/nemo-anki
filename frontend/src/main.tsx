import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { initPwaUpdates } from "./pwa";
import "./styles.css";
import { applyLanguage, startLanguage } from "./i18n";
import { CANONICAL_ORIGIN, leavesLegacyDomain } from "./lib/site";

const installed =
  (navigator as { standalone?: boolean }).standalone === true ||
  window.matchMedia("(display-mode: standalone)").matches;

if (
  leavesLegacyDomain({
    hostname: location.hostname,
    pathname: location.pathname,
    signedIn: !!localStorage.getItem("nemo-anki.auth"),
    installed,
  })
) {
  // Nothing else may start here: a share link would be joined on this domain
  // while the browser is on its way to the other one.
  location.replace(CANONICAL_ORIGIN + location.pathname + location.search + location.hash);
} else {
  start();
}

function start() {
  initPwaUpdates();

  // Load the language before the first paint, so the page doesn't start in English
  // and flip. If it can't be loaded, English is there.
  applyLanguage(startLanguage(), { remember: false })
    .catch(() => {})
    .finally(() => {
      ReactDOM.createRoot(document.getElementById("root")!).render(
        <React.StrictMode>
          <App />
        </React.StrictMode>,
      );
    });
}
