import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { useTranslation } from "react-i18next";
import { LanguagePicker } from "../i18n/LanguagePicker";

type Enrolment = components["schemas"]["TotpEnrolment"];

/** First sign-in of an administrator: add the portal to an authenticator app, prove it with a
 * code, then keep the recovery codes, which are shown only here. */
export function Enrol({ onDone, onSignOut }: { onDone: () => Promise<void>; onSignOut: () => void }) {
  const { t } = useTranslation();
  const [enrolment, setEnrolment] = useState<Enrolment | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { data, response } = await api.POST("/api/v1/auth/totp/enroll");
      if (data) setEnrolment(data);
      else if (response.status === 409) await onDone();
      else setError(t(response.status === 503 ? "auth.enrol.notConfigured" : "auth.enrol.failed"));
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { data, response } = await api.POST("/api/v1/auth/totp/confirm", {
        body: { code: code.trim() },
      });
      if (data) setCodes(data.recovery_codes);
      else if (response.status === 400 || response.status === 422)
        setError(t("auth.enrol.wrongCode"));
      else if (response.status === 503) setError(t("auth.enrol.notConfigured"));
      else setError(t("auth.enrol.failed"));
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  if (codes) {
    return (
      <main className="signin">
        <LanguagePicker className="signin-lang" />
        <section className="signin-card">
          <h1>{t("auth.enrol.codesTitle")}</h1>
          <p>{t("auth.enrol.codesWhy")}</p>
          <ul aria-label={t("auth.enrol.codesList")} className="codes">
            {codes.map((c) => <li key={c}><code>{c}</code></li>)}
          </ul>
          <button type="button" onClick={() => void onDone()}>{t("auth.enrol.codesSaved")}</button>
        </section>
      </main>
    );
  }

  return (
    <main className="signin">
      <LanguagePicker className="signin-lang" />
      <form onSubmit={confirm} className="signin-card">
        <h1>{t("auth.enrol.title")}</h1>
        <p className="muted">{t("auth.enrol.why")}</p>
        {enrolment ? (
          <>
            <p>
              <a href={enrolment.otpauth_uri}>{t("auth.enrol.open")}</a>
              {t("auth.enrol.orType")}
            </p>
            <p><code className="secret">{enrolment.secret}</code></p>
            <label>
              {t("auth.enrol.code")}
              <input autoComplete="one-time-code" inputMode="numeric" required minLength={6}
                maxLength={10} value={code} onChange={(e) => setCode(e.target.value)} />
            </label>
            {error && <p role="alert" className="error">{error}</p>}
            <button type="submit" disabled={busy}>{t("auth.enrol.confirm")}</button>
          </>
        ) : (
          <>
            {error && <p role="alert" className="error">{error}</p>}
            <button type="button" disabled={busy} onClick={() => void start()}>
              {t("auth.enrol.showKey")}
            </button>
          </>
        )}
        <button type="button" className="link" onClick={onSignOut}>{t("common.signOut")}</button>
      </form>
    </main>
  );
}
