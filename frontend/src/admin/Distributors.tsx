import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import { api } from "../api/client";
import { useDistributorNames } from "../imports/DistributorNames";
import { distributorName, type Distributor } from "../imports/distributors";
import { problemTitle } from "./problem";

type Answer = Promise<{ error?: unknown; response: Response }>;
type Asking = { id: number; what: "rename" | "remove" };
const MAX_NAME = 100;

/** The 3DTracking distributors a file can belong to: add, rename, remove, bring back. */
export function Distributors() {
  const { t } = useTranslation();
  const { reload } = useDistributorNames(); // the names on the other screens
  const [list, setList] = useState<Distributor[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [added, setAdded] = useState("");
  const [asking, setAsking] = useState<Asking | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.GET("/api/v1/distributors");
      if (data) setList(data);
      else setFailed(true);
    } catch {
      setFailed(true);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  /** Send one change, then read the list again. Returns whether it was saved. */
  async function act(call: () => Answer): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      const { error: problem, response } = await call();
      if (!response.ok) {
        setError(problemTitle(problem, t("admin.distributors.notSaved")));
        return false;
      }
      setAsking(null);
      reload();
      await load();
      return true;
    } catch {
      setError(t("common.unreachable"));
      return false;
    } finally {
      setBusy(false);
    }
  }
  const add = (name: string) => act(() => api.POST("/api/v1/distributors", { body: { name } }));
  const ask = (next: Asking | null) => {
    setError(null);
    setAsking(next);
  };

  if (failed) return <p role="alert" className="error">{t("admin.distributors.failed")}</p>;
  if (!list) return <p className="muted">{t("common.loading")}</p>;
  return (
    <>
      <h2>{t("admin.pages.distributors")}</h2>
      <p className="muted">{t("admin.distributors.intro")}</p>
      {list.length === 0 ? <p className="muted">{t("admin.distributors.empty")}</p> : (
        <TableBox label={t("admin.pages.distributors")}><table className="grid" aria-label={t("admin.pages.distributors")}>
          <thead>
            <tr><th>{t("admin.distributors.name")}</th><th><span className="sr-only">{t("common.actions")}</span></th></tr>
          </thead>
          <tbody>
            {list.map((d) => (
              <Row key={d.id} d={d} busy={busy} asking={asking?.id === d.id ? asking.what : null}
                onAsk={(what) => ask(what && { id: d.id, what })}
                onRename={(name) => void act(() => api.PATCH("/api/v1/distributors/{distributor_id}", { params: { path: { distributor_id: d.id } }, body: { name } }))}
                onRemove={() => void act(() => api.DELETE("/api/v1/distributors/{distributor_id}", { params: { path: { distributor_id: d.id } } }))}
                onRestore={() => void add(d.name)} />
            ))}
          </tbody>
        </table></TableBox>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      <form className="panel" onSubmit={(e: FormEvent) => {
        e.preventDefault();
        void add(added).then((saved) => saved && setAdded(""));
      }}>
        <label htmlFor="new-distributor">{t("admin.distributors.new")}</label>
        <div className="row">
          <input id="new-distributor" required maxLength={MAX_NAME} value={added} onChange={(e) => setAdded(e.target.value)} />
          <button type="submit" disabled={busy}>{t("admin.distributors.add")}</button>
        </div>
      </form>
    </>
  );
}

function Row({ d, busy, asking, onAsk, onRename, onRemove, onRestore }: {
  d: Distributor; busy: boolean; asking: Asking["what"] | null; onAsk: (what: Asking["what"] | null) => void;
  onRename: (name: string) => void; onRemove: () => void; onRestore: () => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(d.name);
  const button = (what: string, onClick: () => void) => (
    <button type="button" className="link" disabled={busy} aria-label={t(`admin.distributors.${what}Of`, { name: d.name })} onClick={onClick}>
      {t(`admin.distributors.${what}`)}
    </button>
  );
  const question = t("admin.distributors.removeAsk", { name: d.name });
  return (
    <>
      <tr>
        <td>{distributorName(d, t)}</td>
        <td className="row-actions">
          {d.removed ? button("restore", onRestore) : (
            <>
              {button("rename", () => { setName(d.name); onAsk("rename"); })}
              {button("remove", () => onAsk("remove"))}
            </>
          )}
        </td>
      </tr>
      {asking && (
        <tr>
          <td colSpan={2}>
            {asking === "rename" ? (
              <form className="row" onSubmit={(e) => { e.preventDefault(); onRename(name); }}>
                <input aria-label={t("admin.distributors.newNameOf", { name: d.name })} autoFocus required maxLength={MAX_NAME}
                  value={name} onChange={(e) => setName(e.target.value)} />
                <button type="submit" disabled={busy}>{t("common.save")}</button>
                <button type="button" className="secondary" onClick={() => onAsk(null)}>{t("common.cancel")}</button>
              </form>
            ) : (
              <div role="group" aria-label={question} className="row confirm ask">
                <p><strong>{question}</strong> {t("admin.distributors.removeWhat")}</p>
                <button type="button" disabled={busy} onClick={onRemove}>{t("admin.distributors.remove")}</button>
                <button type="button" className="secondary" onClick={() => onAsk(null)}>{t("common.cancel")}</button>
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}
