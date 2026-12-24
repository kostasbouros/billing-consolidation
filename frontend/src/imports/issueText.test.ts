import { expect, test } from "vitest";
import { initI18n } from "../i18n";
import { issueText } from "./issueText";

const issue = (lang: string, code: string, message: string) => issueText({ code, message }, initI18n(lang).t);

test("why a file was not read is said in the reader's language", () => {
  expect(issue("el", "customer_invoices", "x")).toContain("λίστα τιμολογίων πελατών");
  expect(issue("el", "unknown_source", "x")).toContain("αντιστοιχίστε τις στήλες");
});

test("missing columns are named", () => {
  expect(issue("el", "missing_columns", "u.xlsx, sheet 'S', header row 4: missing column(s) 'Identifier', 'Status'"))
    .toBe("Δεν βρέθηκαν στο αρχείο: Identifier, Status");
});

test("any other issue keeps the server's words", () => {
  expect(issue("el", "period_mismatch", "the server's words")).toBe("the server's words");
});
