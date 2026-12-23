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

type Me = components["schemas"]["Me"];
type Rule = components["schemas"]["RuleIo"];
type Version = components["schemas"]["VersionOut"];
type Preview = components["schemas"]["RulesPreviewOut"];

export const CATEGORIES = ["disregard", "routes", "template", "standby", "once"] as const;
/** The headline numbers a preview compares (period_kpi names). */
const KPIS = ["td_only", "matched", "name_matched", "routes", "templates", "standby", "once", "ax_only", "match_pct"] as const;
const SHOWN_DEVICES = 200;

const blank = (): Rule => ({ category: "routes", pattern: "", valid_from: null, valid_to: null, note: null });

/** The rule list; with rules:edit, a draft to change, preview against a published month, and
 * save as a new version. Save stays off until the draft as it is now has been previewed. */
export function RulesPage({ me }: { me: Me }) {
  const { t, i18n } = useTranslation();
  const [route] = useRoute();
  const edits = me.permissions.includes("rules:edit");
  const [versions, setVersions] = useState<Version[]>([]);
  const [shown, setShown] = useState<number | null>(null);
  const [latest, setLatest] = useState<number | null>(null);
  const [draft, setDraft] = useState<Rule[] | null>(null);
  const [savedAs, setSavedAs] = useState(""); // the rules as loaded, to tell a changed draft
  const [period, setPeriod] = useState(route.period ?? "");
  const [preview, setPreview] = useState<{ of: string; result: Preview } | null>(null);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState<{ error: boolean; text: string } | null>(null);

  async function load(version?: number) {
    const { data } = await api.GET("/api/v1/rules", { params: { query: { version } } });
    if (!data) { setMessage({ error: true, text: t("analysis.error") }); return; }
    setDraft(data.rules);
    setSavedAs(JSON.stringify(data.rules));
    setShown(data.version);
    if (version === undefined) setLatest(data.version);
    setPreview(null);
  }
  async function loadVersions() {
    const { data } = await api.GET("/api/v1/rules/versions");
    if (data) setVersions(data);
  }
  useEffect(() => { void load(); void loadVersions(); }, []); // once, on open

  const editable = edits && shown !== null && shown === latest;
  const snapshot = JSON.stringify(draft);
  const dirty = editable && snapshot !== savedAs;
  useLeaveGuard(dirty, t("rules.leaveAsk"));
  const previewed = preview?.of === snapshot;
  const update = (i: number, change: Partial<Rule>) =>
    setDraft((d) => d && d.map((r, j) => (j === i ? { ...r, ...change } : r)));

  async function runPreview() {
    if (!draft) return;
    setMessage(null);
    const { data, error, response } = await api.POST("/api/v1/rules/preview", { body: { period, rules: draft } });
    if (data) { setPreview({ of: snapshot, result: data }); return; }
    setMessage({ error: true, text: response.status === 409 ? t("rules.noPublishedRun") : problemTitle(error) ?? t("analysis.error") });
  }

  async function save() {
    if (!draft || latest === null) return;
    const { data, error, response } = await api.POST("/api/v1/rules", { body: { base_version: latest, note, rules: draft } });
    if (!data) {
      setMessage({ error: true, text: response.status === 409 ? t("rules.stale") : problemTitle(error) ?? t("analysis.error") });
      return;
    }
    setMessage({ error: false, text: t("rules.saved", { version: data.version }) });
    setNote("");
    await load();
    await loadVersions();
  }

  if (draft === null) return <p className={message ? "error" : "muted"}>{message?.text ?? t("common.loading")}</p>;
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
      <TableBox label={t("rules.title")}><table className="grid">
        <caption className="sr-only">{t("rules.title")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("rules.category")}</th>
            <th scope="col">{t("rules.pattern")}</th>
            <th scope="col">{t("rules.from")}</th>
            <th scope="col">{t("rules.to")}</th>
            <th scope="col">{t("rules.note")}</th>
            {editable && <th scope="col"><span className="sr-only">{t("rules.remove")}</span></th>}
          </tr>
        </thead>
        <tbody>
          {draft.map((r, i) => (
            <tr key={i}>
              {editable ? (
                <>
                  <td>
                    <select aria-label={t("rules.categoryOf", { n: i + 1 })} value={r.category}
                      onChange={(e) => update(i, { category: e.target.value as Rule["category"] })}>
                      {CATEGORIES.map((c) => <option key={c} value={c}>{t(`rules.categories.${c}`)}</option>)}
                    </select>
                  </td>
                  <td><input aria-label={t("rules.patternOf", { n: i + 1 })} value={r.pattern} required
                    onChange={(e) => update(i, { pattern: e.target.value })} /></td>
                  <td><input type="month" aria-label={t("rules.fromOf", { n: i + 1 })} value={r.valid_from ?? ""}
                    onChange={(e) => update(i, { valid_from: e.target.value || null })} /></td>
                  <td><input type="month" aria-label={t("rules.toOf", { n: i + 1 })} value={r.valid_to ?? ""}
                    onChange={(e) => update(i, { valid_to: e.target.value || null })} /></td>
                  <td><input aria-label={t("rules.noteOf", { n: i + 1 })} value={r.note ?? ""}
                    onChange={(e) => update(i, { note: e.target.value || null })} /></td>
                  <td>
                    <button type="button" className="link" aria-label={t("rules.removeOf", { n: i + 1 })}
                      onClick={() => setDraft(draft.filter((_, j) => j !== i))}>{t("rules.remove")}</button>
                  </td>
                </>
              ) : (
                <>
                  <td>{t(`rules.categories.${r.category}`)}</td>
                  <td><code>{r.pattern}</code></td>
                  <td>{r.valid_from ? formatPeriod(r.valid_from, i18n.language as Language) : ""}</td>
                  <td>{r.valid_to ? formatPeriod(r.valid_to, i18n.language as Language) : ""}</td>
                  <td>{r.note ?? ""}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table></TableBox>
      {editable && (
        <>
          <div className="toolbar">
            <button type="button" className="secondary" onClick={() => setDraft([...draft, blank()])}>{t("rules.add")}</button>
            <label>
              {t("rules.previewMonth")}{" "}
              <input type="month" value={period} onChange={(e) => setPeriod(e.target.value)} />
            </label>
            <button type="button" className="secondary" disabled={!period} onClick={() => void runPreview()}>{t("rules.preview")}</button>
          </div>
          {preview && <PreviewResult result={preview.result} stale={!previewed} />}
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

function problemTitle(error: unknown): string | null {
  return typeof error === "object" && error !== null && "title" in error && typeof error.title === "string" ? error.title : null;
}

function PreviewResult({ result, stale }: { result: Preview; stale: boolean }) {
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
