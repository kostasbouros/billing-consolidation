// Screen tests run in English unless they switch language themselves.
import { beforeEach } from "vitest";
import { initI18n } from "../i18n";

beforeEach(() => {
  if (typeof document === "undefined") return; // a test in Node's environment has no page
  localStorage.clear();
  initI18n("en");
});
