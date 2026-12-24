import { expect, test } from "vitest";
import { placeholders, sourceTexts, usable } from "./texts";

const forms = (lang: string) =>
  sourceTexts(lang).filter((s) => s.key.startsWith("auth.tooManyMinutes_")).map((s) => s.key.split("_")[1]).sort();

test("a language gets every plural form it uses, and the numbers that take it", () => {
  expect(forms("en")).toEqual(["one", "other"]);
  expect(forms("ro")).toEqual(["few", "one", "other"]);
  expect(forms("pl")).toEqual(["few", "many", "one", "other"]);
  const few = sourceTexts("pl").find((s) => s.key === "auth.tooManyMinutes_few")!;
  expect(few.en).toBe("Too many attempts. Try again in {{count}} minutes.");
  expect(few.numbers).toBe("2, 3, 4");
});

test("Greek and English need exactly the built-in texts, each once", () => {
  const keys = sourceTexts("el").map((s) => s.key);
  expect(new Set(keys).size).toBe(keys.length);
  expect(sourceTexts("en").map((s) => s.key)).toEqual(keys);
  expect(keys).toContain("common.save");
});

test("placeholders are found whatever the spacing, each once", () => {
  expect(placeholders("{{ n }} of {{max}}, {{n}}")).toEqual(["{{max}}", "{{n}}"]);
});

test("a saved text that no longer fits the release is not shown", () => {
  expect(usable("ro", {
    "common.save": "Salvează",
    "no.longer.there": "Vechi",
    "auth.tooManyMinutes_few": "Așteptați", // lost {{count}}
  })).toEqual({ "common.save": "Salvează" });
});

test("no English text starts or ends with a space", () => {
  // The server trims what it stores, so such a text would look changed, and be sent again, for ever.
  expect(sourceTexts("en").filter((s) => s.en !== s.en.trim())).toEqual([]);
});
