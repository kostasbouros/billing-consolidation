import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { valueName } from "../dashboards/widgets/common";
import { OUTCOMES } from "../dashboards/widgets/OutcomeBar";
import { CODES } from "../cases/CasesScreen";
import { useRoute } from "../route";
import { typedText, typedValue } from "./typed";

/** The dimensions picked from a list; the others are typed. */
const CHOICES: Record<string, readonly string[]> = {
  outcome: OUTCOMES,
  unit_status: ["Active", "Inactive", "not_in_listing"],
  region: ["greece", "international"],
  business_line: ["41", "49"],
};
const TYPED = ["customer", "company", "product", "service"] as const;

/** The device filters, kept in the address: a choice applies at once, typed text on Enter. */
export function FilterBar({ products }: { /** The products set by hand on the loaded devices. */ products: string[] }) {
  const { t } = useTranslation();
  const [route, go] = useRoute();
  const mark = route.filters.mark ?? "";
  // The product being filtered by stays in the list while the devices load.
  const named = [...new Set([...products, ...(mark.startsWith("product:") ? [mark.slice(8)] : [])])].sort();
  const set = (key: string, value: string) => go({ filters: { ...route.filters, [key]: value } });

  return (
    <div className="toolbar filters" role="group" aria-label={t("analysis.devices.filters")}>
      {Object.entries(CHOICES).map(([key, values]) => (
        <label key={key}>
          {t(`dashboards.dimension.${key}`)}{" "}
          <select value={route.filters[key] ?? ""} onChange={(e) => set(key, e.target.value)}>
            <option value="">{t("analysis.all")}</option>
            {values.map((v) => <option key={v} value={v}>{valueName(t, key, v)}</option>)}
          </select>
        </label>
      ))}
      {TYPED.map((key) => <Typed key={key} name={key} value={route.filters[key] ?? ""} onApply={(v) => set(key, v)} />)}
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
      <button type="button" className="secondary" onClick={() => go({ filters: {} })}>{t("analysis.devices.clear")}</button>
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
  const label = t(`dashboards.dimension.${name}`);
  return (
    <label>
      {exact ? t("analysis.devices.exact", { name: label }) : label}{" "}
      <input type="search" title={t("analysis.devices.typedHint")} value={text} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") apply(); }} onBlur={apply} />
    </label>
  );
}
