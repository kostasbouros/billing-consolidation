import { useLayoutEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import type { components } from "../api/schema";
import { CATEGORIES } from "./RuleEditor";

export type Category = components["schemas"]["CategoryIo"];

const MAX_CATEGORIES = 50;
const MAX_NAME = 80;

/** A key for a new category. Not randomUUID: browsers offer that over HTTPS only. */
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

/** The categories users made, in the order they are tried; without onChange, only shown.
 * ruleCounts: how many rules of the draft each one has, by key. */
export function CategoryList({ categories, ruleCounts, onChange }: {
  categories: Category[]; ruleCounts: Record<string, number>; onChange?: (categories: Category[]) => void;
}) {
  const { t, i18n } = useTranslation();
  const set = (i: number, change: Partial<Category>) => onChange?.(categories.map((c, j) => (j === i ? { ...c, ...change } : c)));
  // The button that moved a row. At the top or bottom it is switched off, and the row's other one
  // takes the focus, so that a keyboard user does not lose their place.
  const pressed = useRef<HTMLButtonElement | null>(null);
  useLayoutEffect(() => {
    const button = pressed.current;
    pressed.current = null;
    if (button?.disabled) button.closest("td")?.querySelector<HTMLButtonElement>("button[data-move]:enabled")?.focus();
    else button?.focus();
  }, [categories]);
  const move = (i: number, by: 1 | -1, button: HTMLButtonElement) => {
    pressed.current = button;
    const next = [...categories];
    [next[i], next[i + by]] = [next[i + by]!, next[i]!];
    onChange?.(next);
  };
  const add = () => onChange?.([...categories, { key: newKey(), name_el: "", name_en: "" }]);

  return (
    <section className="own-categories" aria-label={t("rules.own.title")}>
      <h2>{t("rules.own.title")}</h2>
      <p className="muted">{t("rules.own.builtIn", { names: CATEGORIES.map((c) => t(`rules.categories.${c}`)).join(", ") })}</p>
      {onChange && <p className="muted">{t("rules.own.hint")}</p>}
      {categories.length > 0 && (
        <TableBox label={t("rules.own.title")}><table className="grid" aria-label={t("rules.own.title")}>
          <thead>
            <tr>
              <th scope="col" className="num">{t("rules.own.order")}</th>
              <th scope="col">{t("rules.own.greek")}</th>
              <th scope="col">{t("rules.own.english")}</th>
              <th scope="col">{t("rules.own.rules")}</th>
              {onChange && <th scope="col"><span className="sr-only">{t("rules.own.actions")}</span></th>}
            </tr>
          </thead>
          <tbody>
            {categories.map((c, i) => {
              const n = i + 1;
              const name = (i18n.language === "el" ? c.name_el : c.name_en) || String(n);
              const rules = ruleCounts[c.key] ?? 0;
              return (
                <tr key={c.key}>
                  <td className="num">{n}</td>
                  {onChange ? (
                    <>
                      <td><input aria-label={t("rules.own.greekOf", { n })} value={c.name_el} required maxLength={MAX_NAME} onChange={(e) => set(i, { name_el: e.target.value })} /></td>
                      <td><input aria-label={t("rules.own.englishOf", { n })} value={c.name_en} required maxLength={MAX_NAME} onChange={(e) => set(i, { name_en: e.target.value })} /></td>
                    </>
                  ) : <><td>{c.name_el}</td><td>{c.name_en}</td></>}
                  <td>{t(onChange && rules > 0 ? "rules.own.countKept" : "rules.own.count", { count: rules })}</td>
                  {onChange && (
                    <td className="row-actions">
                      <button type="button" className="link" data-move disabled={i === 0} aria-label={t("rules.own.upOf", { name })} onClick={(e) => move(i, -1, e.currentTarget)}>{t("rules.own.up")}</button>
                      <button type="button" className="link" data-move disabled={i === categories.length - 1} aria-label={t("rules.own.downOf", { name })} onClick={(e) => move(i, 1, e.currentTarget)}>{t("rules.own.down")}</button>
                      <button type="button" className="link" disabled={rules > 0} aria-label={t("rules.own.deleteOf", { name })} onClick={() => onChange(categories.filter((_, j) => j !== i))}>{t("rules.own.delete")}</button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table></TableBox>
      )}
      {categories.length === 0 && <p className="muted">{t("rules.own.none")}</p>}
      {onChange && categories.length < MAX_CATEGORIES && <button type="button" className="secondary" onClick={add}>{t("rules.own.add")}</button>}
    </section>
  );
}
