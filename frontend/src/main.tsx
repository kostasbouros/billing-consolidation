import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { applyTheme, storedTheme } from "./frame/theme";
import { initI18n } from "./i18n";
import { loadTexts } from "./i18n/load";
import "./styles.css";

initI18n();
applyTheme(storedTheme());

// The added languages first, so the page doesn't open in another one; but a slow or missing
// server must not keep it shut.
const TEXTS_WAIT_MS = 1500;
void Promise.race([loadTexts(), new Promise((done) => setTimeout(done, TEXTS_WAIT_MS))]).then(() => {
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
});
