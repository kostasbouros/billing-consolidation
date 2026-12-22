import { cleanup, fireEvent, render } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { useRowKeys } from "./keys";

afterEach(cleanup);

function Rows({ onOpen }: { onOpen: (i: number) => void }) {
  const [sel, setSel] = useState(0);
  useRowKeys(3, sel, setSel, onOpen);
  return <><output>{sel}</output><input aria-label="filter" /></>;
}

test("j and k move the selected row within the list, Enter opens it", () => {
  const onOpen = vi.fn();
  const { container } = render(<Rows onOpen={onOpen} />);
  const out = () => container.querySelector("output")!.textContent;
  for (const key of ["j", "j", "j", "k"]) fireEvent.keyDown(document.body, { key });
  expect(out()).toBe("1");
  fireEvent.keyDown(document.body, { key: "k" });
  fireEvent.keyDown(document.body, { key: "k" });
  expect(out()).toBe("0");
  fireEvent.keyDown(document.body, { key: "Enter" });
  expect(onOpen).toHaveBeenCalledWith(0);
});

test("typing j in a text box does not move the row", () => {
  const { container, getByLabelText } = render(<Rows onOpen={() => {}} />);
  fireEvent.keyDown(getByLabelText("filter"), { key: "j" });
  fireEvent.keyDown(document.body, { key: "j", ctrlKey: true });
  expect(container.querySelector("output")!.textContent).toBe("0");
});
