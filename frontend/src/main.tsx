import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { initPwaUpdates } from "./pwa";
import "./styles.css";
import { applyLanguage, startLanguage } from "./i18n";

// anki.nemowise.com is the canonical domain; anki.nemoapps.xyz is the old one.
// Send signed-out visitors over. Signed-in users stay put: the session lives in
// this origin's localStorage, so moving them would sign them out.
const LEGACY_HOST = "anki.nemoapps.xyz";
const CANONICAL_ORIGIN = "https://anki.nemowise.com";
if (location.hostname === LEGACY_HOST && !localStorage.getItem("nemo-anki.auth")) {
  location.replace(CANONICAL_ORIGIN + location.pathname + location.search + location.hash);
}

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
