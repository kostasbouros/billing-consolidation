import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN } from "../testing/fakeApi";
import { UserMenu } from "./UserMenu";

afterEach(() => {
  cleanup();
  delete document.documentElement.dataset.theme;
});

test("it shows who is signed in, and the menu is named by the visible name", () => {
  render(<UserMenu me={ME_ADMIN} onSignOut={() => undefined} />);
  const summary = document.querySelector("summary")!;
  expect(summary.getAttribute("aria-label")).toBeNull();
  expect(summary.textContent).toContain("Administrator");
  expect(screen.getByText("Administrator")).toBeTruthy();
  expect(screen.getByText("admin@example.test")).toBeTruthy();
});

test("switching the language re-renders in Greek, marks the page Greek and is remembered", () => {
  render(<UserMenu me={ME_ADMIN} onSignOut={() => undefined} />);
  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "el" } });
  expect(screen.getByLabelText("Γλώσσα")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Αποσύνδεση" })).toBeTruthy();
  expect(localStorage.getItem("portal.lang")).toBe("el");
  expect(document.documentElement.lang).toBe("el");
});

test("switching the theme sets it on the page and remembers it", () => {
  render(<UserMenu me={ME_ADMIN} onSignOut={() => undefined} />);
  const theme = screen.getByLabelText("Theme") as HTMLSelectElement;
  expect(theme.value).toBe("system");
  fireEvent.change(theme, { target: { value: "dark" } });
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem("portal.theme")).toBe("dark");
});

test("an unknown stored theme shows as the system's", () => {
  localStorage.setItem("portal.theme", "purple");
  render(<UserMenu me={ME_ADMIN} onSignOut={() => undefined} />);
  expect((screen.getByLabelText("Theme") as HTMLSelectElement).value).toBe("system");
});

test("sign out calls back", () => {
  const onSignOut = vi.fn();
  render(<UserMenu me={ME_ADMIN} onSignOut={onSignOut} />);
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(onSignOut).toHaveBeenCalledOnce();
});
