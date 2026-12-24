import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useTranslation } from "react-i18next";
import { tooManyAttempts } from "./messages";
import { LanguagePicker } from "../i18n/LanguagePicker";

/** The second sign-in step for an enrolled administrator: a TOTP or a recovery code. */
export function SecondStep({ onDone, onSignOut }: { onDone: () => Promise<void>; onSignOut: () => void }) {
  const { t } = useTranslation();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { response } = await api.POST("/api/v1/auth/totp/verify", { body: { code: code.trim() } });
      if (response.status === 204) {
        await onDone();
        return;
      }
      if (response.status === 429) setError(tooManyAttempts(response, t));
      else if (response.status === 401 || response.status === 422) setError(t("auth.second.wrong"));
      else setError(t("auth.signInFailed"));
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="signin">
      <LanguagePicker className="signin-lang" />
      <form onSubmit={submit} className="signin-card">
        <h1>{t("auth.second.title")}</h1>
        <p className="muted">{t("auth.second.hint")}</p>
        <label>
          {t("auth.second.code")}
          <input autoComplete="one-time-code" required minLength={6} maxLength={20} value={code}
            onChange={(e) => setCode(e.target.value)} />
        </label>
        {error && <p role="alert" className="error">{error}</p>}
        <button type="submit" disabled={busy}>{t("auth.second.continue")}</button>
        <button type="button" className="link" onClick={onSignOut}>{t("common.signOut")}</button>
      </form>
    </main>
  );
}
