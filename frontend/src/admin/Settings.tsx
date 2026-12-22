import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { problemTitle } from "./problem";

type Setting = components["schemas"]["SettingOut"];

export function Settings({ canEdit }: { canEdit: boolean }) {
  const { t } = useTranslation();
  const [settings, setSettings] = useState<Setting[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    api.GET("/api/v1/settings").then(
      ({ data }) => (data ? setSettings(data) : setFailed(true)),
      () => setFailed(true),
    );
  }, []);

  if (failed) return <p role="alert" className="error">{t("admin.settings.failed")}</p>;
  if (!settings) return <p className="muted">{t("admin.settings.loading")}</p>;

  return (
    <>
      <h2>{t("admin.pages.settings")}</h2>
      {settings.length === 0 ? (
        <p className="muted">{t("admin.settings.none")}</p>
      ) : (
        <div className="settings">
          {settings.map((s) => <SettingForm key={s.key} initial={s} canEdit={canEdit} />)}
        </div>
      )}
    </>
  );
}

function SettingForm({ initial, canEdit }: { initial: Setting; canEdit: boolean }) {
  const { t } = useTranslation();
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
        setError(t("admin.settings.conflict"));
      } else setError(problemTitle(problem, t("admin.settings.notSaved")));
    } catch {
      setError(t("common.unreachable"));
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
        {canEdit && <button type="submit" disabled={busy}>{t("common.save")}</button>}
        {saved && <span role="status">{t("common.saved")}</span>}
      </div>
      <p id={`${id}-range`} className="muted">{t("admin.settings.range", { min: setting.minimum, max: setting.maximum })}</p>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  );
}
