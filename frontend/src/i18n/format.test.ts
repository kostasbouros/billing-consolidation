import { expect, test } from "vitest";
import { formatDate, formatDateTime, formatNumber, formatPeriod, formatUtc } from "./format";

// Expected values written by hand: Athens is UTC+2 in winter and UTC+3 in summer.
test("dates are dd/MM/yyyy in Athens time", () => {
  expect(formatDate("2026-11-30T23:30:00Z")).toBe("01/12/2026");
  expect(formatDate(new Date("2026-03-05T10:00:00Z"))).toBe("05/03/2026");
});

test("date-times are dd/MM/yyyy HH:mm in Athens time", () => {
  expect(formatDateTime("2026-07-01T10:05:00Z")).toBe("01/07/2026 13:05");
  expect(formatDateTime("2026-12-22T09:47:34Z")).toBe("22/12/2026 11:47");
});

test("UTC times say UTC", () => {
  expect(formatUtc("2026-12-22T09:47:34Z")).toBe("22/12/2026 09:47 UTC");
});

test("numbers use the el-GR separators", () => {
  expect(formatNumber(17776)).toBe("17.776");
  expect(formatNumber(62.13, 2)).toBe("62,13");
  expect(formatNumber(70, 2)).toBe("70,00");
  expect(formatNumber(0)).toBe("0");
});

test("a period is the month and year in the chosen language", () => {
  expect(formatPeriod("2026-11", "el")).toBe("Νοέμβριος 2026");
  expect(formatPeriod("2026-11", "en")).toBe("November 2026");
  expect(formatPeriod("2026-01", "el")).toBe("Ιανουάριος 2026");
});
