// Greek and English UI strings (plan 7.4, phase-6 spec). Greek is the default; the user's choice
// is remembered in this browser. Every string a screen shows comes from el.json and en.json.
import i18next, { type i18n } from "i18next";
import { initReactI18next } from "react-i18next";
import el from "./el.json";
import en from "./en.json";

export const LANGUAGES = ["el", "en"] as const;
export type Language = (typeof LANGUAGES)[number];

const STORED = "portal.lang";
const DEFAULT: Language = "el";

let current: i18n | undefined;

function isLanguage(value: unknown): value is Language {
  return LANGUAGES.includes(value as Language);
}

function stored(): Language | undefined {
  try {
    const value = localStorage.getItem(STORED);
    return isLanguage(value) ? value : undefined;
  } catch {
    return undefined; // storage blocked: use the default
  }
}

/** Sets up the strings; the language is the argument, else the stored choice, else Greek. */
export function initI18n(lang?: Language): i18n {
  const instance = i18next.createInstance();
  void instance.use(initReactI18next).init({
    resources: { el: { translation: el }, en: { translation: en } },
    lng: lang ?? stored() ?? DEFAULT,
    fallbackLng: "en",
    interpolation: { escapeValue: false }, // React escapes what it renders
    initAsync: false,
  });
  current = instance;
  document.documentElement.lang = instance.language;
  return instance;
}

export function setLanguage(lang: Language): void {
  void (current ?? initI18n()).changeLanguage(lang);
  document.documentElement.lang = lang; // so screen readers pronounce the page in its language
  try {
    localStorage.setItem(STORED, lang);
  } catch {
    // storage blocked: the choice lasts for this page only
  }
}

export function currentLanguage(): Language {
  const lang = current?.language;
  return isLanguage(lang) ? lang : DEFAULT;
}
