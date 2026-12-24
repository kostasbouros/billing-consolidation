import { useTranslation } from "react-i18next";
import { languageName, languages, setLanguage } from ".";

/** The language choice, remembered in this browser; used in the account menu and before sign-in. */
export function LanguagePicker({ className }: { className?: string }) {
  const { t, i18n } = useTranslation();
  return (
    <label className={className}>
      {t("frame.user.language")}
      <select value={i18n.language} onChange={(e) => setLanguage(e.target.value)}>
        {/* Each named in itself, so it can be found whatever the current one is. */}
        {languages().map((l) => <option key={l} value={l} lang={l}>{languageName(l)}</option>)}
      </select>
    </label>
  );
}
