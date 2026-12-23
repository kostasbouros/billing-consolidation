// WCAG 2.1 AA: normal text needs a contrast ratio of at least 4.5 against its background, in the
// light theme and the dark one. The colours are read from the stylesheet itself.
import { expect, test } from "vitest";
import css from "../styles.css?raw";

/** The custom properties declared in the block that opens with `selector {`. */
function variables(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`no block for ${selector}`);
  const body = css.slice(start, css.indexOf("}", start));
  return Object.fromEntries([...body.matchAll(/(--[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)].map((m) => [m[1], m[2]]));
}

// WCAG 2.1 relative luminance and contrast ratio, from the definitions in the recommendation.
function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const PAIRS = [
  ["--text", "--bg"], ["--text", "--surface"], ["--muted", "--surface"], ["--muted", "--bg"],
  ["--accent", "--surface"], ["--accent", "--bg"], ["--on-accent", "--accent"], ["--ok", "--surface"], ["--bad", "--surface"],
  ["--on-accent", "--bad"], ["--warn", "--surface"],
] as const;

test("the formula gives the known values for black and white", () => {
  expect(ratio("#000000", "#ffffff")).toBeCloseTo(21, 5);
  expect(ratio("#777777", "#ffffff")).toBeCloseTo(4.48, 2);
});

test.each([
  ["light", ":root"],
  ["dark", '[data-theme="dark"]'],
])("every text colour in the %s theme meets 4.5:1", (_name, selector) => {
  const v = variables(selector);
  for (const [fg, bg] of PAIRS) {
    expect(v[fg], `${fg} in ${selector}`).toBeDefined();
    expect(v[bg], `${bg} in ${selector}`).toBeDefined();
    expect(ratio(v[fg]!, v[bg]!), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5);
  }
});

test("the operating system's dark mode uses the same colours as the dark theme", () => {
  expect(variables(':root:not([data-theme="light"])')).toEqual(variables('[data-theme="dark"]'));
});

test("sidebar links wrap long labels instead of overflowing the 252 px menu", () => {
  const start = css.indexOf(".sidebar a {");
  expect(start).toBeGreaterThanOrEqual(0);
  expect(css.slice(start, css.indexOf("}", start))).toMatch(/overflow-wrap:\s*anywhere/);
});

test("links take the accent colour, not the browser's default blue, which is unreadable in the dark theme", () => {
  const start = css.search(/(^|\n)a \{/);
  expect(start, "a rule for every link").toBeGreaterThanOrEqual(0);
  expect(css.slice(start, css.indexOf("}", start))).toMatch(/color:\s*var\(--accent\)/);
});
