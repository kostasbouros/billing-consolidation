import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { problemTitle } from "./problem";

type User = components["schemas"]["UserOut"];
type Role = components["schemas"]["RoleOut"];

export function Users() {
  const [users, setUsers] = useState<User[] | null>(null);
  const [roles, setRoles] = useState<Role[]>([]);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const { data } = await api.GET("/api/v1/users");
      if (data) setUsers(data);
      else setFailed(true);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    void load();
    api.GET("/api/v1/roles").then(({ data }) => data && setRoles(data), () => undefined);
  }, [load]);

  const roleName = (code: string) => roles.find((r) => r.code === code)?.name ?? code;
  const replace = (user: User) => setUsers((list) => list?.map((u) => (u.id === user.id ? user : u)) ?? null);

  return (
    <>
      <h2>Users</h2>
      {failed ? (
        <p role="alert" className="error">The users could not be loaded. Reload to try again.</p>
      ) : users === null ? (
        <p className="muted">Loading users…</p>
      ) : users.length === 0 ? (
        <p className="muted">No users yet.</p>
      ) : (
        <table aria-label="Users" className="grid">
          <thead>
            <tr><th>Name</th><th>E-mail</th><th>Roles</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <UserRow key={user.id} user={user} roles={roles} roleName={roleName}
                open={open === user.id} onToggle={() => setOpen(open === user.id ? null : user.id)}
                onChanged={replace} onDeactivated={load} />
            ))}
          </tbody>
        </table>
      )}
      <AddUser roles={roles} onAdded={load} />
    </>
  );
}

function UserRow(props: {
  user: User;
  roles: Role[];
  roleName: (code: string) => string;
  open: boolean;
  onToggle: () => void;
  onChanged: (user: User) => void;
  onDeactivated: () => Promise<void>;
}) {
  const { user, roleName } = props;
  return (
    <>
      <tr>
        <td>{user.display_name}</td>
        <td>{user.email}</td>
        <td>{user.roles.length ? user.roles.map(roleName).join(", ") : "None"}</td>
        <td>{user.is_active ? "Active" : "Inactive"}</td>
        <td>
          <button type="button" className="link" aria-expanded={props.open} onClick={props.onToggle}>
            Manage {user.display_name}
          </button>
        </td>
      </tr>
      {props.open && (
        <tr>
          <td colSpan={5}>
            <UserPanel user={user} roles={props.roles} onChanged={props.onChanged}
              onDeactivated={props.onDeactivated} />
          </td>
        </tr>
      )}
    </>
  );
}

function UserPanel({ user, roles, onChanged, onDeactivated }: {
  user: User;
  roles: Role[];
  onChanged: (user: User) => void;
  onDeactivated: () => Promise<void>;
}) {
  const [name, setName] = useState(user.display_name);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [link, setLink] = useState<{ url: string; expires_at: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const path = { params: { path: { user_id: user.id } } };

  async function act(call: () => Promise<{ data?: unknown; error?: unknown; response: Response }>,
    done: (data: unknown) => void | Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem, response } = await call();
      if (response.ok) await done(data);
      else setError(problemTitle(problem, "The change was not saved, try again"));
    } catch {
      setError("Cannot reach the API, try again");
    } finally {
      setBusy(false);
    }
  }

  const saveName = (event: FormEvent) => {
    event.preventDefault();
    void act(() => api.PATCH("/api/v1/users/{user_id}", { ...path, body: { display_name: name } }),
      (data) => onChanged(data as User));
  };
  const toggleRole = (code: string, has: boolean) =>
    void act(
      () => has
        ? api.DELETE("/api/v1/users/{user_id}/roles/{role}", {
          params: { path: { user_id: user.id, role: code } },
        })
        : api.POST("/api/v1/users/{user_id}/roles", { ...path, body: { role: code } }),
      (data) => onChanged(data as User),
    );

  return (
    <section aria-label={user.display_name} className="panel">
      <form onSubmit={saveName} className="row">
        <label>
          Name
          <input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <button type="submit" disabled={busy}>Save name</button>
      </form>

      <fieldset>
        <legend>Roles</legend>
        {roles.map((role) => {
          const has = user.roles.includes(role.code);
          return (
            <label key={role.code} className="check">
              <input type="checkbox" checked={has} disabled={busy}
                onChange={() => toggleRole(role.code, has)} />
              {role.name}
            </label>
          );
        })}
      </fieldset>

      <div className="row">
        {!user.is_active ? (
          <button type="button" disabled={busy} onClick={() => void act(
            () => api.PATCH("/api/v1/users/{user_id}", { ...path, body: { is_active: true } }),
            (data) => onChanged(data as User))}>
            Reactivate
          </button>
        ) : confirming ? (
          <>
            <button type="button" className="danger" disabled={busy} onClick={() => void act(
              () => api.DELETE("/api/v1/users/{user_id}", path), () => onDeactivated())}>
              Yes, deactivate {user.display_name}
            </button>
            <button type="button" className="link" onClick={() => setConfirming(false)}>Cancel</button>
          </>
        ) : (
          <button type="button" className="secondary" onClick={() => setConfirming(true)}>Deactivate</button>
        )}
        <button type="button" className="secondary" disabled={busy} onClick={() => void act(
          () => api.POST("/api/v1/users/{user_id}/reset-link", path),
          (data) => { setLink(data as { url: string; expires_at: string }); setCopied(false); })}>
          Create a set-password link
        </button>
      </div>

      {link && (
        <div className="once">
          <label>
            Set-password link
            <input readOnly value={link.url} onFocus={(e) => e.target.select()} />
          </label>
          <button type="button" onClick={() => {
            void navigator.clipboard.writeText(link.url).then(() => setCopied(true));
          }}>Copy link</button>
          {copied && <span role="status">Copied</span>}
          <p className="muted">
            Shown only now. It works once, until {new Date(link.expires_at).toLocaleString()}.
            Send it to {user.display_name} yourself.
          </p>
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}

function AddUser({ roles, onAdded }: { roles: Role[]; onAdded: () => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { error: problem, response } = await api.POST("/api/v1/users", {
        body: { email, display_name: name, roles: chosen },
      });
      if (response.ok) {
        setEmail("");
        setName("");
        setChosen([]);
        await onAdded();
      } else setError(problemTitle(problem, "The user was not added, try again"));
    } catch {
      setError("Cannot reach the API, try again");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form aria-label="Add a user" onSubmit={submit} className="panel">
      <h3>Add a user</h3>
      <div className="row">
        <label>
          E-mail
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          Name
          <input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
      </div>
      <fieldset>
        <legend>Roles</legend>
        {roles.map((role) => (
          <label key={role.code} className="check">
            <input type="checkbox" checked={chosen.includes(role.code)} onChange={() =>
              setChosen((c) => (c.includes(role.code) ? c.filter((x) => x !== role.code) : [...c, role.code]))} />
            {role.name}
          </label>
        ))}
      </fieldset>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" disabled={busy}>Add user</button>
    </form>
  );
}
