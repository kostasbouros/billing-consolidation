import { useTranslation } from "react-i18next";
import { formatDateTime } from "../../i18n/format";
import type { ViewProps } from "./common";

type Source = { source_type: string; ready: number; needs_review: number; warnings: number };

export function ImportStatus({ data }: ViewProps) {
  const { t } = useTranslation();
  const sources = (data.sources ?? []) as Source[];
  const published = data.published_at as string | null;
  const state = (s: Source) => s.ready > 0
    ? (s.warnings > 0 ? t("dashboards.imports.readyWarnings", { count: s.warnings }) : t("dashboards.imports.ready"))
    : s.needs_review > 0 ? t("dashboards.imports.review") : t("dashboards.imports.missing");
  return (
    <>
      <h3>{t("dashboards.widget.import_status")}</h3>
      <ul aria-label={t("dashboards.imports.sources")} className="widget-sources">
        {sources.map((s) => (
          <li key={s.source_type}>{t(`imports.batch.source.${s.source_type}`)}: {state(s)}</li>
        ))}
      </ul>
      <p className="muted">
        {published ? t("dashboards.imports.published", { at: formatDateTime(published) })
          : t("dashboards.imports.notPublished")}
      </p>
    </>
  );
}
