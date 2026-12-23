import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { LANGUAGES, setLanguage, type Language } from "../i18n";
import { THEMES, applyTheme, storedTheme, type Theme } from "./theme";

type Me = components["schemas"]["Me"];

/** Each language named in itself, so it can be found whatever the current one is. */
const LANGUAGE_NAMES: Record<Language, string> = { el: "Ελληνικά", en: "English" };

export function UserMenu({ me, onSignOut }: { me: Me; onSignOut: () => void }) {
  const { t, i18n } = useTranslation();
  const [theme, setTheme] = useState<Theme>(storedTheme);

  // So does a click anywhere else on the page.
  const menu = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function outside(e: PointerEvent) {
      if (menu.current?.open && !menu.current.contains(e.target as Node)) menu.current.open = false;
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, []);

  // Esc closes the menu from anywhere inside it, as people expect of a menu, and puts the focus
  // back on its name so the keyboard isn't left inside a closed menu.
  function closeOnEscape(e: KeyboardEvent<HTMLDetailsElement>) {
    if (e.key !== "Escape" || !e.currentTarget.open) return;
    e.currentTarget.open = false;
    e.currentTarget.querySelector("summary")?.focus();
  }

  return (
    <details ref={menu} className="usermenu" onKeyDown={closeOnEscape}>
      <summary>{me.display_name}</summary>
      <div className="usermenu-body">
        <p className="muted">{me.email}</p>
        <label>
          {t("frame.user.language")}
          <select value={i18n.language} onChange={(e) => setLanguage(e.target.value as Language)}>
            {LANGUAGES.map((l) => <option key={l} value={l} lang={l}>{LANGUAGE_NAMES[l]}</option>)}
          </select>
        </label>
        <label>
          {t("frame.user.theme")}
          <select value={theme} onChange={(e) => {
            const next = e.target.value as Theme;
            applyTheme(next);
            setTheme(next);
          }}>
            {THEMES.map((x) => <option key={x} value={x}>{t(`frame.user.themes.${x}`)}</option>)}
          </select>
        </label>
        <button type="button" className="secondary" onClick={onSignOut}>{t("common.signOut")}</button>
      </div>
    </details>
  );
}
