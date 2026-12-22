import { afterEach, expect, test } from "vitest";
import { applyTheme, storedTheme } from "./theme";

afterEach(() => {
  delete document.documentElement.dataset.theme;
});

test("light and dark are set on the page and remembered", () => {
  applyTheme("dark");
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem("portal.theme")).toBe("dark");
  applyTheme("light");
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(storedTheme()).toBe("light");
});

test("system takes the mark off the page, so the operating system's choice applies", () => {
  applyTheme("dark");
  applyTheme("system");
  expect(document.documentElement.dataset.theme).toBeUndefined();
  expect(storedTheme()).toBe("system");
});

test("nothing stored, or something unknown, is system", () => {
  expect(storedTheme()).toBe("system");
  localStorage.setItem("portal.theme", "purple");
  expect(storedTheme()).toBe("system");
});
