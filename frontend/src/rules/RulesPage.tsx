import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { valueName } from "../dashboards/widgets/common";
import { formatNumber, formatPeriod } from "../i18n/format";
import type { Language } from "../i18n";
import { useLeaveGuard } from "../leaveGuard";
import { useRoute } from "../route";
import { choices, type PeriodChoice } from "../frame/runs";
import { CategoryList, type Category } from "./CategoryList";
import { useCategories } from "./categories";
import { RuleEditor, blankRule, type Rule } from "./RuleEditor";
import { MAX_SERIALS, serialsOf } from "./serials";

type Me = components["schemas"]["Me"];
type Version = components["schemas"]["VersionOut"];
type Preview = components["schemas"]["RulesPreviewOut"];
/** What is previewed and saved together. */
type Draft = { categories: Category[]; rules: Rule[] };

let lastId = 0;
/** A React key for a rule of the draft: a rule has no id, and its place changes when one goes. */
const newId = () => ++lastId;

/** The headline numbers a preview compares (period_kpi names). */
const KPIS = ["td_only", "matched", "name_matched", "routes", "templates", "standby", "once", "own_category", "ax_only", "match_pct"] as const;
const SHOWN_DEVICES = 200;

/** The rule list; with rules:edit, a draft to change, preview against a published month, and
 * save as a new version. Save stays off until the draft as it is now has been previewed. */
export function RulesPage({ me }: { me: Me }) {
  const { t, i18n } = useTranslation();
  const [route] = useRoute();
  const known = useCategories();
  const edits = me.permissions.includes("rules:edit");
  const [versions, setVersions] = useState<Version[]>([]);
  const [shown, setShown] = useState<number | null>(null);
  const [latest, setLatest] = useState<number | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [ids, setIds] = useState<number[]>([]); // one for each rule of the draft
  const [savedAs, setSavedAs] = useState(""); // the rules as loaded, to tell a changed draft
  const [period, setPeriod] = useState(route.period ?? "");
  const [preview, setPreview] = useState<{ of: string; result: Preview } | null>(null);
  const [note, setNote] = useState("");
  const [months, setMonths] = useState<PeriodChoice[]>([]);
  const [message, setMessage] = useState<{ error: boolean; text: string } | null>(null);

  async function load(version?: number) {
    const { data } = await api.GET("/api/v1/rules", { params: { query: { version } } });
    if (!data) { setMessage({ error: true, text: t("analysis.error") }); return; }
    const loaded: Draft = { categories: data.categories, rules: data.rules };
    setDraft(loaded);
    setIds(loaded.rules.map(newId));
    setSavedAs(JSON.stringify(loaded));
    setShown(data.version);
    if (version === undefined) setLatest(data.version);
    setPreview(null);
  }
  async function loadVersions() {
    const { data } = await api.GET("/api/v1/rules/versions");
    if (data) setVersions(data);
  }
  useEffect(() => { void load(); void loadVersions(); }, []); // once, on open

  // Whose values the conditions suggest; without them a value is only typed.
  useEffect(() => {
    if (!edits) return;
    api.GET("/api/v1/runs", { params: { query: { limit: 200 } } })
      .then(({ data }) => setMonths(data ? choices(data.items, false) : []), () => undefined);
  }, [edits]);
  const run = months.find((m) => m.period === period)?.runId;

  const editable = edits && shown !== null && shown === latest;
  const snapshot = JSON.stringify(draft);
  const dirty = editable && snapshot !== savedAs;
  useLeaveGuard(dirty, t("rules.leaveAsk"));
  const previewed = preview?.of === snapshot;
  const setRules = (change: (rules: Rule[]) => Rule[]) => setDraft((d) => d && { ...d, rules: change(d.rules) });

  async function runPreview() {
    if (!draft) return;
    setMessage(null);
    const { data, error, response } = await api.POST("/api/v1/rules/preview", { body: { period, ...draft } });
    if (data) { setPreview({ of: snapshot, result: data }); return; }
    setMessage({ error: true, text: response.status === 409 ? t("rules.noPublishedRun") : problemTitle(error) ?? t("analysis.error") });
  }

  async function save() {
    if (!draft || latest === null) return;
    const { data, error, response } = await api.POST("/api/v1/rules", { body: { base_version: latest, note, ...draft } });
    if (!data) {
      setMessage({ error: true, text: response.status === 409 ? t("rules.stale") : problemTitle(error) ?? t("analysis.error") });
      return;
    }
    setMessage({ error: false, text: t("rules.saved", { version: data.version }) });
    setNote("");
    known.reload(); // new names, for every other screen
    await load();
    await loadVersions();
  }

  if (draft === null) return <p className={message ? "error" : "muted"}>{message?.text ?? t("common.loading")}</p>;
  // The names of the draft; one dropped from it keeps its saved name.
  const ownName = (key: string) => {
    const c = draft.categories.find((d) => d.key === key);
    return (c && (i18n.language === "el" ? c.name_el : c.name_en)) || known.name(key);
  };
  const counts: Record<string, number> = {};
  for (const r of draft.rules) if (r.own_category) counts[r.own_category] = (counts[r.own_category] ?? 0) + 1;
  return (
    <section aria-label={t("rules.title")}>
      <div className="toolbar">
        <label>
          {t("rules.version")}{" "}
          <select value={shown ?? ""} onChange={(e) => {
            if (dirty && !window.confirm(t("rules.leaveAsk"))) return;
            void load(Number(e.target.value) === latest ? undefined : Number(e.target.value));
          }}>
            {versions.map((v) => (
              <option key={v.version} value={v.version}>{v.version}{v.note ? ` · ${v.note}` : ""}</option>
            ))}
          </select>
        </label>
        {!editable && edits && <span className="muted">{t("rules.oldVersion")}</span>}
      </div>
      {message && <p className={message.error ? "error" : "muted"} role={message.error ? "alert" : "status"}>{message.text}</p>}
      <CategoryList categories={draft.categories} ruleCounts={counts}
        onChange={editable ? (categories) => setDraft((d) => d && { ...d, categories }) : undefined} />
      <h2>{t("rules.title")}</h2>
      <TableBox label={t("rules.title")}><table className="grid">
        <caption className="sr-only">{t("rules.title")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("rules.category")}</th>
            <th scope="col">{t("rules.conditions")}</th>
            {editable ? <th scope="col">{t("rules.when")}</th> : (
              <>
                <th scope="col">{t("rules.from")}</th>
                <th scope="col">{t("rules.to")}</th>
                <th scope="col">{t("rules.note")}</th>
              </>
            )}
            {editable && <th scope="col"><span className="sr-only">{t("rules.remove")}</span></th>}
          </tr>
        </thead>
        <tbody>
          {draft.rules.map((r, i) => (editable ? (
            <RuleEditor key={ids[i]} rule={r} n={i + 1} categories={draft.categories} run={run}
              onChange={(next) => setRules((rules) => rules.map((old, j) => (j === i ? next : old)))}
              onRemove={() => {
                setRules((rules) => rules.filter((_, j) => j !== i));
                setIds((all) => all.filter((_, j) => j !== i));
              }} />
          ) : (
            <tr key={i}>
              <td>{r.own_category ? `${ownName(r.own_category)} · ${t(`rules.applies.${r.applies_to}`)}` : t(`rules.categories.${r.category}`)}</td>
              <td>
                {r.conditions.map((c, j) => (
                  <div key={j}>{t(`rules.fields.${c.field}`)} {t(`rules.ops.${c.op}`)} {c.op === "one_of" ? <SerialList value={c.value} /> : <code>{c.value}</code>}</div>
                ))}
              </td>
              <td>{r.valid_from ? formatPeriod(r.valid_from, i18n.language as Language) : ""}</td>
              <td>{r.valid_to ? formatPeriod(r.valid_to, i18n.language as Language) : ""}</td>
              <td>{r.note ?? ""}</td>
            </tr>
          )))}
        </tbody>
      </table></TableBox>
      {editable && (
        <>
          <div className="toolbar">
            <button type="button" className="secondary" onClick={() => {
              setRules((rules) => [...rules, blankRule()]);
              setIds((all) => [...all, newId()]);
            }}>{t("rules.add")}</button>
            <label>
              {t("rules.previewMonth")}{" "}
              <input type="month" value={period} onChange={(e) => setPeriod(e.target.value)} />
            </label>
            <button type="button" className="secondary" disabled={!period} onClick={() => void runPreview()}>{t("rules.preview")}</button>
          </div>
          {preview && <PreviewResult result={preview.result} stale={!previewed} ownName={ownName} />}
          <div className="toolbar">
            <label>
              {t("rules.saveNote")}{" "}
              <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} />
            </label>
            <button type="button" disabled={!previewed || !note.trim()} onClick={() => void save()}>
              {t("rules.save")}
            </button>
            {dirty && <strong className="unsaved" role="status">{t("rules.unsaved")}</strong>}
            {!previewed && <span className="muted">{t("rules.previewFirst")}</span>}
          </div>
        </>
      )}
    </section>
  );
}

/** A list of serials, folded behind how many it holds. */
function SerialList({ value }: { value: string }) {
  const { t } = useTranslation();
  const serials = serialsOf(value);
  return (
    <details>
      <summary>{t("rules.serials", { n: serials.length, max: MAX_SERIALS })}</summary>
      <code>{serials.join(", ")}</code>
    </details>
  );
}

function problemTitle(error: unknown): string | null {
  return typeof error === "object" && error !== null && "title" in error && typeof error.title === "string" ? error.title : null;
}

function PreviewResult({ result, stale, ownName }: { result: Preview; stale: boolean; ownName: (key: string) => string }) {
  const { t } = useTranslation();
  const num = (v: number | null | undefined) => (v === null || v === undefined ? "—" : formatNumber(v, Number.isInteger(v) ? 0 : 1));
  return (
    <section aria-label={t("rules.previewResult")}>
      <h2>{t("rules.previewResult")}</h2>
      {stale && <p className="muted">{t("rules.previewStale")}</p>}
      {result.moves.length === 0 ? <p>{t("rules.noMoves")}</p> : (
        <TableBox label={t("rules.moves")}><table className="grid" aria-label={t("rules.moves")}>
          <thead>
            <tr>
              <th scope="col">{t("rules.fromOutcome")}</th>
              <th scope="col">{t("rules.toOutcome")}</th>
              <th scope="col" className="num">{t("rules.devices")}</th>
            </tr>
          </thead>
          <tbody>
            {result.moves.map((m) => (
              <tr key={`${m.from_outcome}|${m.to_outcome}`}>
                <td>{outcome(t, m.from_outcome)}</td>
                <td>{outcome(t, m.to_outcome)}</td>
                <td className="num">{formatNumber(m.devices)}</td>
              </tr>
            ))}
          </tbody>
        </table></TableBox>
      )}
      <TableBox label={t("rules.headline")}><table className="grid" aria-label={t("rules.headline")}>
        <thead>
          <tr>
            <th scope="col">{t("rules.kpi")}</th>
            <th scope="col" className="num">{t("rules.before")}</th>
            <th scope="col" className="num">{t("rules.after")}</th>
          </tr>
        </thead>
        <tbody>
          {KPIS.map((k) => (
            <tr key={k}>
              <th scope="row">{t(`rules.kpis.${k}`)}</th>
              <td className="num">{num(result.kpis_before[k])}</td>
              <td className="num">{num(result.kpis_after[k])}</td>
            </tr>
          ))}
        </tbody>
      </table></TableBox>
      {result.categories.length > 0 && (
        <>
          <TableBox label={t("rules.own.devices")}><table className="grid" aria-label={t("rules.own.devices")}>
            <thead>
              <tr>
                <th scope="col">{t("rules.category")}</th>
                <th scope="col" className="num">{t("rules.before")}</th>
                <th scope="col" className="num">{t("rules.after")}</th>
              </tr>
            </thead>
            <tbody>
              {result.categories.map((c) => (
                <tr key={c.key}>
                  <th scope="row">{ownName(c.key)}</th>
                  <td className="num">{formatNumber(c.before)}</td>
                  <td className="num">{formatNumber(c.after)}</td>
                </tr>
              ))}
            </tbody>
          </table></TableBox>
          <p className="muted">{t("analysis.devices.categoryHint")}</p>
        </>
      )}
      {result.devices.length > 0 && (
        <details>
          <summary>{t("rules.movedDevices", { count: result.devices.length })}</summary>
          <ul>
            {result.devices.slice(0, SHOWN_DEVICES).map((d) => (
              <li key={d.device_key}>{d.device_key}: {outcome(t, d.from_outcome)} → {outcome(t, d.to_outcome)}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function outcome(t: ReturnType<typeof useTranslation>["t"], value: string): string {
  return value === "absent" ? t("rules.absent") : valueName(t, "outcome", value);
}
