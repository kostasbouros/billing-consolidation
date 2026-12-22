import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";

type Entry = components["schemas"]["AuditEntry"];
type Filters = { action: string; entity: string; actor: string; from: string; to: string };

const NO_FILTERS: Filters = { action: "", entity: "", actor: "", from: "", to: "" };
const PAGE = 50;

/** "2026-12-05" → "2026-12-05T00:00:00Z", plus `days`. */
function utcDay(date: string, days = 0): string {
  const [y, m, d] = date.split("-").map(Number);
  return new Date(Date.UTC(y!, m! - 1, d! + days)).toISOString().slice(0, 19) + "Z";
}

function query(f: Filters, cursor: string | null) {
  return {
    limit: PAGE,
    ...(f.action && { action: f.action.trim() }),
    ...(f.entity && { entity: f.entity.trim() }),
    ...(f.actor && { actor_id: Number(f.actor) }),
    ...(f.from && { since: utcDay(f.from) }),
    // The "to" day is included, and the API's until is exclusive: send the next midnight.
    ...(f.to && { until: utcDay(f.to, 1) }),
    ...(cursor && { cursor }),
  };
}

const shown = (at: string) => new Date(at).toISOString().slice(0, 19).replace("T", " ");

export function AuditLog() {
  const [draft, setDraft] = useState(NO_FILTERS);
  const [filters, setFilters] = useState(NO_FILTERS);
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (f: Filters, cursor: string | null) => {
    setBusy(true);
    setFailed(false);
    try {
      const { data } = await api.GET("/api/v1/audit-log", { params: { query: query(f, cursor) } });
      if (!data) {
        setFailed(true);
        return;
      }
      setEntries((old) => (cursor && old ? [...old, ...data.items] : data.items));
      setNext(data.next_cursor ?? null);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load(filters, null);
  }, [filters, load]);

  function apply(event: FormEvent) {
    event.preventDefault();
    setEntries(null);
    setOpen(null);
    setFilters({ ...draft });
  }

  const field = (key: keyof Filters) => ({
    value: draft[key],
    onChange: (e: { target: { value: string } }) => setDraft({ ...draft, [key]: e.target.value }),
  });

  return (
    <>
      <h2>Audit log</h2>
      <form aria-label="Filter the audit log" onSubmit={apply} className="panel filters">
        <div className="row">
          <label>Action<input placeholder="user.update" maxLength={100} {...field("action")} /></label>
          <label>Record type<input placeholder="user" maxLength={100} {...field("entity")} /></label>
          <label>User id<input type="number" min={1} {...field("actor")} /></label>
          <label>From (UTC)<input type="date" {...field("from")} /></label>
          <label>To (UTC, included)<input type="date" {...field("to")} /></label>
          <button type="submit" disabled={busy}>Apply</button>
        </div>
      </form>

      {failed && <p role="alert" className="error">The audit log could not be loaded. Try again.</p>}
      {entries === null ? (
        !failed && <p className="muted">Loading the audit log…</p>
      ) : entries.length === 0 ? (
        <p className="muted">No entries match.</p>
      ) : (
        <table aria-label="Audit log" className="grid">
          <thead>
            <tr><th>Time (UTC)</th><th>Who</th><th>Action</th><th>Record</th><th><span className="sr-only">Details</span></th></tr>
          </thead>
          <tbody>
            {entries.map((e) => (
              <AuditRow key={e.id} entry={e} open={open === e.id}
                onToggle={() => setOpen(open === e.id ? null : e.id)} />
            ))}
          </tbody>
        </table>
      )}
      {next && entries && (
        <button type="button" className="secondary" disabled={busy} onClick={() => void load(filters, next)}>
          Older entries
        </button>
      )}
    </>
  );
}

function AuditRow({ entry, open, onToggle }: { entry: Entry; open: boolean; onToggle: () => void }) {
  return (
    <>
      <tr>
        <td>{shown(entry.at)}</td>
        <td>{entry.actor_id === null ? "No one signed in" : `User ${entry.actor_id}`}</td>
        <td><code>{entry.action}</code></td>
        <td>{entry.entity_id === null ? entry.entity : `${entry.entity} ${entry.entity_id}`}</td>
        <td>
          <button type="button" className="link" aria-expanded={open} aria-label={`Details of entry ${entry.id}`}
            onClick={onToggle}>
            Details
          </button>
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={5}>
            <section aria-label={`Entry ${entry.id}`} className="panel">
              <div className="sides">
                <Side label="Before" value={entry.before} empty="Nothing (the record did not exist)" />
                <Side label="After" value={entry.after} empty="Nothing (the record was removed)" />
              </div>
              <p className="muted">
                From {entry.ip ?? "an unknown address"}
                {entry.user_agent ? `, ${entry.user_agent}` : ""}
              </p>
            </section>
          </td>
        </tr>
      )}
    </>
  );
}

function Side({ label, value, empty }: { label: string; value: unknown; empty: string }) {
  return (
    <div>
      <h3>{label}</h3>
      <pre aria-label={label}>{value == null ? empty : JSON.stringify(value, null, 2)}</pre>
    </div>
  );
}
