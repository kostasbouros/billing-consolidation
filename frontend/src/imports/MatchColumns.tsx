import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { formatNumber } from "../i18n/format";
import { issueText } from "./issueText";
import type { Batch, Issue } from "./useBatch";

type Page = components["schemas"]["ColumnsOut"];
type Source = Page["source_type"];
type Field = Page["sources"][number]["fields"][number];
type Heading = Page["headings"][number];
type Choice = Record<string, string>; // field -> the file's heading

const suggested = (page: Page, source: Source): Choice =>
  Object.fromEntries(page.sources.find((s) => s.source_type === source)!.fields.flatMap((f) => (f.heading ? [[f.field, f.heading]] : [])));

/** Which of a file's columns holds what (ADR 0010). The portal fills in what it can; a person
 * completes and checks it, then the file is read with it and the match is remembered. */
export function MatchColumns({ batch, onSent, onCancel }: { batch: Batch; onSent: () => void; onCancel: () => void }) {
  const { t } = useTranslation();
  const [page, setPage] = useState<Page | null>(null);
  const [row, setRow] = useState<number | null>(null); // the heading row asked for; null: the server's
  const [source, setSource] = useState<Source>("unit_listing");
  const [chosen, setChosen] = useState<Choice>({});
  const [reportDate, setReportDate] = useState("");
  const [axEntity, setAxEntity] = useState("");
  const [why, setWhy] = useState<Issue | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const picked = useRef(false); // the person chose the kind of file; another row keeps it
  const title = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let live = true;
    const refused = (problem?: unknown) => live && setError(problemTitle(problem, t("common.unreachable")));
    setBusy(true);
    api.GET("/api/v1/imports/{batch_id}/columns", {
      params: { path: { batch_id: batch.id }, query: row === null ? {} : { header_row: row } },
    }).then(({ data, error: problem }) => {
      if (!live) return;
      setBusy(false);
      if (!data) return refused(problem);
      setError(null);
      setPage(data);
      setAxEntity(data.ax_entity ?? "");
      setSource((old) => {
        const next = picked.current ? old : data.source_type;
        setChosen(suggested(data, next));
        return next;
      });
    }, () => { if (live) setBusy(false); refused(); });
    return () => {
      live = false;
    };
  }, [batch.id, row, t]);

  // Why the file could not be read as it is.
  useEffect(() => {
    if (batch.status !== "needs_mapping") return;
    let live = true;
    api.GET("/api/v1/imports/{batch_id}/issues", { params: { path: { batch_id: batch.id }, query: { limit: 1 } } })
      .then(({ data }) => live && setWhy(data?.items[0] ?? null), () => undefined);
    return () => {
      live = false;
    };
  }, [batch.id, batch.status]);

  const shown = page !== null;
  useEffect(() => {
    if (shown) title.current?.focus();
  }, [shown]);

  const name = batch.original_filename;
  const heading = t("imports.match.title", { name });
  if (!page) {
    return (
      <section className="panel match">
        {error ? <p role="alert" className="error">{error}</p> : <p className="muted">{t("imports.match.reading", { name })}</p>}
        <div className="row"><button type="button" className="secondary" onClick={onCancel}>{t("common.cancel")}</button></div>
      </section>
    );
  }

  const { fields, either } = page.sources.find((s) => s.source_type === source)!;
  const paired = either.flat();
  const main = fields.filter((f) => f.required || paired.includes(f.field));
  const optional = fields.filter((f) => !main.includes(f));
  const asksDate = source === "unit_listing" && page.needs_report_date;
  const asksLine = source === "ax" && page.needs_ax_entity;
  const complete = fields.every((f) => !f.required || chosen[f.field]) && either.every((g) => g.some((f) => chosen[f]))
    && (!asksDate || reportDate) && (!asksLine || axEntity);
  const choose = (field: string, value: string) => setChosen((old) => ({
    ...Object.fromEntries(Object.entries(old).filter(([f]) => f !== field)), ...(value && { [field]: value }),
  }));

  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await api.POST("/api/v1/imports/{batch_id}/columns", {
        params: { path: { batch_id: batch.id } },
        body: {
          source_type: source, header_row: page!.header_row, columns: chosen,
          report_date: asksDate ? reportDate : null, ax_entity: asksLine ? axEntity : null,
        },
      });
      if (data) return onSent();
      setError(problemTitle(problem, t("common.unreachable")));
    } catch {
      setError(t("common.unreachable"));
    }
    setBusy(false);
  }

  const rowOf = (f: Field, needed: boolean) => (
    <MatchRow key={f.field} source={source} field={f} needed={needed} headings={page.headings} chosen={chosen}
      onChoose={(value) => choose(f.field, value)} />
  );
  const missing = optional.filter((f) => !chosen[f.field]).length;
  return (
    <form className="panel match" aria-label={heading} onSubmit={(e) => void send(e)}>
      <h2 ref={title} tabIndex={-1}>{heading}</h2>
      {why && <p>{issueText(why, t)}</p>}
      <p className="muted">{t("imports.match.help")}</p>
      <div className="row">
        <label>
          {t("imports.match.source")}
          <select value={source} onChange={(e) => {
            const next = e.target.value as Source;
            picked.current = true;
            setSource(next);
            setChosen(suggested(page, next));
          }}>
            {page.sources.map((s) => <option key={s.source_type} value={s.source_type}>{t(`imports.batch.source.${s.source_type}`)}</option>)}
          </select>
        </label>
        <label>
          {t("imports.match.headerRow")}
          <select value={page.header_row} disabled={busy} onChange={(e) => setRow(Number(e.target.value))}>
            {Array.from({ length: Math.max(page.header_rows, page.header_row) }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        {asksDate && (
          <label>
            {t("imports.match.reportDate")}
            <input type="datetime-local" required value={reportDate} onChange={(e) => setReportDate(e.target.value)} />
          </label>
        )}
        {asksLine && (
          <label>
            {t("imports.match.line")}
            <select required value={axEntity} onChange={(e) => setAxEntity(e.target.value)}>
              <option value="">{t("imports.match.choose")}</option>
              <option value="41">{t("imports.drop.ax41")}</option>
              <option value="49">{t("imports.drop.ax49")}</option>
            </select>
          </label>
        )}
      </div>
      <fieldset>
        <legend>{t("imports.match.required")}</legend>
        {main.filter((f) => f.required).map((f) => rowOf(f, true))}
        {either.map((group) => (
          <div key={group.join()} className="match-either">
            <p className="muted">{t("imports.match.either")}</p>
            {main.filter((f) => group.includes(f.field)).map((f) => rowOf(f, !group.some((g) => chosen[g])))}
          </div>
        ))}
      </fieldset>
      <details>
        <summary>{missing ? t("imports.match.optionalMissing", { count: missing }) : t("imports.match.optional")}</summary>
        {optional.map((f) => rowOf(f, false))}
      </details>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="row">
        <button type="submit" disabled={busy || !complete}>{t("imports.match.load")}</button>
        <button type="button" className="secondary" onClick={onCancel}>{t("common.cancel")}</button>
      </div>
    </form>
  );
}

function MatchRow({ source, field: f, needed, headings, chosen, onChoose }: {
  source: Source; field: Field; needed: boolean; headings: Heading[]; chosen: Choice; onChoose: (heading: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const value = chosen[f.field] ?? "";
  const heading = headings.find((h) => h.name === value);
  const warning = heading?.warnings[f.kind];
  const sure = !value ? (needed ? "needed" : "notInFile") : value === f.heading && f.sure ? f.sure : "yours";
  const label = `imports.match.field.${source}.${f.field}`;
  const taken = new Set(Object.values(chosen));
  const about = `match-${f.field}`;
  return (
    <div className="match-row">
      <label>
        <span>{i18n.exists(label) ? <>{t(label)} <small className="muted">{f.header}</small></> : f.header}</span>
        <select value={value} aria-describedby={about} onChange={(e) => onChoose(e.target.value)}>
          <option value="">{t(needed ? "imports.match.choose" : "imports.match.none")}</option>
          {headings.map((h) => (
            <option key={h.name} value={h.name} disabled={h.name !== value && taken.has(h.name)}>{h.name}</option>
          ))}
        </select>
      </label>
      <div id={about} className="match-about">
        <span className={`sure ${sure}`}>{t(`imports.match.sure.${sure}`)}</span>
        {heading && (
          <span className="muted">
            {t("imports.match.filled", { count: heading.filled, n: formatNumber(heading.filled) })}
            {heading.examples.length > 0 && <> · {t("imports.match.examples", { values: heading.examples.join(", ") })}</>}
          </span>
        )}
        {warning && <span className="match-warning">{t(`imports.match.warning.${warning}`)}</span>}
      </div>
    </div>
  );
}
