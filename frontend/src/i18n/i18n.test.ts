import { afterEach, expect, test } from "vitest";
import el from "./el.json";
import en from "./en.json";
import { initI18n, setLanguage } from "./index";

type Tree = { [key: string]: string | Tree };

function keys(tree: Tree, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([k, v]) =>
    typeof v === "string" ? [`${prefix}${k}`] : keys(v, `${prefix}${k}.`),
  );
}

function values(tree: Tree): string[] {
  return Object.values(tree).flatMap((v) => (typeof v === "string" ? [v] : values(v)));
}

afterEach(() => localStorage.clear());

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
