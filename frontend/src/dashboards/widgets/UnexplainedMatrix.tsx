import { useTranslation } from "react-i18next";
import { formatNumber } from "../../i18n/format";
import { FilterLine, MaybeLink, useDrill, type ViewProps } from "./common";

type Cell = { unexplained_group: string | null; unit_status: string; devices: number };
const GROUPS = ["company_in_ax", "company_not_in_ax"] as const;
const STATUSES = ["Active", "Inactive", "not_in_listing"] as const;

/** Unexplained devices by unit status (rows) and whether their company is in AX (columns). A row
 * and each count above zero link to Devices. */
export function UnexplainedMatrix({ widget, data, period, run }: ViewProps) {
  const { t } = useTranslation();
  const drill = useDrill(widget, period, run);
  const cells = (data.rows ?? []) as Cell[];
  const n = (status: string, group: string) =>
    cells.filter((c) => c.unit_status === status && c.unexplained_group === group).reduce((s, c) => s + c.devices, 0);
  const statuses = STATUSES.filter((s) => cells.some((c) => c.unit_status === s));
  return (
    <>
      <h3>{t("dashboards.widget.unexplained_matrix")}</h3>
      <FilterLine widget={widget} />
      {statuses.length === 0 ? <p className="muted">{t("dashboards.chart.noDevices")}</p> : (
        <table className="widget-table">
          <thead>
            <tr>
              <th scope="col">{t("dashboards.dimension.unit_status")}</th>
              {GROUPS.map((g) => <th key={g} scope="col" className="num">{t(`dashboards.matrix.${g}`)}</th>)}
              <th scope="col" className="num">{t("dashboards.matrix.total")}</th>
            </tr>
          </thead>
          <tbody>
            {statuses.map((s) => (
              <tr key={s}>
                <th scope="row"><MaybeLink href={drill({ unit_status: s })}>{t(`dashboards.unit_status.${s}`)}</MaybeLink></th>
                {GROUPS.map((g) => (
                  <td key={g} className="num">
                    <MaybeLink href={n(s, g) > 0 ? drill({ unit_status: s, unexplained_group: g }) : null}
                      label={`${t(`dashboards.unit_status.${s}`)}, ${t(`dashboards.matrix.${g}`)}: ${formatNumber(n(s, g))}`}>
                      {formatNumber(n(s, g))}
                    </MaybeLink>
                  </td>
                ))}
                <td className="num">{formatNumber(cells.filter((c) => c.unit_status === s).reduce((sum, c) => sum + c.devices, 0))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
