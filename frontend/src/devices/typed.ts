import { fold, hasId } from "../analysis/table";
import type { Device } from "./pages";

/** A typed filter is kept in the address with this in front ("company=~pkea") and matches part of
 * the value. A value without it comes from a link (a dashboard card, a customer) and is matched
 * whole by the API, so the list shows exactly the count that was clicked. */
const PART = "~";

const READ: Record<string, (d: Device) => string> = {
  customer: (d) => d.customer_key,
  company: (d) => d.td_company ?? "",
  product: (d) => d.product_info ?? "",
  service: (d) => d.td_services.join("\n"),
};

/** The "Set by hand" filter: "any", "none", "product:WITH U CAR" or "status:other". */
function hasMark(d: Device, want: string): boolean {
  if (want === "any" || want === "none") return (d.mark !== null) === (want === "any");
  return want === `product:${d.mark?.product}` || want === `status:${d.mark?.status}`;
}

export function typedValue(text: string): string {
  return text.trim() ? PART + text.trim() : "";
}

/** The words of a filter, and whether they must match the whole value. */
export function typedText(value: string): { text: string; exact: boolean } {
  return value.startsWith(PART) ? { text: value.slice(PART.length), exact: false } : { text: value, exact: value !== "" };
}

/** The filters the API applies, and a test for the typed ones, which run on the loaded rows:
 * ignoring case and accents, like the text filter of the other lists. */
export function splitFilters(filters: Record<string, string>): { api: Record<string, string>; keep: ((d: Device) => boolean) | null } {
  const api: Record<string, string> = {};
  const typed: [(d: Device) => string, string][] = [];
  for (const [key, value] of Object.entries(filters)) {
    const read = READ[key];
    if (read && value.startsWith(PART)) typed.push([read, fold(value.slice(PART.length))]);
    else if (key !== "mark" && key !== "device") api[key] = value;
  }
  const { mark, device } = filters;
  const id = device && typedText(device).text;
  return {
    api,
    keep: typed.length || mark || id
      ? (d) => (!id || hasId(d.device_key, id)) && typed.every(([read, want]) => fold(read(d)).includes(want)) && (!mark || hasMark(d, mark))
      : null,
  };
}
