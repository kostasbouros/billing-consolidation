import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { PAGE, paged } from "../analysis/fetch";
import { useStatusText } from "../analysis/ListView";
import { SortHeads, useSort } from "../analysis/sorting";
import { hasId, useLoadAll, type Column } from "../analysis/table";
import { TableBox } from "../analysis/TableBox";
import type { Language } from "../i18n";
import { formatDate, formatPeriod } from "../i18n/format";
import { useRoute } from "../route";
import { CaseDrawer } from "./CaseDrawer";

type Me = components["schemas"]["Me"];
export type Case = components["schemas"]["CaseOut"];
export type User = components["schemas"]["Grantee"];

export const STATES = ["open", "investigating", "resolved", "approved_exception"] as const;
export const CODES = ["billed_in_ax", "not_billable", "terminated", "duplicate", "other"] as const;
type State = (typeof STATES)[number];
/** What the list shows: one state, or one of the lists the open-cases card counts. */
type Shown = State | "live" | "overdue" | "";
const FROM_LIST: Record<string, Shown> = { live_cases: "live", overdue_cases: "overdue" };
type Code = (typeof CODES)[number];

/** People a case can be assigned to: names only (the dashboards' grantee list). */
export function useUsers(enabled: boolean): User[] {
  const [users, setUsers] = useState<User[]>([]);
  useEffect(() => {
    if (!enabled) return;
    api.GET("/api/v1/dashboards/grantees").then(({ data }) => data && setUsers(data.users), () => undefined);
  }, [enabled]);
  return users;
}


/** The review queue (plan 7.3): one state at a time, grouped by assignee, with bulk assign and
 * bulk resolve for those who work cases. "#/cases/12" opens case 12. */
export function CasesScreen({ me }: { me: Me }) {
  const { t, i18n } = useTranslation();
  const month = (day: string) => formatPeriod(day.slice(0, 7), i18n.language as Language);
  const [route, go] = useRoute();
  const works = me.permissions.includes("cases:work");
  const users = useUsers(works);
  const [state, setState] = useState<Shown>(FROM_LIST[route.list ?? ""] ?? "open");
  const [device, setDevice] = useState("");
  const [reload, setReload] = useState(0);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [assignTo, setAssignTo] = useState("");
  const [code, setCode] = useState<Code | "">("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { const from = FROM_LIST[route.list ?? ""]; if (from) setState(from); }, [route.list]);
  const opened = /^\/(\d+)$/.exec(route.rest)?.[1];

  const key = `cases|${state}|${reload}`;
  const { rows, status } = useLoadAll(key, (cursor) => paged(api.GET("/api/v1/cases", {
    params: { query: { ...(state === "live" || state === "overdue" ? { list: state } : { state: state || undefined }), cursor, limit: PAGE } },
  })));
  const message = useStatusText(status === "noRun" ? "loading" : status);
  useEffect(() => setPicked(new Set()), [key]);

  async function bulk(body: components["schemas"]["CaseBulkIn"]) {
    setError(null);
    const { response } = await api.POST("/api/v1/cases/bulk", { body });
    if (!response.ok) {
      setError(t(response.status === 409 ? "cases.bulk.conflict" : "cases.bulk.failed"));
      return;
    }
    setReload((n) => n + 1);
  }

  const found = useMemo(() => (rows ?? []).filter((c) =>
    !device.trim() || (c.subject_type === "device" && hasId(c.subject_key, device))), [rows, device]);
  const columns = useMemo((): Column<Case>[] => [
    { key: "subject", label: t("cases.subject"), value: (c) => `${t(`cases.types.${c.subject_type}`)} ${c.subject_key}` },
    { key: "company", label: t("cases.company"), value: (c) => c.subject_name },
    { key: "unit", label: t("cases.unitName"), value: (c) => c.unit_name },
    { key: "opened", label: t("cases.opened"), value: (c) => c.opened_in_period },
    // By how many months the case has been seen in: the longest-standing at one end.
    { key: "months", label: t("cases.months"), value: (c) => c.periods.length },
    { key: "state", label: t("cases.state"), value: (c) => t(`cases.states.${c.state}`) },
    { key: "due", label: t("cases.due"), value: (c) => c.due_date },
  ], [t]);
  const { shown, sort, sortBy } = useSort(found, columns);
  // Only cases on screen are changed: one ticked before the search hid it is left out.
  const ids = shown.filter((c) => picked.has(c.id)).map((c) => c.id);
  // The groups keep the order the cases came in; a sort orders the cases inside each.
  const groupOf = (c: Case) => c.assignee_name ?? t("cases.unassigned");
  const groups = new Map<string, Case[]>(found.map((c) => [groupOf(c), []]));
  for (const c of shown) groups.get(groupOf(c))!.push(c);
  const toggle = (id: number) => setPicked((s) => {
    const next = new Set(s);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  return (
    <section className="analysis">
      <h1>{t("frame.nav.cases")}</h1>
      <div className="toolbar">
        <label>
          {t("cases.state")}{" "}
          <select value={state} onChange={(e) => setState(e.target.value as Shown)}>
            <option value="">{t("analysis.all")}</option>
            <option value="live">{t("cases.states.live")}</option>
            <option value="overdue">{t("cases.states.overdue")}</option>
            {STATES.map((s) => <option key={s} value={s}>{t(`cases.states.${s}`)}</option>)}
          </select>
        </label>
        <label>
          {t("analysis.col.device")}{" "}
          <input type="search" value={device} onChange={(e) => setDevice(e.target.value)} />
        </label>
      </div>
      {works && ids.length > 0 && (
        <div className="toolbar" role="group" aria-label={t("cases.bulk.label", { count: ids.length })}>
          <span>{t("cases.bulk.label", { count: ids.length })}</span>
          <label>
            {t("cases.assignee")}{" "}
            <select value={assignTo} onChange={(e) => setAssignTo(e.target.value)}>
              <option value="">{t("cases.unassigned")}</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.display_name}</option>)}
            </select>
          </label>
          <button type="button" onClick={() => void bulk({ ids, assignee_id: assignTo ? Number(assignTo) : null })}>
            {t("cases.bulk.assign")}
          </button>
          <label>
            {t("cases.code")}{" "}
            <select value={code} onChange={(e) => setCode(e.target.value as Code | "")}>
              <option value="">—</option>
              {CODES.map((c) => <option key={c} value={c}>{t(`cases.codes.${c}`)}</option>)}
            </select>
          </label>
          <button type="button" disabled={!code}
            onClick={() => void bulk({ ids, state: "resolved", resolution_code: code || null })}>
            {t("cases.bulk.resolve")}
          </button>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {message ? <p className={status === "error" ? "error" : "muted"}>{message}</p>
        : !shown.length && device.trim() ? (
          <p className="muted">
            {t(state ? "cases.noDevice" : "cases.noDeviceAnywhere")}{" "}
            {state && <button type="button" className="secondary" onClick={() => setState("")}>{t("cases.allStates")}</button>}
          </p>
        )
        : !shown.length ? <p className="muted">{t("cases.none")}</p>
        : (
          <TableBox label={t("frame.nav.cases")} tall>
          <table className="grid">
            <caption className="sr-only">{t("frame.nav.cases")}</caption>
            <thead>
              <tr>
                {works && <th scope="col"><span className="sr-only">{t("cases.pick")}</span></th>}
                <SortHeads columns={columns} sort={sort} sortBy={sortBy} />
              </tr>
            </thead>
            {[...groups].map(([name, cases]) => (
              <tbody key={name}>
                <tr><th scope="rowgroup" colSpan={works ? 8 : 7}>{name} ({cases.length})</th></tr>
                {cases.map((c) => (
                  <tr key={c.id}>
                    {works && (
                      <td>
                        <input type="checkbox" checked={picked.has(c.id)} onChange={() => toggle(c.id)}
                          aria-label={t("cases.pickOne", { key: c.subject_key })} />
                      </td>
                    )}
                    <td>
                      <a href={`#/cases/${c.id}`}>{t(`cases.types.${c.subject_type}`)} {c.subject_key}</a>
                    </td>
                    <td>{c.subject_name ?? ""}</td>
                    <td>{c.unit_name ?? ""}</td>
                    <td>{month(c.opened_in_period)}</td>
                    <td>{c.periods.map((p) => c.waiting.includes(p) ? t("cases.waitingMonth", { month: month(p) }) : month(p)).join(", ")}</td>
                    <td>{t(`cases.states.${c.state}`)}</td>
                    <td>{c.due_date ? formatDate(c.due_date) : ""}</td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
          </TableBox>
        )}
      {opened && (
        <CaseDrawer caseId={Number(opened)} me={me} users={users}
          onChanged={() => setReload((n) => n + 1)} onClose={() => go({ rest: "" })} />
      )}
    </section>
  );
}
