import type { TFunction } from "i18next";
import type { Issue } from "./useBatch";

const SAID = ["unknown_source", "customer_invoices", "snapshot_missing"];

/** Why a file was not read, in the reader's language. Other issues keep the server's words. */
export function issueText({ code, message }: Pick<Issue, "code" | "message">, t: TFunction): string {
  if (SAID.includes(code)) return t(`imports.issue.${code}`);
  const names = code === "missing_columns" ? message.split("missing column(s)")[1]?.match(/[^']+(?='(,|$))/g) : null;
  return names ? t("imports.issue.missing_columns", { names: names.join(", ") }) : message;
}
