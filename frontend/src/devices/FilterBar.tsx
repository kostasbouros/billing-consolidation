import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { dimensionName, valueName } from "../dashboards/widgets/common";
import { LEFT_OUT, OUTCOMES } from "../dashboards/widgets/OutcomeBar";
import { CODES } from "../cases/CasesScreen";
import { useCategories } from "../rules/categories";
import { BLANKS, blanksOf, isColumn, useRoute } from "../route";
import { typedText, typedValue } from "./typed";

/** The dimensions picked from a list; the others are typed. */
const CHOICES: Record<string, readonly string[]> = {
  outcome: [...OUTCOMES, LEFT_OUT],
  unit_status: ["Active", "Inactive", "not_in_listing"],
  region: ["greece", "international"],
  business_line: ["41", "49"],
};
const TYPED = ["customer", "company", "product", "service"] as const;

/** The device filters, kept in the address: a choice applies at once, typed text on Enter. */
export function FilterBar({ products }: { /** The products set by hand on the loaded devices. */ products: string[] }) {
  const { t } = useTranslation();
  const [route, go] = useRoute();
  const own = useCategories();
  const category = route.filters.category ?? "";
  // One the server no longer knows, or not loaded yet, still shows that a filter is on.
  const categories = [...new Set([...own.known.map((c) => c.key), ...(category ? [category] : [])])];
  const mark = route.filters.mark ?? "";
  // The product being filtered by stays in the list while the devices load.
  const named = [...new Set([...products, ...(mark.startsWith("product:") ? [mark.slice(8)] : [])])].sort();
  const blanks = blanksOf(route.filters);
  // A dimension is blank or has a value, not both: the last one chosen stays.
  const set = (key: string, value: string) =>
    go({ filters: { ...route.filters, blank: blanks.filter((b) => b !== key).join(","), [key]: value } });
  const dimension = (key: string) => dimensionName(t, key);

  return (
    <div className="toolbar filters" role="group" aria-label={t("analysis.devices.filters")}>
      <Typed name="device" value={route.filters.device ?? ""} onApply={(v) => set("device", v)} />
      {Object.entries(CHOICES).map(([key, values]) => (
        <label key={key}>
          {t(`dashboards.dimension.${key}`)}{" "}
          <select value={route.filters[key] ?? ""} onChange={(e) => set(key, e.target.value)}>
            <option value="">{t("analysis.all")}</option>
            {values.map((v) => <option key={v} value={v}>{valueName(t, key, v)}</option>)}
          </select>
        </label>
      ))}
      {categories.length > 0 && (
        <label>
          {dimension("category")}{" "}
          <select value={category} onChange={(e) => set("category", e.target.value)}>
            <option value="">{t("analysis.all")}</option>
            {categories.map((key) => <option key={key} value={key}>{own.name(key)}</option>)}
          </select>
        </label>
      )}
      {TYPED.map((key) => <Typed key={key} name={key} value={route.filters[key] ?? ""} onApply={(v) => set(key, v)} />)}
      <label>
        {t("analysis.devices.blank")}{" "}
        <select value={blanks.join(",")} onChange={(e) => go({ filters: { ...route.filters, [e.target.value]: "", blank: e.target.value } })}>
          <option value="">–</option>
          {(blanks.length > 1 || blanks.some(isColumn)) && <option value={blanks.join(",")}>{blanks.map(dimension).join(", ")}</option>}
          {BLANKS.filter((b) => b !== "category" || own.known.length > 0).map((b) => <option key={b} value={b}>{dimension(b)}</option>)}
        </select>
      </label>
      <label>
        {t("analysis.devices.unexplainedGroup")}{" "}
        <select value={route.filters.unexplained_group ?? ""} onChange={(e) => set("unexplained_group", e.target.value)}>
          <option value="">{t("analysis.all")}</option>
          {["company_in_ax", "company_not_in_ax"].map((g) => <option key={g} value={g}>{t(`dashboards.matrix.${g}`)}</option>)}
        </select>
      </label>
      <label>
        {t("analysis.mark.title")}{" "}
        <select value={mark} onChange={(e) => set("mark", e.target.value)}>
          <option value="">{t("analysis.all")}</option>
          <option value="any">{t("analysis.mark.any")}</option>
          <option value="none">{t("analysis.mark.none")}</option>
          {named.map((p) => <option key={p} value={`product:${p}`}>{p}</option>)}
          {CODES.map((c) => <option key={c} value={`status:${c}`}>{t(`cases.codes.${c}`)}</option>)}
        </select>
      </label>
      {/* A column of the files comes from a widget's link: it is shown, and can be taken away. */}
      {Object.keys(route.filters).filter(isColumn).map((key) => (
        <button key={key} type="button" className="secondary" title={t("dashboards.picker.clear", { name: dimension(key) })} onClick={() => set(key, "")}>
          {dimension(key)}: {route.filters[key]} <span aria-hidden="true">✕</span>
        </button>
      ))}
      <button type="button" className="secondary" onClick={() => go({ filters: {} })}>{t("analysis.devices.clear")}</button>
      {category && <p className="muted">{t("analysis.devices.categoryHint")}</p>}
    </div>
  );
}

function Typed({ name, value, onApply }: { name: string; value: string; onApply: (v: string) => void }) {
  const { t } = useTranslation();
  const { text: applied, exact } = typedText(value);
  const [text, setText] = useState(applied);
  useEffect(() => setText(applied), [applied]);
  // Left as it was, a link's exact value stays exact; anything typed matches part of the name.
  const apply = () => { if (text.trim() !== applied) onApply(typedValue(text)); };
  const label = name === "device" ? t("analysis.col.device") : t(`dashboards.dimension.${name}`);
  return (
    <label>
      {exact ? t("analysis.devices.exact", { name: label }) : label}{" "}
      <input type="search" title={t(name === "device" ? "analysis.devices.idHint" : "analysis.devices.typedHint")} value={text} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") apply(); }} onBlur={apply} />
    </label>
  );
}
