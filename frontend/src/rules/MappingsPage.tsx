import { useState } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { paged } from "../analysis/fetch";
import { useStatusText } from "../analysis/ListView";
import { useLoadAll } from "../analysis/table";
import { formatNumber } from "../i18n/format";

type Me = components["schemas"]["Me"];
type Queued = components["schemas"]["QueuedOut"];
type Suggestion = components["schemas"]["SuggestionOut"];

/** The mapping queue (plan 7.3): 3DT companies of the latest published month without an AX
 * customer, each with ranked suggestions; and the confirmed mappings, which later runs use. */
export function MappingsPage({ me }: { me: Me }) {
  const { t } = useTranslation();
  const edits = me.permissions.includes("mappings:edit");
  const [reload, setReload] = useState(0);
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);

  const queue = useLoadAll(`unmapped|${reload}`, (cursor) =>
    paged(api.GET("/api/v1/customer-aliases/unmapped", { params: { query: { cursor } } })));
  const confirmed = useLoadAll(`confirmed|${reload}`, (cursor) =>
    paged(api.GET("/api/v1/customer-aliases", { params: { query: { cursor } } })));
  const queueText = useStatusText(queue.status === "noRun" ? "loading" : queue.status);
  const confirmedText = useStatusText(confirmed.status === "noRun" ? "loading" : confirmed.status);

  const codeOf = (q: Queued) => picked[q.company] ?? q.suggestions[0]?.ax_billing_code ?? "";
  const ready = (queue.rows ?? []).filter((q) => chosen.has(q.company) && codeOf(q));

  async function send(items: { company: string; ax_billing_code: string | null }[]) {
    setError(null);
    const { response } = await api.POST("/api/v1/customer-aliases/bulk", { body: { items } });
    if (!response.ok) { setError(t("mappings.failed")); return; }
    setChosen(new Set());
    setReload((n) => n + 1);
  }
  const toggle = (company: string) => setChosen((s) => {
    const next = new Set(s);
    if (next.has(company)) next.delete(company); else next.add(company);
    return next;
  });
  const label = (s: Suggestion) => t("mappings.suggestion", {
    code: s.ax_billing_code, name: s.name ?? "", vehicles: s.shared_vehicles, similarity: formatNumber(s.similarity * 100),
  });

  return (
    <>
      <section aria-label={t("mappings.queue")}>
        <h2>{t("mappings.queue")}</h2>
        <p className="muted">{t("mappings.why")}</p>
        {error && <p className="error" role="alert">{error}</p>}
        {edits && (
          <div className="toolbar">
            <button type="button" disabled={ready.length === 0}
              onClick={() => void send(ready.map((q) => ({ company: q.company, ax_billing_code: codeOf(q) })))}>
              {t("mappings.confirm", { count: ready.length })}
            </button>
          </div>
        )}
        {queueText ? <p className={queue.status === "error" ? "error" : "muted"}>{queueText}</p>
          : !queue.rows?.length ? <p className="muted">{t("mappings.empty")}</p> : (
            <TableBox label={t("mappings.queue")}><table className="grid">
              <caption className="sr-only">{t("mappings.queue")}</caption>
              <thead>
                <tr>
                  {edits && <th scope="col"><span className="sr-only">{t("cases.pick")}</span></th>}
                  <th scope="col">{t("mappings.company")}</th>
                  <th scope="col" className="num">{t("rules.devices")}</th>
                  <th scope="col">{t("mappings.customer")}</th>
                </tr>
              </thead>
              <tbody>
                {queue.rows.map((q) => (
                  <tr key={q.company}>
                    {edits && (
                      <td>
                        <input type="checkbox" checked={chosen.has(q.company)} onChange={() => toggle(q.company)}
                          aria-label={t("cases.pickOne", { key: q.company })} disabled={!codeOf(q)} />
                      </td>
                    )}
                    <td>{q.company}</td>
                    <td className="num">{formatNumber(q.devices)}</td>
                    <td>
                      {q.suggestions.length === 0 ? <span className="muted">{t("mappings.noSuggestion")}</span>
                        : edits ? (
                          <select aria-label={t("mappings.customerFor", { company: q.company })} value={codeOf(q)}
                            onChange={(e) => setPicked({ ...picked, [q.company]: e.target.value })}>
                            {q.suggestions.map((s) => <option key={s.ax_billing_code} value={s.ax_billing_code}>{label(s)}</option>)}
                          </select>
                        ) : label(q.suggestions[0]!)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></TableBox>
          )}
      </section>
      <section aria-label={t("mappings.confirmed")}>
        <h2>{t("mappings.confirmed")}</h2>
        {confirmedText ? <p className={confirmed.status === "error" ? "error" : "muted"}>{confirmedText}</p>
          : !confirmed.rows?.length ? <p className="muted">{t("mappings.noneConfirmed")}</p> : (
            <TableBox label={t("mappings.confirmed")}><table className="grid">
              <caption className="sr-only">{t("mappings.confirmed")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("mappings.company")}</th>
                  <th scope="col">{t("mappings.customer")}</th>
                  <th scope="col">{t("mappings.by")}</th>
                  {edits && <th scope="col"><span className="sr-only">{t("mappings.clear")}</span></th>}
                </tr>
              </thead>
              <tbody>
                {confirmed.rows.map((m) => (
                  <tr key={m.company}>
                    <td>{m.company}</td>
                    <td>{m.ax_billing_code} {m.customer_name}</td>
                    <td>{m.confirmed_by_name ?? "—"}</td>
                    {edits && (
                      <td>
                        <button type="button" className="link" aria-label={t("mappings.clearOf", { company: m.company })}
                          onClick={() => void send([{ company: m.company, ax_billing_code: null }])}>
                          {t("mappings.clear")}
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table></TableBox>
          )}
      </section>
    </>
  );
}
