import { useTranslation } from "react-i18next";

/** A widget's own controls in edit mode. Moving and resizing are the grid's (DashboardGrid). */
export function EditTools({ name, onSettings, settingsId, onDuplicate, onRemove }: {
  name: string; onSettings?: () => void; settingsId?: string; onDuplicate: () => void; onRemove: () => void;
}) {
  const { t } = useTranslation();
  const button = (key: string, glyph: string, onClick: () => void, id?: string) => {
    const label = t(`dashboards.edit.${key}`, { name });
    return <button type="button" className="secondary" id={id} aria-label={label} title={label} onClick={onClick}>{glyph}</button>;
  };
  return (
    <div className="edit-tools" role="toolbar" aria-label={t("dashboards.edit.toolsOf", { name })}>
      {/* Stands in for the widget's own title, also while it loads. Hidden from screen readers: the
          toolbar's label already says it. */}
      <span className="edit-tools-name" aria-hidden="true">{name}</span>
      <span className="edit-tools-buttons">
        {onSettings && button("settingsOf", "⚙", onSettings, settingsId)}
        {button("duplicate", "⧉", onDuplicate)}
        {button("remove", "✕", onRemove)}
      </span>
    </div>
  );
}
