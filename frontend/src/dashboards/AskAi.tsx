import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Start } from "./Gallery";
import { START } from "./layout";
import { isListed, useListed } from "./listed";
import { PARTS, NUMBER, WIDE } from "./ready";
import { FROM_FILES, type Registry } from "./registry";
import { ValuePicker, isLooked } from "./ValuePicker";
import { FilterLine, dimensionName, useValueName, widgetName } from "./widgets/common";

type Answer = components["schemas"]["ProposalOut"];
type Proposed = Answer["widgets"][number];
type Name = Proposed["names"][number];

const MOST = 1000; // characters, as the server takes
/** The same name is settled once, but connections have other values than devices. */
const nameKey = (w: Proposed, n: Name) => `${FROM_FILES.has(String(w.config.measure))}:${n.dimension}:${n.text}`;

function sizeOf(w: Proposed): { w: number; h: number } {
  if (w.type === "measure") {
    const { break_down_by: split, months, years, change } = w.config;
    if (split && change && (months || years)) return WIDE;
    return split || months || years || change ? PARTS : NUMBER;
  }
  const { w: width, h } = START[w.type] ?? { w: 6, h: 4 };
  return { w: width, h };
}

/** Widgets proposed by the AI from a request in the reader's own words (ADR 0013). The server has
 * checked every one; the reader ticks those to add, and settles a name that fits several. */
export function AskAi({ registry, run, onAdd, pollMs = 1500 }: {
  registry: Registry; run: number; onAdd: (starts: Start[]) => void; pollMs?: number;
}) {
  const { t, i18n } = useTranslation();
  const [text, setText] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [off, setOff] = useState<Set<number>>(new Set());
  const [picked, setPicked] = useState<Record<string, string>>({});
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  async function answered(): Promise<Answer | string> {
    const { data, response } = await api.POST("/api/v1/dashboard-proposals", { body: { run_id: run, text, lang: i18n.language } });
    if (!data) return t(`dashboards.ask.${response.status === 409 ? "waiting" : response.status === 429 ? "limit" : "failed"}`);
    while (alive.current) {
      const { data: got } = await api.GET("/api/v1/dashboard-proposals/{proposal_id}", { params: { path: { proposal_id: data.id } } });
      if (!got) return t("dashboards.ask.failed");
      if (got.status === "failed") return t("dashboards.ask.noAnswer", { error: got.error });
      if (got.status === "ready") return got;
      await new Promise((done) => setTimeout(done, pollMs));
    }
    return "";
  }

  async function ask() {
    setWaiting(true);
    setError("");
    setAnswer(null);
    setOff(new Set());
    setPicked({});
    const got = await answered().catch(() => t("dashboards.ask.failed"));
    if (!alive.current) return;
    setWaiting(false);
    if (typeof got === "string") setError(got);
    else setAnswer(got);
  }

  const widgets = answer?.widgets ?? [];
  const keyOf = (w: Proposed, n: Name) => n.key ?? picked[nameKey(w, n)];
  const settled = (w: Proposed) => w.names.every((n) => keyOf(w, n));
  const ticked = widgets.filter((w, i) => settled(w) && !off.has(i));

  function add() {
    onAdd(ticked.map((w) => {
      const chosen = Object.fromEntries(w.names.map((n) => [n.dimension, keyOf(w, n)!]));
      const config = w.names.length ? { ...w.config, filters: { ...(w.config.filters as object), ...chosen } } : w.config;
      return { type: w.type, version: w.version, config, ...sizeOf(w) };
    }));
  }

  const measures = new Set(registry.measures.map((m) => m.key));
  const cannot = answer ? [
    ...answer.not_possible.map((n) => `${n.what}: ${n.why}`),
    ...answer.refused.map((r) => {
      const measure = r.measure && measures.has(r.measure) ? t(`dashboards.kpi.${r.measure}`) : t("dashboards.ask.oneWidget");
      return `${measure}: ${t(`dashboards.reason.${r.reason}`, { measure })}`;
    }),
    ...(answer.left_out ? [t("dashboards.ask.leftOut", { count: answer.left_out, n: answer.left_out })] : []),
  ] : [];

  return (
    <div className="ask-ai">
      <form onSubmit={(e) => { e.preventDefault(); void ask(); }}>
        <label>{t("dashboards.ask.what")}
          <textarea autoFocus rows={3} minLength={3} maxLength={MOST} required value={text} placeholder={t("dashboards.ask.example")}
            onChange={(e) => setText(e.target.value)} />
        </label>
        <p className="muted">{t("dashboards.ask.notice")}</p>
        <button type="submit" disabled={waiting || text.trim().length < 3}>{t("dashboards.ask.ask")}</button>
      </form>
      <p role="status">
        {waiting ? t("dashboards.ask.choosing") : answer && (widgets.length ? t("dashboards.ask.check") : t("dashboards.ask.nothing"))}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {widgets.length > 0 && (
        <>
          <ul aria-label={t("dashboards.ask.proposed")}>
            {widgets.map((w, i) => {
              // A settled name is shown as the customer's name, not as its key. The key of a
              // category or distributor stays: FilterLine names it from the portal's list.
              const labels = Object.fromEntries(w.names.flatMap((n) =>
                n.options.filter((o) => o.key === n.key).map((o) => [n.dimension, isListed(n.dimension) ? o.key : o.label])));
              const shown = { ...w, id: "", x: 0, y: 0, w: 0, h: 0,
                config: { ...w.config, filters: { ...(w.config.filters as object), ...labels } } };
              return (
                <li key={i}>
                  <label className="check">
                    <input type="checkbox" disabled={!settled(w)} checked={settled(w) && !off.has(i)}
                      onChange={() => setOff((s) => {
                        const next = new Set(s);
                        if (!next.delete(i)) next.add(i);
                        return next;
                      })} />
                    {widgetName(t, shown)}
                  </label>
                  <FilterLine widget={shown} />
                  {w.names.filter((n) => n.key === null).map((n) => (
                    <Unsettled key={nameKey(w, n)} name={n} measure={w.config.measure as string | undefined} run={run} value={picked[nameKey(w, n)] || null}
                      onPick={(key) => setPicked((p) => ({ ...p, [nameKey(w, n)]: key ?? "" }))} />
                  ))}
                  <p>{w.why}</p>
                </li>
              );
            })}
          </ul>
          <button type="button" disabled={ticked.length === 0} onClick={add}>
            {ticked.length ? t("dashboards.ask.add", { count: ticked.length, n: ticked.length }) : t("dashboards.ask.addNone")}
          </button>
        </>
      )}
      {cannot.length > 0 && (
        <>
          <h3 id="ask-cannot">{t("dashboards.ask.cannot")}</h3>
          <ul aria-labelledby="ask-cannot">{cannot.map((c, i) => <li key={i}>{c}</li>)}</ul>
        </>
      )}
    </div>
  );
}

/** A name of the request that fits several values of the run, or none: the reader says which. */
function Unsettled({ name, measure, run, value, onPick }: { name: Name; measure?: string; run: number; value: string | null; onPick: (key: string | null) => void }) {
  const { t } = useTranslation();
  const named = useValueName();
  const lists = useListed();
  const dimension = dimensionName(t, name.dimension);
  // Categories and distributors are few and known here, so all of them are offered, also those with no
  // device in this month; the search box of the other dimensions knows only this month's values.
  const options = isListed(name.dimension) && (name.more || !name.options.length) ? lists[name.dimension].choices(value) : name.more ? [] : name.options;
  if (options.length) {
    return (
      <label>{t("dashboards.ask.which", { dimension, text: name.text })}
        <select value={value ?? ""} onChange={(e) => onPick(e.target.value || null)}>
          <option value="">{t("dashboards.ask.choose")}</option>
          {options.map((o) => <option key={o.key} value={o.key}>{named(name.dimension, o.key, o.label)}</option>)}
        </select>
      </label>
    );
  }
  return (
    <>
      <p className="muted">{t(`dashboards.ask.${name.more ? "many" : "notFound"}`, { text: name.text })}</p>
      {isLooked(name.dimension) && <ValuePicker dimension={name.dimension} measure={measure} run={run} value={value} blank={false} onPick={(v) => onPick(v)} />}
    </>
  );
}
