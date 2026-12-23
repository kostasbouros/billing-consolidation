import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { sourceTexts } from "../i18n/texts";
import { fakeApi } from "../testing/fakeApi";
import { Translations } from "./Translations";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LANGS = "GET /api/v1/ui-languages";
const RO = "/api/v1/ui-languages/ro";
const ALL = sourceTexts("ro");
const ai = (key: string, over: Record<string, unknown> = {}) => {
  const { en } = ALL.find((s) => s.key === key)!;
  return { key, text: `ro:${en}`, question: null, source: "ai", english: en, ...over };
};
const everything = () => ALL.map((s) => ai(s.key));
const state = (texts: unknown[], over: Record<string, unknown> = {}) =>
  ({ status: 200, body: { enabled: false, translating: false, error: null, texts, ...over } });

async function open(texts: unknown[], over: Record<string, unknown> = {}, aiEnabled = true, lang = "ro") {
  const api = fakeApi({
    [LANGS]: { status: 200, body: { ai_enabled: aiEnabled, languages: [
      { code: "el", built_in: true, enabled: true }, { code: "en", built_in: true, enabled: true },
      { code: "ro", built_in: false, enabled: false },
    ] } },
    [`GET /api/v1/ui-languages/${lang}`]: state(texts, over),
    [`PUT /api/v1/ui-languages/${lang}/texts`]: { status: 204 },
    [`PATCH ${RO}`]: { status: 204 },
    [`POST ${RO}/translate`]: { status: 202, body: { job_id: 1 } },
  });
  render(<Translations pollMs={5} />);
  fireEvent.change(await screen.findByLabelText("Language"), { target: { value: lang } });
  await screen.findByRole("heading", { name: "All texts" });
  return api;
}
const sent = (api: ReturnType<typeof fakeApi>, method: string) => api.calls.filter((c) => c.method === method);

test("one press sends every missing text, then the page follows the work to the end", async () => {
  const api = await open([]);
  expect(screen.getByText(`${ALL.length} texts to translate`)).toBeTruthy();
  api.replies[`GET ${RO}`] = state([], { translating: true });
  fireEvent.click(screen.getByRole("button", { name: "Translate with AI" }));
  expect(await screen.findByText(/^Translating…/)).toBeTruthy();
  const body = sent(api, "POST")[0]!.body as { texts: { key: string; en: string; el: string }[] };
  expect(body.texts.length).toBe(ALL.length);
  expect(body.texts).toContainEqual({ key: "common.save", en: "Save", el: "Αποθήκευση" });
  api.replies[`GET ${RO}`] = state(everything());
  expect(await screen.findByText("There is nothing left for the AI to translate.")).toBeTruthy();
  expect(screen.getByText(`${ALL.length} of ${ALL.length} texts done`)).toBeTruthy();
  expect((screen.getByRole("button", { name: "Translate with AI" }) as HTMLButtonElement).disabled).toBe(true);
});

test("after a release only new and changed texts are sent again; a person's text asks for a look", async () => {
  const texts = everything().filter((x) => x.key !== "common.cancel")
    .map((x) => x.key === "common.save" ? { ...x, english: "Keep" }
      : x.key === "auth.email" ? { ...x, text: "Adresa", source: "person", english: "Mail" } : x);
  const api = await open(texts);
  expect(screen.getByRole("heading", { name: "2. Needs your help (1)" })).toBeTruthy();
  expect(screen.getByText("The English text has changed. Check that yours still fits, then save it.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Translate with AI" }));
  await waitFor(() => expect(sent(api, "POST").length).toBe(1));
  const body = sent(api, "POST")[0]!.body as { texts: { key: string }[] };
  expect(body.texts.map((x) => x.key).sort()).toEqual(["common.cancel", "common.save"]);
});

test("the AI's question is answered by typing the text", async () => {
  const question = "Is this a button or a title?";
  const api = await open(everything().map((x) => x.key === "common.save" ? { ...x, text: null, question } : x));
  const help = screen.getByRole("region", { name: "2. Needs your help (1)" });
  expect(within(help).getByText(question)).toBeTruthy();
  fireEvent.change(within(help).getByLabelText("Your text for: Save"), { target: { value: " Salvează " } });
  fireEvent.click(within(help).getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Nothing needs your help.")).toBeTruthy();
  expect(sent(api, "PUT")[0]!.body).toEqual({ key: "common.save", english: "Save", text: "Salvează" });
});

test("a text that loses its placeholder is not sent, and the message names it", async () => {
  const api = await open(everything());
  fireEvent.change(screen.getByLabelText("Search"), { target: { value: "Send {{count}} files" } });
  fireEvent.click(screen.getAllByRole("button", { name: "Change: Send {{count}} files" })[0]!);
  expect(screen.getByText(/Keep \{\{count\}\} exactly as it is/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Your text for: Send {{count}} files"), { target: { value: "Trimite" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Your text must have {{count}}");
  expect(sent(api, "PUT")).toEqual([]);
});

test("the language is shown to everyone with one tick, once something is translated", async () => {
  const api = await open([]);
  const box = () => screen.getByLabelText("Show this language to everyone") as HTMLInputElement;
  expect(box().disabled).toBe(true);
  cleanup();
  const again = await open(everything());
  expect(screen.getByText("Nobody sees this language yet.")).toBeTruthy();
  fireEvent.click(box());
  expect(await screen.findByText(/People can choose it in the menu/)).toBeTruthy();
  expect(sent(again, "PATCH")[0]!.body).toEqual({ enabled: true });
  expect(sent(api, "PATCH")).toEqual([]);
});

test("Greek wording is corrected and put back, with no AI steps", async () => {
  const api = await open([], {}, true, "el");
  expect(screen.queryByRole("button", { name: "Translate with AI" })).toBeNull();
  const search = () => fireEvent.change(screen.getByLabelText("Search"), { target: { value: "Αποθήκευση" } });
  search();
  fireEvent.click(screen.getByRole("button", { name: "Change: Save" }));
  expect(screen.queryByRole("button", { name: "Use original" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Your text for: Save"), { target: { value: "Φύλαξη" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("(Corrected)")).toBeTruthy();
  expect(screen.getByText("Φύλαξη")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Change: Save" }));
  fireEvent.click(screen.getByRole("button", { name: "Use original" }));
  await waitFor(() => expect(screen.queryByText("(Corrected)")).toBeNull());
  expect(sent(api, "PUT").map((c) => (c.body as { text: string | null }).text)).toEqual(["Φύλαξη", null]);
});

test("without AI the page says so and the missing texts can be typed", async () => {
  await open([ai("common.save")], {}, false);
  expect(screen.getByText(/Automatic translation is off on this server/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Translate with AI" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Search"), { target: { value: "Cancel" } });
  fireEvent.click(screen.getByLabelText("Only texts without a translation"));
  expect(screen.getByRole("button", { name: "Change: Cancel" })).toBeTruthy();
});

test("a stopped translation says why and can be started again", async () => {
  await open([ai("common.save")], { error: "no Anthropic API key is set (ANTHROPIC_API_KEY)" });
  expect((await screen.findByRole("alert")).textContent).toContain("Reason: no Anthropic API key is set");
  expect((screen.getByRole("button", { name: "Translate with AI" }) as HTMLButtonElement).disabled).toBe(false);
});
