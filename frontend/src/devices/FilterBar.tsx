import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { valueName } from "../dashboards/widgets/common";
import { OUTCOMES } from "../dashboards/widgets/OutcomeBar";
import { useRoute } from "../route";

/** The dimensions picked from a list; the others are typed. */
const CHOICES: Record<string, readonly string[]> = {
  outcome: OUTCOMES,
  unit_status: ["Active", "Inactive", "not_in_listing"],
  region: ["greece", "international"],
  business_line: ["41", "49"],
};
const TYPED = ["customer", "company", "product", "service"] as const;

/** The device filters, kept in the address: a choice applies at once, typed text on Enter. */
export function FilterBar() {
  const { t } = useTranslation();
  const [route, go] = useRoute();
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
      <button type="button" onClick={() => go({ filters: {} })}>{t("analysis.devices.clear")}</button>
    </div>
  );
}

function Typed({ name, value, onApply }: { name: string; value: string; onApply: (v: string) => void }) {
  const { t } = useTranslation();
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <label>
      {t(`dashboards.dimension.${name}`)}{" "}
      <input type="search" value={text} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") onApply(text.trim()); }} onBlur={() => { if (text.trim() !== value) onApply(text.trim()); }} />
    </label>
  );
}
