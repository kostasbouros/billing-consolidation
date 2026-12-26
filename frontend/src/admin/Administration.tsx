import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { AuditLog } from "./AuditLog";
import { Distributors } from "./Distributors";
import { Roles } from "./Roles";
import { Settings } from "./Settings";
import { Translations } from "./Translations";
import { Users } from "./Users";

type Me = components["schemas"]["Me"];

/** The administration pages in tab order, each with the permission that opens it. */
export const ADMIN_PAGES = [
  { slug: "users", permission: "users:manage" },
  { slug: "roles", permission: "roles:read" },
  { slug: "settings", permission: "settings:read" },
  { slug: "distributors", permission: "distributors:edit" },
  { slug: "translations", permission: "texts:edit" },
  { slug: "audit", permission: "audit:read" },
] as const;

type Slug = (typeof ADMIN_PAGES)[number]["slug"];

export function canAdminister(me: Me): boolean {
  return ADMIN_PAGES.some((page) => me.permissions.includes(page.permission));
}

/** `path` is the address after "#/admin", e.g. "/users" or "". */
export function Administration({ me, path }: { me: Me; path: string }) {
  const { t } = useTranslation();
  const allowed = ADMIN_PAGES.filter((page) => me.permissions.includes(page.permission));
  const asked = path.replace(/^\//, "").split("/")[0];
  const page = asked ? ADMIN_PAGES.find((p) => p.slug === asked) : allowed[0];

  if (!page || !allowed.includes(page)) {
    return (
      <>
        <h1>{t("admin.noAccess")}</h1>
        <p className="muted">{t("admin.noAccessWhy")}</p>
      </>
    );
  }

  return (
    <>
      <h1>{t("admin.title")}</h1>
      <nav aria-label={t("admin.title")} className="tabs">
        {allowed.map((p) => (
          <a key={p.slug} href={`#/admin/${p.slug}`} aria-current={p === page ? "page" : undefined}>
            {t(`admin.pages.${p.slug}`)}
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
    case "distributors":
      return <Distributors />;
    case "translations":
      return <Translations />;
    case "audit":
      return <AuditLog />;
  }
}
