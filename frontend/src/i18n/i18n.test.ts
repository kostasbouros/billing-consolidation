import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import el from "./el.json";
import en from "./en.json";
import { initI18n, languageName, languages, setLanguage } from "./index";
import { loadTexts } from "./load";

type Tree = { [key: string]: string | Tree };

function keys(tree: Tree, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([k, v]) =>
    typeof v === "string" ? [`${prefix}${k}`] : keys(v, `${prefix}${k}.`),
  );
}

function values(tree: Tree): string[] {
  return Object.values(tree).flatMap((v) => (typeof v === "string" ? [v] : values(v)));
}

afterEach(() => {
  localStorage.clear();
  vi.unstubAllGlobals();
});

test("every key exists in both languages, and none is empty", () => {
  expect(keys(el as Tree).sort()).toEqual(keys(en as Tree).sort());
  expect(keys(en as Tree).length).toBeGreaterThan(0);
  for (const v of [...values(el as Tree), ...values(en as Tree)]) expect(v.trim()).not.toBe("");
});

test("Greek is the default when nothing is stored", () => {
  expect(initI18n().language).toBe("el");
});

test("an unknown stored language falls back to Greek", () => {
  localStorage.setItem("portal.lang", "fr");
  expect(initI18n().language).toBe("el");
});

test("a stored language is used", () => {
  localStorage.setItem("portal.lang", "en");
  expect(initI18n().language).toBe("en");
});

test("setLanguage switches and stores the choice", () => {
  const i18n = initI18n("el");
  setLanguage("en");
  expect(i18n.language).toBe("en");
  expect(localStorage.getItem("portal.lang")).toBe("en");
});

const saved = (texts: Record<string, Record<string, string>>) =>
  fakeApi({ "GET /api/v1/ui-texts": { status: 200, body: { texts } } });

test("an added language is offered, opens if it was chosen, and falls back to English", async () => {
  localStorage.setItem("portal.lang", "ro");
  saved({ el: {}, en: {}, ro: { "common.save": "Salvează", "auth.tooManyMinutes_few": "Încă {{count}} minute" } });
  const i18n = initI18n();
  expect(i18n.language).toBe("el"); // until the added languages arrive
  await loadTexts();
  expect(languages()).toEqual(["el", "en", "ro"]);
  expect(languageName("ro")).toBe("Română");
  expect(i18n.language).toBe("ro");
  expect(document.documentElement.lang).toBe("ro");
  expect(i18n.t("common.save")).toBe("Salvează");
  expect(i18n.t("auth.tooManyMinutes", { count: 3 })).toBe("Încă 3 minute");
  expect(i18n.t("common.cancel")).toBe("Cancel");
});

test("corrected wording replaces the built-in one, and only until the next start", async () => {
  saved({ el: { "common.save": "Φύλαξη" }, en: { "common.cancel": "Never mind" } });
  const i18n = initI18n("el");
  await loadTexts();
  expect(i18n.t("common.save")).toBe("Φύλαξη");
  expect(i18n.t("common.cancel")).toBe("Ακύρωση");
  setLanguage("en");
  expect(i18n.t("common.cancel")).toBe("Never mind");
  expect(initI18n("el").t("common.save")).toBe("Αποθήκευση"); // the originals are untouched
});

test("without the server the built-in languages still work", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("no network")));
  const i18n = initI18n("el");
  await loadTexts();
  expect(languages()).toEqual(["el", "en"]);
  expect(i18n.t("common.save")).toBe("Αποθήκευση");
});
