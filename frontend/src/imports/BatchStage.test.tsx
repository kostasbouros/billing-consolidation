import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { FollowBatch } from "./BatchStage";
import type { Batch } from "./useBatch";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("once the month's list says a sent file is confirmed, its line says so too", async () => {
  const sent = { id: 5, status: "needs_review", source_type: "ax" } as Batch;
  fakeApi({ "GET /api/v1/imports/5": { status: 200, body: sent } });
  const { rerender } = render(<FollowBatch id={5} listed={sent} />);
  expect(await screen.findByText("Ready for review")).toBeTruthy();
  rerender(<FollowBatch id={5} listed={{ ...sent, status: "ready" }} />);
  expect(screen.getByText("Confirmed")).toBeTruthy();
  expect(screen.queryByText("Ready for review")).toBeNull();
});
