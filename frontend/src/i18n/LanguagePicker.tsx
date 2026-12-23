import { useTranslation } from "react-i18next";
import { LANGUAGES, setLanguage, type Language } from ".";

/** Each language named in itself, so it can be found whatever the current one is. */
const LANGUAGE_NAMES: Record<Language, string> = { el: "Ελληνικά", en: "English" };

/** The language choice, remembered in this browser; used in the account menu and before sign-in. */
export function LanguagePicker({ className }: { className?: string }) {
  const { t, i18n } = useTranslation();
  return (
    <label className={className}>
      {t("frame.user.language")}
      <select value={i18n.language} onChange={(e) => setLanguage(e.target.value as Language)}>
        {LANGUAGES.map((l) => <option key={l} value={l} lang={l}>{LANGUAGE_NAMES[l]}</option>)}
      </select>
    </label>
  );
}
