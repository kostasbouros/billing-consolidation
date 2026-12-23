import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import { api } from "../api/client";
import type { components } from "../api/schema";

type Role = components["schemas"]["RoleOut"];
type Permission = components["schemas"]["PermissionOut"];

/** Read-only: roles and their permissions are fixed in code (phase-5 spec). */
export function Roles() {
  const { t } = useTranslation();
  const [data, setData] = useState<{ roles: Role[]; permissions: Permission[] } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    Promise.all([api.GET("/api/v1/roles"), api.GET("/api/v1/permissions")]).then(
      ([roles, permissions]) => {
        if (roles.data && permissions.data) setData({ roles: roles.data, permissions: permissions.data });
        else setFailed(true);
      },
      () => setFailed(true),
    );
  }, []);

  if (failed) return <p role="alert" className="error">{t("admin.roles.failed")}</p>;
  if (!data) return <p className="muted">{t("admin.roles.loading")}</p>;

  return (
    <>
      <h2>{t("admin.pages.roles")}</h2>
      <p className="muted">{t("admin.roles.fixed")}</p>
      <TableBox label={t("admin.roles.matrix")} tall><table aria-label={t("admin.roles.matrix")} className="grid matrix">
        <thead>
          <tr>
            <th scope="col">{t("admin.roles.permission")}</th>
            {data.roles.map((r) => <th key={r.code} scope="col">{r.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {data.permissions.map((p) => (
            <tr key={p.code}>
              <th scope="row">{p.description}<code className="muted">{p.code}</code></th>
              {data.roles.map((r) => (
                <td key={r.code}>
                  {r.permissions.includes(p.code) ? (
                    <><span aria-hidden="true">✓</span><span className="sr-only">{t("common.yes")}</span></>
                  ) : (
                    <span className="sr-only">{t("common.no")}</span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table></TableBox>
    </>
  );
}
