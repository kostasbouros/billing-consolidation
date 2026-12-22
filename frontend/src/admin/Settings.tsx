import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { problemTitle } from "./problem";

type Setting = components["schemas"]["SettingOut"];

export function Settings({ canEdit }: { canEdit: boolean }) {
  const [settings, setSettings] = useState<Setting[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    api.GET("/api/v1/settings").then(
      ({ data }) => (data ? setSettings(data) : setFailed(true)),
      () => setFailed(true),
    );
  }, []);

  if (failed) return <p role="alert" className="error">The settings could not be loaded. Reload to try again.</p>;
  if (!settings) return <p className="muted">Loading settings…</p>;

  return (
    <>
      <h2>Settings</h2>
      {settings.length === 0 ? (
        <p className="muted">There are no settings.</p>
      ) : (
        <div className="settings">
          {settings.map((s) => <SettingForm key={s.key} initial={s} canEdit={canEdit} />)}
        </div>
      )}
    </>
  );
}

function SettingForm({ initial, canEdit }: { initial: Setting; canEdit: boolean }) {
  const [setting, setSetting] = useState(initial);
  const [text, setText] = useState(String(initial.value));
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const id = `setting-${setting.key}`;

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const { data, error: problem, response } = await api.PATCH("/api/v1/settings/{key}", {
        params: { path: { key: setting.key }, header: { "if-match": setting.etag } },
        body: { value: Number(text) },
      });
      if (data) {
        setSetting(data);
        setText(String(data.value));
        setSaved(true);
      } else if (response.status === 412) {
        const fresh = await api.GET("/api/v1/settings/{key}", { params: { path: { key: setting.key } } });
        if (fresh.data) {
          setSetting(fresh.data);
          setText(String(fresh.data.value));
        }
        setError("Someone else changed this setting meanwhile. It now shows their value; change it again if you still need to.");
      } else setError(problemTitle(problem, "The setting was not saved, try again"));
    } catch {
      setError("Cannot reach the API, try again");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form aria-label={setting.key} onSubmit={save} className="panel">
      <label htmlFor={id}>{setting.description}</label>
      <div className="row">
        <input id={id} type="number" required readOnly={!canEdit} min={setting.minimum}
          max={setting.maximum} step={setting.decimals ? 10 ** -setting.decimals : 1}
          aria-describedby={`${id}-range`} value={text}
          onChange={(e) => { setText(e.target.value); setSaved(false); }} />
        {canEdit && <button type="submit" disabled={busy}>Save</button>}
        {saved && <span role="status">Saved</span>}
      </div>
      <p id={`${id}-range`} className="muted">From {setting.minimum} to {setting.maximum}</p>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  );
}
