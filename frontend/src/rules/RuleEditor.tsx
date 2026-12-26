import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Language } from "../i18n";
import { formatPeriod } from "../i18n/format";
import { useDistributorNames } from "../imports/DistributorNames";
import { regionsOf } from "../imports/distributors";
import type { Category } from "./CategoryList";

export type Rule = components["schemas"]["RuleIo"];
export type Condition = components["schemas"]["ConditionIo"];

export const CATEGORIES = ["disregard", "routes", "template", "standby", "once"] as const;
const MAX_CONDITIONS = 10;
/** Where the server finds a field's values (filter-values); null: they are known without asking. */
const DIMENSION: Record<Condition["field"], string | null> = {
  "3dt_company": "company", customer: "customer", product: "product", ax_product: "ax.product",
  service: "service", unit_group: "unit.unit_group", tags: "unit.tags", unit_status: null,
  distributor_region: null,
};
const FIELDS = Object.keys(DIMENSION) as Condition["field"][];
const STATUSES = ["Active", "Inactive"];

export const blankRule = (): Rule =>
  ({ category: "routes", applies_to: "all", conditions: [blankCondition()], valid_from: null, valid_to: null, note: null });
const blankCondition = (): Condition => ({ field: "3dt_company", op: "contains", value: "" });

/** The value of an own category in the category list; the built-in ones are their own value. */
const OWN = "own:";

/** One rule of the draft, as a table row. categories: those users made. run: the published run whose
 * values are suggested. */
export function RuleEditor({ rule, n, categories, run, onChange, onRemove }: {
  rule: Rule; n: number; categories: Category[]; run: number | undefined; onChange: (rule: Rule) => void; onRemove: () => void;
}) {
  const { t, i18n } = useTranslation();
  const month = (word: string, m: string | null | undefined) => (m ? `${word} ${formatPeriod(m, i18n.language as Language)}` : "");
  const when = [month(t("rules.from"), rule.valid_from), month(t("rules.to"), rule.valid_to)].filter(Boolean).join(" ") || t("rules.always");
  const disregard = rule.category === "disregard"; // dropped by name, before a device has any other field
  const set = (change: Partial<Rule>) => onChange({ ...rule, ...change });
  const setCondition = (i: number, c: Condition) =>
    set({ conditions: rule.conditions.map((old, j) => (j === i ? c : old)) });

  /** The conditions before the rule became a disregarded company, which holds one exact name. */
  const before = useRef<Condition[] | null>(null);
  const isCompany = (c: Condition) => c.field === "3dt_company";

  /** Them again, with the company's name as it is now. */
  function restored(): Condition[] {
    const kept = before.current;
    before.current = null;
    if (!disregard || !kept) return rule.conditions;
    const company = kept.findIndex(isCompany);
    return kept.map((c, i) => (i === company ? { ...c, value: rule.conditions[0]?.value ?? c.value } : c));
  }

  function setCategory(value: string) {
    if (value === "disregard") {
      before.current = rule.conditions;
      const name = rule.conditions.find(isCompany)?.value ?? "";
      return set({ category: "disregard", own_category: null, applies_to: "all", conditions: [{ field: "3dt_company", op: "is", value: name }] });
    }
    const conditions = restored();
    if (value.startsWith(OWN)) return set({ category: "own", own_category: value.slice(OWN.length), conditions });
    set({ category: value as Rule["category"], own_category: null, applies_to: "all", conditions });
  }

  return (
    <tr>
      <td>
        <select aria-label={t("rules.categoryOf", { n })} value={rule.category === "own" ? OWN + rule.own_category : rule.category}
          onChange={(e) => setCategory(e.target.value)}>
          {CATEGORIES.map((c) => <option key={c} value={c}>{t(`rules.categories.${c}`)}</option>)}
          {categories.map((c, i) => (
            <option key={c.key} value={OWN + c.key}>{(i18n.language === "el" ? c.name_el : c.name_en) || t("rules.own.unnamed", { n: i + 1 })}</option>
          ))}
        </select>
        {rule.category === "own" && (
          <select className="applies-to" aria-label={t("rules.appliesOf", { n })} value={rule.applies_to}
            onChange={(e) => set({ applies_to: e.target.value as Rule["applies_to"] })}>
            {(["all", "no_match", "td_only"] as const).map((a) => <option key={a} value={a}>{t(`rules.applies.${a}`)}</option>)}
          </select>
        )}
      </td>
      <td className="conditions">
        {rule.conditions.map((c, i) => (
          <ConditionEditor key={i} condition={c} fixed={disregard} billed={rule.category === "own"} label={{ c: i + 1, n }} run={run}
            onChange={(next) => setCondition(i, next)}
            onRemove={rule.conditions.length > 1 ? () => set({ conditions: rule.conditions.filter((_, j) => j !== i) }) : undefined} />
        ))}
        {disregard && <p className="muted">{t("rules.disregardHint")}</p>}
        {!disregard && rule.conditions.length < MAX_CONDITIONS && (
          <button type="button" className="link" aria-label={t("rules.addConditionOf", { n })}
            onClick={() => set({ conditions: [...rule.conditions, blankCondition()] })}>{t("rules.addCondition")}</button>
        )}
      </td>
      <td>
        <details className="when">
          <summary>{[when, rule.note].filter(Boolean).join(" · ")}</summary>
          <label>{t("rules.from")} <input type="month" aria-label={t("rules.fromOf", { n })} value={rule.valid_from ?? ""}
            onChange={(e) => set({ valid_from: e.target.value || null })} /></label>
          <label>{t("rules.to")} <input type="month" aria-label={t("rules.toOf", { n })} value={rule.valid_to ?? ""}
            onChange={(e) => set({ valid_to: e.target.value || null })} /></label>
          <label>{t("rules.note")} <input aria-label={t("rules.noteOf", { n })} value={rule.note ?? ""}
            onChange={(e) => set({ note: e.target.value || null })} /></label>
        </details>
      </td>
      <td>
        <button type="button" className="link" aria-label={t("rules.removeOf", { n })} onClick={onRemove}>{t("rules.remove")}</button>
      </td>
    </tr>
  );
}

function ConditionEditor({ condition, fixed, billed, label, run, onChange, onRemove }: {
  condition: Condition; fixed: boolean; /** The rule also reaches devices that AX bills. */ billed: boolean; label: { c: number; n: number }; run: number | undefined;
  onChange: (c: Condition) => void; onRemove?: () => void;
}) {
  const { t } = useTranslation();
  const [near, setNear] = useState(false); // the box was entered: only then are values looked up
  const suggestions = useSuggestions(condition.field, condition.value, near ? run : undefined);
  const list = useId();
  // A built-in category only reaches devices that AX does not bill, so none has an AX product.
  const fields: Condition["field"][] = fixed ? ["3dt_company"] : FIELDS.filter((f) => billed || f !== "ax_product" || condition.field === f);
  const ops: Condition["op"][] = fixed ? ["is"] : ["is", "contains", "starts_with"];
  if (!fixed && condition.field === "3dt_company") ops.push("pattern");

  function setField(field: Condition["field"]) {
    const op = condition.op === "pattern" && field !== "3dt_company" ? "is" : condition.op;
    onChange({ ...condition, field, op });
  }

  return (
    <div className="condition">
      <select aria-label={t("rules.fieldOf", label)} value={condition.field}
        onChange={(e) => setField(e.target.value as Condition["field"])}>
        {fields.map((f) => <option key={f} value={f}>{t(`rules.fields.${f}`)}</option>)}
      </select>
      <select aria-label={t("rules.opOf", label)} value={condition.op}
        onChange={(e) => onChange({ ...condition, op: e.target.value as Condition["op"] })}>
        {ops.map((o) => <option key={o} value={o}>{t(`rules.ops.${o}`)}</option>)}
      </select>
      <input aria-label={t("rules.valueOf", label)} value={condition.value} required maxLength={500} list={list}
        onFocus={() => setNear(true)} onChange={(e) => onChange({ ...condition, value: e.target.value })} />
      <datalist id={list}>{suggestions.map((v) => <option key={v} value={v} />)}</datalist>
      {onRemove && (
        <button type="button" className="link" aria-label={t("rules.removeConditionOf", label)} onClick={onRemove}>{t("rules.remove")}</button>
      )}
    </div>
  );
}

/** Values of the field in that run that hold the text typed; only a help, so a failure gives none. */
function useSuggestions(field: Condition["field"], text: string, run: number | undefined): string[] {
  const [found, setFound] = useState<string[]>([]);
  const { known } = useDistributorNames();
  const dimension = DIMENSION[field];
  useEffect(() => {
    setFound([]);
    if (dimension === null || run === undefined) return;
    let live = true;
    const wait = setTimeout(() => {
      api.POST("/api/v1/runs/{run_id}/filter-values", { params: { path: { run_id: run } }, body: { dimension, search: text } })
        .then(({ data }) => { if (live && data) setFound([...new Set(data.values.map((v) => v.label))]); })
        .catch(() => undefined);
    }, 300);
    return () => { live = false; clearTimeout(wait); };
  }, [dimension, text, run]);
  if (field === "distributor_region") return regionsOf(known);
  return dimension === null ? STATUSES : found;
}
