import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { StackedBar } from "./StackedBar";
import { TrendChart } from "./TrendChart";

afterEach(cleanup);

const SEGMENTS = [
  { key: "matched_id", label: "Matched by ID", value: 30, tone: "ok" as const, href: "#/devices?outcome=matched_id" },
  { key: "ended", label: "Ended line", value: 10, tone: "warn" as const },
  { key: "unexplained", label: "Unexplained", value: 60, tone: "bad" as const, href: "#/devices?outcome=unexplained" },
];

test("segment widths follow their share of the total", () => {
  const { container } = render(<StackedBar label="Where the invoice lands" segments={SEGMENTS} />);
  const rects = [...container.querySelectorAll("svg rect")];
  // 30 + 10 + 60 = 100, so each width is its value in percent; each starts where the last ended.
  expect(rects.map((r) => r.getAttribute("width"))).toEqual(["30%", "10%", "60%"]);
  expect(rects.map((r) => r.getAttribute("x"))).toEqual(["0%", "30%", "40%"]);
});

test("uneven totals: 1 of 3 is a third", () => {
  const { container } = render(<StackedBar label="Bar" segments={[
    { key: "a", label: "A", value: 1, tone: "ok" }, { key: "b", label: "B", value: 2, tone: "bad" },
  ]} />);
  const widths = [...container.querySelectorAll("svg rect")].map((r) => parseFloat(r.getAttribute("width")!));
  expect(widths[0]).toBeCloseTo(33.333, 2);
  expect(widths[1]).toBeCloseTo(66.667, 2);
});

test("a zero segment draws nothing but is still listed with its count", () => {
  const { container } = render(<StackedBar label="Bar" segments={[...SEGMENTS, { key: "none", label: "Standby", value: 0, tone: "muted" }]} />);
  expect(container.querySelectorAll("svg rect")).toHaveLength(3);
  const table = screen.getByRole("table", { name: "Bar" });
  expect(within(table).getByText("Standby")).toBeTruthy();
});

test("every segment is named with its count in a table; a segment with a link is a link", () => {
  render(<StackedBar label="Where the invoice lands" segments={SEGMENTS} />);
  const table = screen.getByRole("table", { name: "Where the invoice lands" });
  const rows = within(table).getAllByRole("row").slice(1).map((r) => r.textContent);
  expect(rows).toEqual(["Matched by ID3030%", "Ended line1010%", "Unexplained6060%"]);
  expect(screen.getByRole("link", { name: "Matched by ID" }).getAttribute("href")).toBe("#/devices?outcome=matched_id");
  expect(screen.queryByRole("link", { name: "Ended line" })).toBeNull();
});

test("counts are written the Greek way", () => {
  render(<StackedBar label="Bar" segments={[{ key: "a", label: "A", value: 12345, tone: "ok" }]} />);
  expect(screen.getByText("12.345")).toBeTruthy();
});

test("nothing to show says so", () => {
  render(<StackedBar label="Bar" segments={[{ key: "a", label: "A", value: 0, tone: "ok" }]} />);
  expect(screen.getByText("No devices")).toBeTruthy();
});

const POINTS = [
  { period: "2026-09", line: 90, bars: 10 },
  { period: "2026-10", line: null, bars: null },
  { period: "2026-11", line: 95, bars: 5 },
  { period: "2026-12", line: 97, bars: 3 },
];

test("the trend draws a point per month with a value and leaves a gap for a month without", () => {
  const { container } = render(<TrendChart label="12 months" lineLabel="Matched" barsLabel="Unexplained" points={POINTS} />);
  // September stands alone (October is missing), so the line is two pieces: [Sep] and [Nov, Dec].
  const lines = [...container.querySelectorAll("svg polyline")].map((p) => p.getAttribute("points")!.trim().split(/\s+/).length);
  expect(lines).toEqual([1, 2]);
  expect(container.querySelectorAll("svg circle")).toHaveLength(3);
  expect(container.querySelectorAll("svg rect")).toHaveLength(3);
});

test("the trend's numbers are in a table for screen readers, an empty month as a dash", () => {
  render(<TrendChart label="12 months" lineLabel="Matched" barsLabel="Unexplained" points={POINTS} />);
  const table = screen.getByRole("table", { name: "12 months" });
  expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Month", "Matched", "Unexplained"]);
  const rows = within(table).getAllByRole("row").slice(1).map((r) => [...r.children].map((c) => c.textContent));
  expect(rows[1]).toEqual(["October 2026", "–", "–"]);
  expect(rows[3]).toEqual(["December 2026", "97", "3"]);
});
