// Light, dark, or whatever the operating system prefers (the default). The stylesheet reads
// data-theme on <html>; without it the prefers-color-scheme media query decides.
export const THEMES = ["system", "light", "dark"] as const;
export type Theme = (typeof THEMES)[number];

const STORED = "portal.theme";

export function storedTheme(): Theme {
  try {
    const value = localStorage.getItem(STORED);
    return THEMES.includes(value as Theme) ? (value as Theme) : "system";
  } catch {
    return "system"; // storage blocked
  }
}

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "system") delete root.dataset.theme;
  else root.dataset.theme = theme;
  try {
    localStorage.setItem(STORED, theme);
  } catch {
    // storage blocked: the choice lasts for this page only
  }
}
