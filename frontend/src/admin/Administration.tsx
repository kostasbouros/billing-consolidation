import type { components } from "../api/schema";
import { Roles } from "./Roles";
import { Settings } from "./Settings";
import { Users } from "./Users";

type Me = components["schemas"]["Me"];

/** The administration pages in tab order, each with the permission that opens it. */
export const ADMIN_PAGES = [
  { slug: "users", label: "Users", permission: "users:manage" },
  { slug: "roles", label: "Roles", permission: "roles:read" },
  { slug: "settings", label: "Settings", permission: "settings:read" },
  { slug: "audit", label: "Audit log", permission: "audit:read" },
] as const;

type Slug = (typeof ADMIN_PAGES)[number]["slug"];

export function canAdminister(me: Me): boolean {
  return ADMIN_PAGES.some((page) => me.permissions.includes(page.permission));
}

/** `path` is the address after "#/admin", e.g. "/users" or "". */
export function Administration({ me, path }: { me: Me; path: string }) {
  const allowed = ADMIN_PAGES.filter((page) => me.permissions.includes(page.permission));
  const asked = path.replace(/^\//, "").split("/")[0];
  const page = asked ? ADMIN_PAGES.find((p) => p.slug === asked) : allowed[0];

  if (!page || !allowed.includes(page)) {
    return (
      <>
        <h1>No access</h1>
        <p className="muted">Your role does not include this page. Ask an administrator if you need it.</p>
      </>
    );
  }

  return (
    <>
      <h1>Administration</h1>
      <nav aria-label="Administration" className="tabs">
        {allowed.map((p) => (
          <a key={p.slug} href={`#/admin/${p.slug}`} aria-current={p === page ? "page" : undefined}>
            {p.label}
          </a>
        ))}
      </nav>
      <AdminPage slug={page.slug} me={me} />
    </>
  );
}

function AdminPage({ slug, me }: { slug: Slug; me: Me }) {
  switch (slug) {
    case "users":
      return <Users />;
    case "roles":
      return <Roles />;
    case "settings":
      return <Settings canEdit={me.permissions.includes("settings:edit")} />;
    default:
      return <p className="muted">This page arrives in the next change.</p>;
  }
}
