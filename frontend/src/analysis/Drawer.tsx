import { useEffect, useId, useRef, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

/** A side panel in the page for one row's details. Esc or Close shuts it, and focus goes back
 * to where it was when the panel opened. `side` is a narrow one the page moves aside for. */
export function Drawer({ title, onClose, children, side = false }: {
  title: string; onClose: () => void; children: ReactNode; side?: boolean;
}) {
  const { t } = useTranslation();
  const id = useId();
  const panel = useRef<HTMLElement>(null);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    panel.current?.focus();
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") { e.preventDefault(); close.current(); }
    }
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      if (opener?.isConnected) opener.focus();
    };
  }, []);

  return (
    <aside ref={panel} role="dialog" aria-labelledby={id} tabIndex={-1} className={side ? "drawer side" : "drawer"}>
      <header>
        <h2 id={id}>{title}</h2>
        <button type="button" className="secondary" onClick={onClose}>{t("analysis.drawer.close")}</button>
      </header>
      {children}
    </aside>
  );
}
