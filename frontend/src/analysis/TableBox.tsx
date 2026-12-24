import type { ReactNode } from "react";

/** The scrolling box around a table: a wide table scrolls in here instead of pushing the page
 * sideways. A `tall` one also scrolls down in here, so its header stays in view. The box takes
 * the focus, so the arrow keys scroll it. */
export function TableBox({ label, tall, children }: { label: string; tall?: boolean; children: ReactNode }) {
  return <div role="group" aria-label={label} tabIndex={0} className={tall ? "table-box tall" : "table-box"}>{children}</div>;
}
