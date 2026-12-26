import { useCallback, useEffect, useId, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import { api } from "../api/client";
import { useDistributorNames } from "../imports/DistributorNames";
import { distributorName, regionsOf, type Distributor } from "../imports/distributors";
import { problemTitle } from "./problem";

type Answer = Promise<{ error?: unknown; response: Response }>;
type Asking = { id: number; what: "edit" | "remove" };
const MAX_NAME = 100;

/** The 3DTracking distributors a file can belong to: add, edit, remove, bring back. */
export function Distributors() {
  const { t } = useTranslation();
  const { reload } = useDistributorNames(); // the names on the other screens
  const [list, setList] = useState<Distributor[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [added, setAdded] = useState("");
  const [addedRegion, setAddedRegion] = useState("");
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
  /** Without a region, one that is brought back keeps its own. */
  const add = (name: string, region?: string) =>
    act(() => api.POST("/api/v1/distributors", { body: region ? { name, region } : { name } }));
  const ask = (next: Asking | null) => {
    setError(null);
    setAsking(next);
  };

  if (failed) return <p role="alert" className="error">{t("admin.distributors.failed")}</p>;
  if (!list) return <p className="muted">{t("common.loading")}</p>;
  const regions = regionsOf(list);
  return (
    <>
      <h2>{t("admin.pages.distributors")}</h2>
      <p className="muted">{t("admin.distributors.intro")}</p>
      {list.length === 0 ? <p className="muted">{t("admin.distributors.empty")}</p> : (
        <TableBox label={t("admin.pages.distributors")}><table className="grid" aria-label={t("admin.pages.distributors")}>
          <thead>
            <tr><th>{t("admin.distributors.name")}</th><th>{t("admin.distributors.region")}</th><th><span className="sr-only">{t("common.actions")}</span></th></tr>
          </thead>
          <tbody>
            {list.map((d) => (
              <Row key={d.id} d={d} regions={regions} busy={busy} asking={asking?.id === d.id ? asking.what : null}
                onAsk={(what) => ask(what && { id: d.id, what })}
                onEdit={(name, region) => void act(() => api.PATCH("/api/v1/distributors/{distributor_id}", { params: { path: { distributor_id: d.id } }, body: { name, region: region || null } }))}
                onRemove={() => void act(() => api.DELETE("/api/v1/distributors/{distributor_id}", { params: { path: { distributor_id: d.id } } }))}
                onRestore={() => void add(d.name)} />
            ))}
          </tbody>
        </table></TableBox>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      <form className="panel" onSubmit={(e: FormEvent) => {
        e.preventDefault();
        void add(added, addedRegion.trim()).then((saved) => {
          if (!saved) return;
          setAdded("");
          setAddedRegion("");
        });
      }}>
        <div className="row">
          <label>{t("admin.distributors.new")}<input required maxLength={MAX_NAME} value={added} onChange={(e) => setAdded(e.target.value)} /></label>
          <RegionBox label={t("admin.distributors.newRegion")} regions={regions} value={addedRegion} onChange={setAddedRegion} />
          <button type="submit" disabled={busy}>{t("admin.distributors.add")}</button>
        </div>
      </form>
    </>
  );
}

/** A region is free text; those in use are suggested, so that one region is written one way. */
function RegionBox({ label, regions, value, onChange, ...input }: {
  label: string; regions: string[]; value: string; onChange: (region: string) => void; "aria-label"?: string;
}) {
  const list = useId();
  return (
    <>
      <label>{label}<input {...input} maxLength={MAX_NAME} list={list} value={value} onChange={(e) => onChange(e.target.value)} /></label>
      <datalist id={list}>{regions.map((r) => <option key={r} value={r} />)}</datalist>
    </>
  );
}

function Row({ d, regions, busy, asking, onAsk, onEdit, onRemove, onRestore }: {
  d: Distributor; regions: string[]; busy: boolean; asking: Asking["what"] | null; onAsk: (what: Asking["what"] | null) => void;
  onEdit: (name: string, region: string) => void; onRemove: () => void; onRestore: () => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(d.name);
  const [region, setRegion] = useState(d.region ?? "");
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
        <td>{d.region}</td>
        <td className="row-actions">
          {d.removed ? button("restore", onRestore) : (
            <>
              {button("edit", () => { setName(d.name); setRegion(d.region ?? ""); onAsk("edit"); })}
              {button("remove", () => onAsk("remove"))}
            </>
          )}
        </td>
      </tr>
      {asking && (
        <tr>
          <td colSpan={3}>
            {asking === "edit" ? (
              <form className="panel row" onSubmit={(e) => { e.preventDefault(); onEdit(name, region.trim()); }}>
                <label>{t("admin.distributors.name")}<input aria-label={t("admin.distributors.newNameOf", { name: d.name })} autoFocus required
                  maxLength={MAX_NAME} value={name} onChange={(e) => setName(e.target.value)} /></label>
                <RegionBox label={t("admin.distributors.region")} aria-label={t("admin.distributors.regionOf", { name: d.name })} regions={regions} value={region} onChange={setRegion} />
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
