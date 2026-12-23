import { useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { LanguagePicker } from "../i18n/LanguagePicker";
import { THEMES, applyTheme, storedTheme, type Theme } from "./theme";

type Me = components["schemas"]["Me"];

export function UserMenu({ me, onSignOut }: { me: Me; onSignOut: () => void }) {
  const { t } = useTranslation();
  const [theme, setTheme] = useState<Theme>(storedTheme);

  // Esc closes the menu from anywhere inside it, as people expect of a menu, and puts the focus
  // back on its name so the keyboard isn't left inside a closed menu.
  function closeOnEscape(e: KeyboardEvent<HTMLDetailsElement>) {
    if (e.key !== "Escape" || !e.currentTarget.open) return;
    e.currentTarget.open = false;
    e.currentTarget.querySelector("summary")?.focus();
  }

  return (
    <details className="usermenu" onKeyDown={closeOnEscape}>
      <summary>{me.display_name}</summary>
      <div className="usermenu-body">
        <p className="muted">{me.email}</p>
        <LanguagePicker />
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
