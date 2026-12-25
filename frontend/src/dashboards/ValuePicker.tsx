import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { formatNumber } from "../i18n/format";
import { isColumn } from "../route";
import { dimensionName } from "./widgets/common";

type Found = components["schemas"]["FilterValuesOut"];
/** Whether its values are looked up in the run's files; the other dimensions have fixed ones. */
export const isLooked = (d: string) => ["customer", "company", "product", "service"].includes(d) || isColumn(d);

/** Picks a filter's value from those the run has, by name or key, so nobody types one exactly.
 * It is one button until it is opened. */
export function ValuePicker({ dimension, measure, run, value, blank, allowBlank = false, onPick }: {
  dimension: string; /** What the filter is for: connections have other values than devices. */ measure?: string; run?: number; value: string | null; blank: boolean; allowBlank?: boolean;
  onPick: (value: string | null, blank: boolean) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [found, setFound] = useState<Found | "failed" | null>(null);
  const [saved, setSaved] = useState<{ key: string; label: string | null } | null>(null); // label null: not in this run
  const button = useRef<HTMLButtonElement>(null);
  const id = useId();
  const name = dimensionName(t, dimension);

  async function look(text: string): Promise<Found | "failed"> {
    try {
      const { data } = await api.POST("/api/v1/runs/{run_id}/filter-values", {
        params: { path: { run_id: run! } }, body: { dimension, search: text, measure },
      });
      return data ?? "failed";
    } catch {
      return "failed";
    }
  }

  useEffect(() => {
    if (!open || run === undefined) return;
    let live = true;
    const wait = setTimeout(() => void look(search).then((f) => live && setFound(f)), search ? 300 : 0);
    return () => { live = false; clearTimeout(wait); };
  }, [open, search, run, dimension, measure]);

  // The saved value's name, or that this month has no such value.
  useEffect(() => {
    if (value === null || run === undefined || saved?.key === value) return;
    let live = true;
    void look(value).then((f) => {
      if (!live || f === "failed") return;
      const at = f.values.find((v) => v.key === value);
      if (at || !f.more) setSaved({ key: value, label: at?.label ?? null });
    });
    return () => { live = false; };
  }, [value, run, dimension]);

  function close() {
    setOpen(false);
    setSearch("");
    setFound(null);
    button.current?.focus();
  }
  function pick(v: string | null, isBlank: boolean, label?: string) {
    if (v !== null) setSaved({ key: v, label: label ?? v });
    onPick(v, isBlank);
    close();
  }

  const known = saved?.key === value ? saved : null;
  const now = blank ? t("dashboards.measured.blank") : value === null ? t("dashboards.edit.any")
    : known ? (known.label ?? `${value} (${t("dashboards.picker.gone")})`) : value;
  return (
    <div className="value-picker" onKeyDown={(e) => {
      if (e.key === "Escape" && open) { e.preventDefault(); e.stopPropagation(); close(); }
    }}>
      <span id={id}>{name}</span>
      <div className="row">
        <button ref={button} type="button" className="secondary" aria-expanded={open} aria-label={`${name}: ${now}`} disabled={run === undefined}
          onClick={() => (open ? close() : setOpen(true))}>{now}</button>
        {(value !== null || blank) && (
          <button type="button" className="secondary" aria-label={t("dashboards.picker.clear", { name })} onClick={() => onPick(null, false)}>✕</button>
        )}
      </div>
      {open && (
        <div className="picker-list">
          <input type="search" autoFocus maxLength={200} value={search} onChange={(e) => setSearch(e.target.value)}
            aria-label={t("dashboards.picker.search", { name })} />
          {found === null ? <p className="muted">{t("common.loading")}</p>
            : found === "failed" ? <p className="error" role="alert">{t("dashboards.picker.failed")}</p> : (
              <>
                {found.values.length === 0 && <p className="muted" role="status">{t("dashboards.picker.none")}</p>}
                <ul aria-labelledby={id}>
                  {allowBlank && found.blank > 0 && search === "" && (
                    <li><button type="button" onClick={() => pick(null, true)}>
                      <span>{t("dashboards.measured.blank")}</span><span className="num">{formatNumber(found.blank)}</span></button></li>
                  )}
                  {found.values.map((v) => (
                    <li key={v.key}><button type="button" onClick={() => pick(v.key, false, v.label)}>
                      <span>{v.label}</span><span className="num">{formatNumber(v.devices)}</span></button></li>
                  ))}
                </ul>
                {found.more && <p className="muted">{t("dashboards.picker.narrow")}</p>}
              </>
            )}
        </div>
      )}
    </div>
  );
}
