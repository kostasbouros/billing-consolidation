import { useCallback, useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { languageName } from "../i18n";
import { loadTexts } from "../i18n/load";
import { placeholders, samePlaceholders, sourceTexts, type SourceText } from "../i18n/texts";
import { problemTitle } from "./problem";

type Languages = components["schemas"]["LanguagesOut"];
type State = components["schemas"]["LanguageTexts"];
type Saved = components["schemas"]["SavedText"];
/** One text of the language: what it stands for, what is saved, and what the screen shows. */
type Row = SourceText & { saved: Saved | undefined; shown: string | null };

const PAGE = 50;

/** Administration > Translations (ADR 0008): add a language with the AI, or correct any wording. */
export function Translations({ pollMs = 3000 }: { pollMs?: number }) {
  const { t, i18n } = useTranslation();
  const [list, setList] = useState<Languages | null>(null);
  const [failed, setFailed] = useState(false);
  const [lang, setLang] = useState("");

  useEffect(() => {
    api.GET("/api/v1/ui-languages").then(
      ({ data }) => (data ? setList(data) : setFailed(true)),
      () => setFailed(true),
    );
  }, []);

  if (failed) return <p role="alert" className="error">{t("admin.translations.failed")}</p>;
  if (!list) return <p className="muted">{t("admin.translations.loading")}</p>;

  const name = (code: string) => {
    const own = languageName(code);
    const here = languageName(code, i18n.language);
    return own === here ? own : `${here} (${own})`;
  };
  const chosen = list.languages.find((l) => l.code === lang);
  return (
    <div className="translations">
      <h2>{t("admin.pages.translations")}</h2>
      <p className="muted">{t("admin.translations.intro")}</p>
      <div className="toolbar">
        <label>
          {t("admin.translations.language")}
          <select value={lang} onChange={(e) => setLang(e.target.value)}>
            <option value="" disabled>{t("admin.translations.choose")}</option>
            {list.languages.map((l) => ({ ...l, name: name(l.code) }))
              .sort((a, b) => Number(b.built_in) - Number(a.built_in) || a.name.localeCompare(b.name, i18n.language))
              .map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          </select>
        </label>
      </div>
      {chosen && <LanguagePage key={lang} lang={lang} builtIn={chosen.built_in} ai={list.ai_enabled} pollMs={pollMs} />}
    </div>
  );
}

function LanguagePage({ lang, builtIn, ai, pollMs }: { lang: string; builtIn: boolean; ai: boolean; pollMs: number }) {
  const { t } = useTranslation();
  const [state, setState] = useState<State | null>(null);
  const [failed, setFailed] = useState(false);
  const alive = useRef(true);

  const load = useCallback(async () => {
    const { data } = await api.GET("/api/v1/ui-languages/{lang}", { params: { path: { lang } } })
      .catch(() => ({ data: undefined }));
    if (!alive.current) return;
    if (data) setState(data);
    setFailed(!data);
  }, [lang]);

  useEffect(() => {
    alive.current = true;
    void load();
    return () => { alive.current = false; };
  }, [load]);

  // While the AI is at work, look again until it is done; also after a look that failed.
  useEffect(() => {
    if (!state?.translating) return;
    const timer = setInterval(() => void load(), pollMs);
    return () => clearInterval(timer);
  }, [state?.translating, load, pollMs]);

  const rows = useMemo(() => {
    const saved = new Map(state?.texts.map((s) => [s.key, s]));
    return sourceTexts(lang).map((s): Row => {
      const mine = saved.get(s.key);
      const original = lang === "el" ? s.el : lang === "en" ? s.en : null;
      return { ...s, saved: mine, shown: mine?.text ?? original };
    });
  }, [lang, state]);

  if (!state) {
    return failed ? <p role="alert" className="error">{t("admin.translations.failed")}</p>
      : <p className="muted">{t("admin.translations.loading")}</p>;
  }

  /** Saves one text (null: back to the original); the message to show if it was refused. */
  async function save(row: SourceText, text: string | null): Promise<string | null> {
    if (text !== null && !samePlaceholders(text, row.en)) {
      const names = placeholders(row.en).join(", ");
      return names ? t("admin.translations.lost", { names }) : t("admin.translations.noBraces");
    }
    try {
      const { response, error } = await api.PUT("/api/v1/ui-languages/{lang}/texts", {
        params: { path: { lang } }, body: { key: row.key, english: row.en, text },
      });
      if (!response.ok) return problemTitle(error, t("admin.translations.notSaved"));
    } catch {
      return t("common.unreachable");
    }
    if (!alive.current) return null;
    setState((now) => now && {
      ...now,
      texts: [
        ...now.texts.filter((s) => s.key !== row.key),
        ...(text === null ? [] : [{ key: row.key, english: row.en, text, question: null, source: "person" as const }]),
      ],
    });
    return null;
  }

  return (
    <>
      {builtIn ? <p className="muted">{t("admin.translations.builtIn")}</p>
        : <Steps lang={lang} ai={ai} state={state} rows={rows} load={load} save={save}
            onShow={(enabled) => setState({ ...state, enabled })} />}
      <AllTexts lang={lang} builtIn={builtIn} rows={rows} save={save} />
    </>
  );
}

type Save = (row: SourceText, text: string | null) => Promise<string | null>;

/** The AI has not done it yet, or did it from an English text that has changed since. */
const toTranslate = (r: Row) => !r.saved || (r.saved.source === "ai" && r.saved.english !== r.en);
const needsHelp = (r: Row) => !toTranslate(r) && (r.saved!.text === null || r.saved!.english !== r.en);

function Steps({ lang, ai, state, rows, load, save, onShow }: {
  lang: string; ai: boolean; state: State; rows: Row[]; load: () => Promise<void>; save: Save;
  onShow: (enabled: boolean) => void;
}) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showError, setShowError] = useState<string | null>(null);

  const left = rows.filter(toTranslate);
  const help = rows.filter(needsHelp);
  const done = rows.length - left.length - help.length;

  async function translate() {
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await api.POST("/api/v1/ui-languages/{lang}/translate", {
        params: { path: { lang } }, body: { texts: left.map(({ key, en, el }) => ({ key, en, el })) },
      });
      if (!data) setError(problemTitle(problem, t("admin.translations.notStarted")));
      await load();
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  async function show(enabled: boolean) {
    setShowError(null);
    try {
      const { response } = await api.PATCH("/api/v1/ui-languages/{lang}", {
        params: { path: { lang } }, body: { enabled },
      });
      if (!response.ok) return setShowError(t("admin.translations.showNotSaved"));
      onShow(enabled);
      void loadTexts(); // so it can be tried at once from the menu
    } catch {
      setShowError(t("common.unreachable"));
    }
  }

  return (
    <>
      <section className="panel" aria-labelledby="tr-translate">
        <h3 id="tr-translate">{t("admin.translations.translateTitle")}</h3>
        <p className="tr-progress">
          <progress max={rows.length} value={done} aria-label={t("admin.translations.translateTitle")} />{" "}
          {t("admin.translations.progress", { done, total: rows.length })}
        </p>
        {!ai ? <p>{t("admin.translations.off")}</p> : (
          <>
            <div className="row">
              <button type="button" disabled={busy || state.translating || left.length === 0} onClick={() => void translate()}>
                {t("admin.translations.translate")}
              </button>
              <span role="status">
                {state.translating ? t("admin.translations.working")
                  : left.length > 0 ? t("admin.translations.left", { count: left.length })
                  : t("admin.translations.allDone")}
              </span>
            </div>
            <p className="muted">{t("admin.translations.sent")}</p>
          </>
        )}
        {ai && state.error && left.length > 0 && (
          <p role="alert" className="error">{t("admin.translations.stopped", { error: state.error })}</p>
        )}
        {error && <p role="alert" className="error">{error}</p>}
      </section>

      <section className="panel" aria-labelledby="tr-help">
        <h3 id="tr-help">{t("admin.translations.helpTitle")}{help.length > 0 && ` (${help.length})`}</h3>
        <p className="muted">{help.length > 0 ? t("admin.translations.helpWhy") : t("admin.translations.helpNone")}</p>
        {help.map((row) => (
          <Editor key={row.key} lang={lang} row={row} save={save}
            why={row.saved!.text !== null ? t("admin.translations.helpChanged")
              : row.saved!.question ?? t("admin.translations.helpUnsure")} />
        ))}
      </section>

      <section className="panel" aria-labelledby="tr-show">
        <h3 id="tr-show">{t("admin.translations.showTitle")}</h3>
        <label className="check">
          <input type="checkbox" checked={state.enabled} disabled={!state.enabled && done === 0}
            onChange={(e) => void show(e.target.checked)} />
          {t("admin.translations.show")}
        </label>
        <p className="muted" role="status">{state.enabled ? t("admin.translations.shown") : t("admin.translations.hidden")}</p>
        {showError && <p role="alert" className="error">{showError}</p>}
      </section>
    </>
  );
}

function AllTexts({ lang, builtIn, rows, save }: { lang: string; builtIn: boolean; rows: Row[]; save: Save }) {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [savedKey, setSavedKey] = useState<string | null>(null);

  const wanted = search.trim().toLocaleLowerCase(lang);
  const found = rows.filter((r) =>
    // The text being written stays in view when it stops being a missing one.
    (!onlyMissing || r.shown === null || r.key === savedKey) &&
    (wanted === "" || [r.en, r.el, r.shown ?? ""].some((x) => x.toLocaleLowerCase(lang).includes(wanted))));

  async function saveRow(row: SourceText, text: string | null) {
    const refused = await save(row, text);
    if (refused === null) {
      setOpen(null);
      setSavedKey(row.key);
    }
    return refused;
  }

  return (
    <section aria-labelledby="tr-all">
      <h3 id="tr-all">{t("admin.translations.allTitle")}</h3>
      <div className="toolbar">
        <label>
          {t("admin.translations.search")}
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        {!builtIn && (
          <label className="check">
            <input type="checkbox" checked={onlyMissing} onChange={(e) => setOnlyMissing(e.target.checked)} />
            {t("admin.translations.onlyMissing")}
          </label>
        )}
      </div>
      <p role="status" className={savedKey ? undefined : "muted"}>
        {savedKey ? t("admin.translations.live")
          : found.length > PAGE ? t("admin.translations.first", { shown: PAGE, total: found.length })
          : found.length === 0 ? t("admin.translations.noneFound") : ""}
      </p>
      {found.length > 0 && (
        <div className="table-box">
          <table className="grid">
            <thead>
              <tr>
                <th scope="col">{t("admin.translations.english")}</th>
                <th scope="col">{t("admin.translations.yours")}</th>
                <th scope="col"><span className="sr-only">{t("admin.translations.change")}</span></th>
              </tr>
            </thead>
            <tbody>
              {found.slice(0, PAGE).map((r) => open === r.key ? (
                <tr key={r.key}>
                  <td colSpan={3}>
                    <Editor lang={lang} row={r} save={saveRow} onClose={() => setOpen(null)} original={builtIn && !!r.saved} />
                  </td>
                </tr>
              ) : (
                <tr key={r.key}>
                  <td lang="en">{r.en}</td>
                  <td>
                    {r.shown === null ? <span className="muted">{t("admin.translations.none")}</span> : <span lang={lang}>{r.shown}</span>}
                    {builtIn && r.saved && <span className="muted"> ({t("admin.translations.corrected")})</span>}
                  </td>
                  <td className="actions">
                    <button type="button" className="secondary" aria-label={t("admin.translations.changeOf", { text: r.en })}
                      onClick={() => { setOpen(r.key); setSavedKey(null); }}>
                      {t("admin.translations.change")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** One text to write: the English and Greek it stands for, why it is asked for, and a box. */
function Editor({ lang, row, save, why, onClose, original = false }: {
  lang: string; row: Row; save: Save; why?: string; onClose?: () => void;
  /** Offer to go back to the built-in text. */
  original?: boolean;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState(row.shown ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const id = useId();
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  async function send(value: string | null) {
    setBusy(true);
    setError(null);
    const refused = await save(row, value);
    if (!alive.current) return;
    setError(refused);
    setBusy(false);
  }
  const names = placeholders(row.en).join(", ");

  return (
    <form className="tr-editor" onSubmit={(e: FormEvent) => { e.preventDefault(); void send(text.trim()); }}>
      <p><strong lang="en">{row.en}</strong></p>
      {why && <p id={`${id}-why`}>{why}</p>}
      <p className="muted">
        {t("admin.translations.greekIs", { text: row.el })}
        {row.numbers && <> {t("admin.translations.numbers", { numbers: row.numbers })}</>}
        {names && <> {t("admin.translations.keep", { names })}</>}
      </p>
      <textarea lang={lang} rows={row.en.length > 80 ? 3 : 1} required maxLength={2000} value={text} autoFocus={onClose !== undefined}
        aria-label={t("admin.translations.yourText", { text: row.en })} aria-describedby={why ? `${id}-why` : undefined}
        onChange={(e) => setText(e.target.value)} />
      <div className="row">
        <button type="submit" disabled={busy || text.trim() === ""}>{t("common.save")}</button>
        {original && <button type="button" className="secondary" disabled={busy} onClick={() => void send(null)}>{t("admin.translations.useOriginal")}</button>}
        {onClose && <button type="button" className="secondary" onClick={onClose}>{t("common.cancel")}</button>}
      </div>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  );
}
