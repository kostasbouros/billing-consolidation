import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { Drawer } from "../analysis/Drawer";
import type { Language } from "../i18n";
import { valueName } from "../dashboards/widgets/common";
import { formatDateTime, formatPeriod } from "../i18n/format";
import { LEFT_OUT } from "../dashboards/widgets/OutcomeBar";
import { DeviceFacts } from "../devices/DeviceDrawer";
import type { Device } from "../devices/pages";
import { CODES, STATES, type User } from "./CasesScreen";

type Me = components["schemas"]["Me"];
type Detail = components["schemas"]["CaseDetail"];
type Patch = components["schemas"]["CasePatch"];

/** One case: its months, state and assignee, notes and history. */
export function CaseDrawer({ caseId, me, users, onChanged, onClose }: {
  caseId: number; me: Me; users: User[]; onChanged: () => void; onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const works = me.permissions.includes("cases:work");
  const [detail, setDetail] = useState<Detail | "error" | null>(null);
  const [state, setState] = useState("");
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  /** With resetForm the state and reason pickers take the saved values; a note's reload keeps
   * what the user has picked but not saved. */
  async function load(resetForm: boolean) {
    const { data } = await api.GET("/api/v1/cases/{case_id}", { params: { path: { case_id: caseId } } });
    setDetail(data ?? "error");
    if (data && resetForm) { setState(data.state); setCode(data.resolution_code ?? ""); }
  }
  useEffect(() => { setDetail(null); void load(true); }, [caseId]); // load reads only caseId

  async function change(body: Patch) {
    setError(null);
    const { response } = await api.PATCH("/api/v1/cases/{case_id}", { params: { path: { case_id: caseId } }, body });
    if (!response.ok) { setError(t(response.status === 409 ? "cases.bulk.conflict" : "cases.saveFailed")); return; }
    await load(true);
    onChanged();
  }

  async function addNote(e: FormEvent) {
    e.preventDefault();
    const { response } = await api.POST("/api/v1/cases/{case_id}/notes", {
      params: { path: { case_id: caseId } }, body: { body: note },
    });
    if (!response.ok) { setError(t("cases.saveFailed")); return; }
    setNote("");
    await load(false);
  }

  if (detail === null || detail === "error") {
    return (
      <Drawer title={t("frame.nav.cases")} onClose={onClose}>
        <p className={detail ? "error" : "muted"}>{t(detail ? "analysis.error" : "common.loading")}</p>
      </Drawer>
    );
  }
  const closing = state === "resolved" || state === "approved_exception";
  const month = (day: string) => formatPeriod(day.slice(0, 7), i18n.language as Language);
  const customer = detail.subject_type === "customer";
  const named = customer && detail.subject_name && detail.subject_name !== detail.subject_key
    ? `${detail.subject_name} (${detail.subject_key})` : detail.subject_key;
  const about = customer ? "" : [detail.subject_name, detail.unit_name].filter(Boolean).join(" · ");
  return (
    <Drawer title={`${t(`cases.types.${detail.subject_type}`)} ${named}`} onClose={onClose}>
      {about && <p>{about}</p>}
      <p>{t(`cases.states.${detail.state}`)}{detail.resolution_code && ` · ${t(`cases.codes.${detail.resolution_code}`)}`}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {works && (
        <div className="toolbar">
          <label>
            {t("cases.state")}{" "}
            <select value={state} onChange={(e) => setState(e.target.value)}>
              {STATES.map((s) => <option key={s} value={s}>{t(`cases.states.${s}`)}</option>)}
            </select>
          </label>
          {closing && (
            <label>
              {t("cases.code")}{" "}
              <select value={code} onChange={(e) => setCode(e.target.value)}>
                <option value="">—</option>
                {CODES.map((c) => <option key={c} value={c}>{t(`cases.codes.${c}`)}</option>)}
              </select>
            </label>
          )}
          <button type="button" disabled={closing && !code}
            onClick={() => void change({ state: state as Patch["state"], resolution_code: (closing ? code : null) as Patch["resolution_code"] })}>
            {t("common.save")}
          </button>
          <label>
            {t("cases.assignee")}{" "}
            <select value={detail.assignee_id ?? ""}
              onChange={(e) => void change({ assignee_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">{t("cases.unassigned")}</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.display_name}</option>)}
            </select>
          </label>
        </div>
      )}
      {!customer && <CaseDevice device={detail.device ?? null} seenIn={detail.seen_in_period ? month(detail.seen_in_period) : null}
        waiting={detail.waiting.length > 0} />}
      <section aria-label={t("cases.months")}>
        <h3>{t("cases.months")}</h3>
        <ul>
          {detail.history.map((h) => (
            <li key={h.period}>{formatPeriod(h.period.slice(0, 7), i18n.language as Language)}: {h.run_id === null ? t("cases.waiting") : valueName(t, "outcome", h.outcome)}</li>
          ))}
        </ul>
      </section>
      <section aria-label={t("cases.notes")}>
        <h3>{t("cases.notes")}</h3>
        {detail.notes.length === 0 ? <p className="muted">{t("cases.noNotes")}</p> : (
          <ul>
            {detail.notes.map((n) => (
              <li key={n.id}>
                <strong>{n.author_name ?? "—"}</strong> · {formatDateTime(n.created_at)}
                <p>{n.body}</p>
              </li>
            ))}
          </ul>
        )}
        {works && (
          <form onSubmit={(e) => void addNote(e)}>
            <label>
              {t("cases.newNote")}
              <textarea value={note} onChange={(e) => setNote(e.target.value)} required maxLength={10000} />
            </label>
            <button type="submit" disabled={!note.trim()}>{t("cases.addNote")}</button>
          </form>
        )}
      </section>
      <section aria-label={t("cases.events")}>
        <h3>{t("cases.events")}</h3>
        <ul>
          {detail.events.map((e, i) => (
            <li key={i}>
              {formatDateTime(e.at)} · {e.actor_name ?? "—"}:{" "}
              {e.from_state ? `${t(`cases.states.${e.from_state}`)} → ` : ""}{t(`cases.states.${e.to_state}`)}
            </li>
          ))}
        </ul>
      </section>
    </Drawer>
  );
}

/** Advice on where the gap can be put right, from the device's unexplained group and unit
 * status as the newest month's run found them. */
function fixes(d: Device): string[] {
  const advice = [d.review_reason === "ax_line_not_charged" ? "cases.fix.ax_line_not_charged"
    : d.unexplained_group === "company_in_ax" || d.unexplained_group === "company_not_in_ax"
    ? `cases.fix.${d.unexplained_group}` : "cases.fix.other"];
  // No unit listing row: the run stores no status (the devices filter calls it not_in_listing).
  if (d.unit_status === null) advice.push("cases.fix.not_in_listing");
  else if (d.unit_status === "Inactive") advice.push("cases.fix.Inactive");
  return advice;
}

/** A device case's device as the files described it in the case's newest month. */
function CaseDevice({ device, seenIn, waiting }: { device: Device | null; seenIn: string | null; waiting: boolean }) {
  const { t } = useTranslation();
  if (!seenIn) return <p className="muted">{t(waiting ? "cases.waitingWhy" : "cases.noRun")}</p>;
  if (!device) return <p className="muted">{t("cases.notInRun", { month: seenIn })}</p>;
  return (
    <>
      {device.outcome === LEFT_OUT ? <p>{t("analysis.device.leftOut")}</p> : (
        <section aria-label={t("cases.fix.title")}>
          <h3>{t("cases.fix.title")}</h3>
          <ul>{fixes(device).map((k) => <li key={k}>{t(k)}</li>)}</ul>
        </section>
      )}
      <p className="muted">{t("cases.seenIn", { month: seenIn })}</p>
      <DeviceFacts device={device} />
    </>
  );
}
