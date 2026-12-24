// Greek and English UI strings (plan 7.4, phase-6 spec), plus the languages and corrections an
// Administrator added (ADR 0008). Greek is the default; the user's choice is remembered in this
// browser. The built-in strings come from el.json and en.json; loadTexts() (load.ts) lays the added ones on top.
import i18next, { type i18n } from "i18next";
import { initReactI18next } from "react-i18next";
import el from "./el.json";
import en from "./en.json";
import { usable } from "./texts";

/** The built-in ones. */
export const LANGUAGES = ["el", "en"] as const;
/** A code such as "el", or one an Administrator added, such as "ro". */
export type Language = string;

const STORED = "portal.lang";
const DEFAULT: Language = "el";

let current: i18n | undefined;
let added: Language[] = [];

/** The languages people can choose. */
export function languages(): Language[] {
  return [...LANGUAGES, ...added];
}

/** The language's name, in itself unless another language is given. */
export function languageName(lang: Language, inLanguage: Language = lang): string {
  const name = new Intl.DisplayNames([inLanguage], { type: "language" }).of(lang) ?? lang;
  return name.charAt(0).toLocaleUpperCase(inLanguage) + name.slice(1);
}

function stored(): Language | undefined {
  try {
    const value = localStorage.getItem(STORED);
    return value !== null && languages().includes(value) ? value : undefined;
  } catch {
    return undefined; // storage blocked: use the default
  }
}

/** Sets up the built-in strings; the language is the argument, else the stored choice, else Greek. */
export function initI18n(lang?: Language): i18n {
  added = [];
  const instance = i18next.createInstance();
  void instance.use(initReactI18next).init({
    // Copies, because the added texts are written over them.
    resources: { el: { translation: structuredClone(el) }, en: { translation: structuredClone(en) } },
    lng: lang ?? stored() ?? DEFAULT,
    fallbackLng: "en",
    interpolation: { escapeValue: false }, // React escapes what it renders
    react: { bindI18nStore: "added" }, // redraw if the added texts arrive after the first screen
    initAsync: false,
  });
  current = instance;
  document.documentElement.lang = instance.language;
  return instance;
}

/** Lays the texts the server holds, by language and key, over the built-in ones, and offers the
 * languages among them. */
export function addTexts(texts: Record<string, Record<string, string>>): void {
  const instance = current ?? initI18n();
  added = Object.keys(texts).filter((l) => !(LANGUAGES as readonly string[]).includes(l));
  for (const [lang, saved] of Object.entries(texts)) {
    instance.addResources(lang, "translation", usable(lang, saved));
  }
  const choice = stored();
  if (choice && choice !== instance.language) show(instance, choice);
}

function show(instance: i18n, lang: Language): void {
  void instance.changeLanguage(lang);
  document.documentElement.lang = lang; // so screen readers pronounce the page in its language
}

export function setLanguage(lang: Language): void {
  show(current ?? initI18n(), lang);
  try {
    localStorage.setItem(STORED, lang);
  } catch {
    // storage blocked: the choice lasts for this page only
  }
}

export function currentLanguage(): Language {
  const lang = current?.language;
  return lang !== undefined && languages().includes(lang) ? lang : DEFAULT;
}
