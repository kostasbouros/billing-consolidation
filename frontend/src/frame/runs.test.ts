import { expect, test } from "vitest";
import type { components } from "../api/schema";
import { choices, defaultChoice } from "./runs";

type RunOut = components["schemas"]["RunOut"];

function run(id: number, period: string, status: string, published_at: string | null = null): RunOut {
  return {
    id, period, status, published_at, ax_batch_ids: [], td_batch_ids: [], unit_batch_id: null, unit_batch_ids: [],
    created_at: "2026-12-01T08:00:00Z", started_at: null, finished_at: null, started_by: null,
    published_by: null, engine_version: "1", rule_set_id: null, integrity_ok: true,
    integrity_failures: null, totals: null,
  };
}

test("a month's published run wins over a newer succeeded run of the same month", () => {
  const runs = [run(9, "2026-11", "succeeded"), run(7, "2026-11", "published", "2026-12-02T09:00:00Z")];
  expect(choices(runs, true)).toEqual([{ period: "2026-11", runId: 7, published: true }]);
});

test("a run that was published and then replaced counts as unpublished", () => {
  const runs = [run(9, "2026-11", "published", "2026-12-03T09:00:00Z"), run(7, "2026-11", "succeeded", "2026-12-02T09:00:00Z")];
  expect(choices(runs, true)).toEqual([{ period: "2026-11", runId: 9, published: true }]);
  expect(choices([run(7, "2026-10", "succeeded", "2026-12-02T09:00:00Z")], true))
    .toEqual([{ period: "2026-10", runId: 7, published: false }]);
});

test("a failed, queued or running run is never a choice", () => {
  const runs = [run(5, "2026-11", "failed"), run(4, "2026-11", "queued"), run(3, "2026-11", "running")];
  expect(choices(runs, true)).toEqual([]);
});

test("without the right to see unpublished runs a month with no published run is left out", () => {
  const runs = [run(9, "2026-12", "succeeded"), run(7, "2026-11", "published")];
  expect(choices(runs, false)).toEqual([{ period: "2026-11", runId: 7, published: true }]);
});

test("with that right the newest succeeded run of the month is offered", () => {
  const runs = [run(9, "2026-12", "succeeded"), run(8, "2026-12", "succeeded"), run(7, "2026-11", "published")];
  expect(choices(runs, true)).toEqual([
    { period: "2026-12", runId: 9, published: false },
    { period: "2026-11", runId: 7, published: true },
  ]);
});

test("months come newest first whatever order the runs arrive in", () => {
  const runs = [run(2, "2026-09", "published"), run(3, "2026-11", "published"), run(1, "2026-10", "published")];
  expect(choices(runs, false).map((c) => c.period)).toEqual(["2026-11", "2026-10", "2026-09"]);
});

test("the default is the newest published month even when a newer unpublished one exists", () => {
  const c = [
    { period: "2026-12", runId: 9, published: false },
    { period: "2026-11", runId: 7, published: true },
    { period: "2026-10", runId: 5, published: true },
  ];
  expect(defaultChoice(c)).toEqual({ period: "2026-11", runId: 7, published: true });
});

test("with nothing published the default is the newest month, and with nothing at all there is none", () => {
  expect(defaultChoice([{ period: "2026-12", runId: 9, published: false }]))
    .toEqual({ period: "2026-12", runId: 9, published: false });
  expect(defaultChoice([])).toBeUndefined();
});
