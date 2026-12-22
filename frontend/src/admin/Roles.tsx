import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";

type Role = components["schemas"]["RoleOut"];
type Permission = components["schemas"]["PermissionOut"];

/** Read-only: roles and their permissions are fixed in code (phase-5 spec). */
export function Roles() {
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

  if (failed) return <p role="alert" className="error">The roles could not be loaded. Reload to try again.</p>;
  if (!data) return <p className="muted">Loading roles…</p>;

  return (
    <>
      <h2>Roles</h2>
      <p className="muted">Roles and their permissions are fixed. Assign roles to people on the Users page.</p>
      <table aria-label="Permissions by role" className="grid matrix">
        <thead>
          <tr>
            <th scope="col">Permission</th>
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
                    <><span aria-hidden="true">✓</span><span className="sr-only">Yes</span></>
                  ) : (
                    <span className="sr-only">No</span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
