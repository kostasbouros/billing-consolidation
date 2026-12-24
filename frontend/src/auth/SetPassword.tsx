import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useTranslation } from "react-i18next";
import { LanguagePicker } from "../i18n/LanguagePicker";

export const SET_PASSWORD_PATH = "/set-password";

function tokenFromHash(): string | null {
  const match = /(?:^#|&)token=([^&]+)/.exec(window.location.hash);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

/** The page a one-time set-password link opens. The token is in the fragment, so it never
 * reaches a server log; the page reads it once and takes it out of the address bar. */
export function SetPassword() {
  const { t } = useTranslation();
  const [token] = useState(tokenFromHash);
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (window.location.hash) window.history.replaceState(null, "", window.location.pathname);
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== again) {
      setError(t("auth.setPassword.notSame"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { response } = await api.POST("/api/v1/auth/password/reset", {
        body: { token: token ?? "", new_password: password },
      });
      if (response.status === 204) setDone(true);
      else if (response.status === 400)
        setError(t("auth.setPassword.badLink"));
      else if (response.status === 422)
        setError(t("auth.setPassword.weak"));
      else setError(t("auth.setPassword.failed"));
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <main className="signin">
        <LanguagePicker className="signin-lang" />
        <section className="signin-card">
          <h1>{t("auth.setPassword.title")}</h1>
          <p>{t("auth.setPassword.done")}</p>
          <a href="/">{t("auth.signIn")}</a>
        </section>
      </main>
    );
  }

  return (
    <main className="signin">
      <LanguagePicker className="signin-lang" />
      <form onSubmit={submit} className="signin-card">
        <h1>{t("auth.setPassword.title")}</h1>
        {token === null ? (
          <p role="alert" className="error">
            {t("auth.setPassword.incomplete")}
          </p>
        ) : (
          <>
            <p className="muted" id="password-rule">
              {t("auth.setPassword.rule")}
            </p>
            <label>
              {t("auth.setPassword.new")}
              <input type="password" autoComplete="new-password" required minLength={12}
                maxLength={256} aria-describedby="password-rule" value={password}
                onChange={(e) => setPassword(e.target.value)} />
            </label>
            <label>
              {t("auth.setPassword.again")}
              <input type="password" autoComplete="new-password" required minLength={12}
                maxLength={256} value={again} onChange={(e) => setAgain(e.target.value)} />
            </label>
            {error && <p role="alert" className="error">{error}</p>}
            <button type="submit" disabled={busy}>{t("auth.setPassword.submit")}</button>
          </>
        )}
      </form>
    </main>
  );
}
