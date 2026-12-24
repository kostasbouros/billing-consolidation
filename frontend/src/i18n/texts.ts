// The texts a language of the screens needs, worked out from the built-in English and Greek
// (ADR 0008). Pure: the server keeps only what was added, by the same keys.
import el from "./el.json";
import en from "./en.json";

type Tree = { [key: string]: string | Tree };
export type Texts = Record<string, string>;
/** `numbers`: for a plural form, some numbers that take it. */
export type SourceText = { key: string; en: string; el: string; numbers?: string };

function flatten(tree: Tree, prefix = ""): Texts {
  return Object.fromEntries(Object.entries(tree).flatMap(([k, v]) =>
    typeof v === "string" ? [[prefix + k, v]] : Object.entries(flatten(v, `${prefix}${k}.`))));
}

const EN = flatten(en);
const EL = flatten(el);

export function placeholders(text: string): string[] {
  return [...new Set([...text.matchAll(/\{\{([^{}]*)\}\}/g)].map((m) => `{{${m[1]!.trim()}}}`))].sort();
}

export function samePlaceholders(a: string, b: string): boolean {
  return placeholders(a).join() === placeholders(b).join();
}

function numbersOf(rules: Intl.PluralRules, form: Intl.LDMLPluralRule): string {
  const tried = [...Array(121).keys(), 1_000_000, 1.5];
  return tried.filter((n) => rules.select(n) === form).slice(0, 3).join(", ");
}

/** Every text the language needs, in screen order. English has two plural forms; a language with
 * more (Polish: one, few, many, other) gets an entry for each, made from the English plural. */
export function sourceTexts(lang: string): SourceText[] {
  const rules = new Intl.PluralRules(lang);
  const forms = rules.resolvedOptions().pluralCategories;
  return Object.keys(EN).flatMap((key): SourceText[] => {
    const base = key.replace(/_(one|other)$/, "");
    if (base === key || !(`${base}_one` in EN) || !(`${base}_other` in EN)) {
      return [{ key, en: EN[key]!, el: EL[key]! }];
    }
    if (key.endsWith("_one")) return []; // its _other lists every form
    return forms.map((form) => {
      const made = `${base}_${form}` in EN ? `${base}_${form}` : key;
      return { key: `${base}_${form}`, en: EN[made]!, el: EL[made]!, numbers: numbersOf(rules, form) };
    });
  });
}

/** The saved texts that still fit the built-in ones: a release may have dropped a text, or
 * changed the values the screen puts into it. */
export function usable(lang: string, saved: Texts): Texts {
  const needed = new Map(sourceTexts(lang).map((s) => [s.key, s.en]));
  return Object.fromEntries(Object.entries(saved).filter(([key, text]) => {
    const source = needed.get(key);
    return source !== undefined && samePlaceholders(source, text);
  }));
}
