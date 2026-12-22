// Screen tests run in English unless they switch language themselves.
import { beforeEach } from "vitest";
import { initI18n } from "../i18n";

beforeEach(() => {
  localStorage.clear();
  initI18n("en");
});
