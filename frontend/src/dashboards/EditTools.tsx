import { useTranslation } from "react-i18next";

export type Step = { dx?: number; dy?: number; dw?: number; dh?: number };

/** A widget's own controls in edit mode: everything dragging and resizing do, by button, so the
 * layout can be changed with the keyboard. Each button names its widget. */
export function EditTools({ name, onStep, onSettings, settingsId, onDuplicate, onRemove }: {
  name: string; onStep: (step: Step) => void; onSettings?: () => void; settingsId?: string; onDuplicate: () => void; onRemove: () => void;
}) {
  const { t } = useTranslation();
  const buttons: [string, string, Step][] = [
    ["moveLeft", "←", { dx: -1 }], ["moveRight", "→", { dx: 1 }], ["moveUp", "↑", { dy: -1 }], ["moveDown", "↓", { dy: 1 }],
    ["narrower", "⇠", { dw: -1 }], ["wider", "⇢", { dw: 1 }], ["shorter", "⇡", { dh: -1 }], ["taller", "⇣", { dh: 1 }],
  ];
  return (
    <div className="edit-tools" role="toolbar" aria-label={t("dashboards.edit.toolsOf", { name })}>
      {/* On a small widget the buttons wrap and push its own title out of view, so the bar
          names it. Hidden from screen readers: the toolbar's label already says it. */}
      <span className="edit-tools-name" aria-hidden="true">{name}</span>
      {buttons.map(([key, glyph, step]) => (
        <button key={key} type="button" aria-label={t(`dashboards.edit.${key}`, { name })} title={t(`dashboards.edit.${key}`, { name })}
          onClick={() => onStep(step)}>{glyph}</button>
      ))}
      {onSettings && <button type="button" id={settingsId} aria-label={t("dashboards.edit.settingsOf", { name })} onClick={onSettings}>⚙</button>}
      <button type="button" aria-label={t("dashboards.edit.duplicate", { name })} title={t("dashboards.edit.duplicate", { name })} onClick={onDuplicate}>⧉</button>
      <button type="button" aria-label={t("dashboards.edit.remove", { name })} onClick={onRemove}>✕</button>
    </div>
  );
}
