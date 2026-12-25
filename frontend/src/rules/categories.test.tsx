import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { CategoriesProvider, useCategories } from "./categories";

const GROUP = { key: "group", name_el: "Όμιλος", name_en: "Group", in_use: true };
const URL = "GET /api/v1/rule-categories";

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

function Name() {
  const own = useCategories();
  return <button onClick={own.reload}>{own.name("group")}</button>;
}
const shown = () => screen.getByRole("button").textContent;
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

test("a failed reload keeps the names it had", async () => {
  const api = fakeApi({ [URL]: { status: 200, body: [GROUP] } });
  render(<CategoriesProvider on><Name /></CategoriesProvider>);
  await wait(0);
  expect(shown()).toBe("Group");
  api.replies[URL] = { status: 500 };
  fireEvent.click(screen.getByRole("button"));
  await wait(0);
  expect(shown()).toBe("Group");
});

test("names that did not load are asked for again, a few times only", async () => {
  const api = fakeApi({ [URL]: { status: 500 } });
  render(<CategoriesProvider on><Name /></CategoriesProvider>);
  await wait(0);
  expect(shown()).toBe("Own category");
  await wait(600_000);
  expect(api.calls).toHaveLength(6);
  api.replies[URL] = { status: 200, body: [GROUP] };
  fireEvent.click(screen.getByRole("button"));
  await wait(0);
  expect(shown()).toBe("Group");
});

test("the names come back by themselves after a short failure", async () => {
  const api = fakeApi({ [URL]: { status: 500 } });
  render(<CategoriesProvider on><Name /></CategoriesProvider>);
  await wait(0);
  api.replies[URL] = { status: 200, body: [GROUP] };
  await wait(2_000);
  expect(shown()).toBe("Group");
});
