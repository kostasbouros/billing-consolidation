import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import { fakeApi, ME_ADMIN } from "../testing/fakeApi";
import { SummaryPanel } from "./SummaryPanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const URL = "GET /api/v1/periods/2026-11/summary";
const ANALYST = { ...ME_ADMIN, id: 3, permissions: ["runs:read", "runs:create"] };
const VIEWER = { ...ME_ADMIN, id: 5, permissions: ["runs:read"] };
const WRITTEN = {
  enabled: true, writing: false,
  summary: { text: "November looks steady.", model: "claude-opus-5-5", lang: "en",
    written_at: "2026-12-01T10:00:00Z", facts: { period: "2026-11", kpis: { td_units: 169 } },
    stale: false },
};

describe("the monthly summary", () => {
  test("shows nothing when the server has it off", async () => {
    const api = fakeApi({ [URL]: { status: 200, body: { enabled: false, writing: false, summary: null } } });
    const { container } = render(<SummaryPanel me={ANALYST} period="2026-11" />);
    await waitFor(() => expect(api.calls.length).toBe(1));
    expect(container.textContent).toBe("");
  });

  test("shows the text, its model and what was sent, read-only for a viewer", async () => {
    fakeApi({ [URL]: { status: 200, body: WRITTEN } });
    render(<SummaryPanel me={VIEWER} period="2026-11" />);
    expect(await screen.findByText("November looks steady.")).toBeTruthy();
    expect(screen.getByText(/claude-opus-5-5/)).toBeTruthy();
    expect(screen.getByText(/"td_units": 169/)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  test("asks for one in the screen's language, then waits for it", async () => {
    const api = fakeApi({
      [URL]: { status: 200, body: { enabled: true, writing: false, summary: null } },
      "POST /api/v1/periods/2026-11/summary": { status: 202, body: { job_id: 7 } },
    });
    render(<SummaryPanel me={ANALYST} period="2026-11" pollMs={10} />);
    fireEvent.click(await screen.findByRole("button", { name: "Write summary" }));
    api.replies[URL] = { status: 200, body: { enabled: true, writing: true, summary: null } };
    await waitFor(() => expect(api.calls.some((c) => c.method === "POST")).toBe(true));
    expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ lang: "en" });
    expect(await screen.findByText("Writing the summary…")).toBeTruthy();
    api.replies[URL] = { status: 200, body: WRITTEN };
    expect(await screen.findByText("November looks steady.")).toBeTruthy();
  });

  test("says when the summary is older than the month's published run", async () => {
    fakeApi({ [URL]: { status: 200, body: { ...WRITTEN, summary: { ...WRITTEN.summary, stale: true } } } });
    render(<SummaryPanel me={VIEWER} period="2026-11" />);
    expect(await screen.findByText(/numbers may be out of date/)).toBeTruthy();
  });

  test("a current summary has no such note", async () => {
    fakeApi({ [URL]: { status: 200, body: WRITTEN } });
    render(<SummaryPanel me={VIEWER} period="2026-11" />);
    await screen.findByText("November looks steady.");
    expect(screen.queryByText(/out of date/)).toBeNull();
  });

  test("says why the last attempt failed", async () => {
    fakeApi({ [URL]: { status: 200, body: { enabled: true, writing: false, summary: null,
      error: "PermanentJobError: no Anthropic API key is set (ANTHROPIC_API_KEY)" } } });
    render(<SummaryPanel me={ANALYST} period="2026-11" />);
    expect(await screen.findByText(/The last attempt failed: .*ANTHROPIC_API_KEY/)).toBeTruthy();
  });

  test("shows why a request was refused", async () => {
    fakeApi({
      [URL]: { status: 200, body: { enabled: true, writing: false, summary: null } },
      "POST /api/v1/periods/2026-11/summary": { status: 409, body: { title: "2026-11 has no published run" } },
    });
    render(<SummaryPanel me={ANALYST} period="2026-11" />);
    fireEvent.click(await screen.findByRole("button", { name: "Write summary" }));
    expect(await screen.findByText("2026-11 has no published run")).toBeTruthy();
  });
});
