import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "./api/client";
import type { components } from "./api/schema";
import { Enrol } from "./auth/Enrol";
import { tooManyAttempts } from "./auth/messages";
import { SecondStep } from "./auth/SecondStep";
import { SET_PASSWORD_PATH, SetPassword } from "./auth/SetPassword";
import { Frame } from "./frame/Frame";
import { LanguagePicker } from "./i18n/LanguagePicker";

type Me = components["schemas"]["Me"];

export function App() {
  // A set-password link is used before there is any session, so it skips the sign-in check.
  return window.location.pathname === SET_PASSWORD_PATH ? <SetPassword /> : <Portal />;
}

function Portal() {
  const { t } = useTranslation();
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [unreachable, setUnreachable] = useState(false);

  const loadMe = useCallback(async () => {
    try {
      const { data } = await api.GET("/api/v1/auth/me");
      setUnreachable(false);
      setMe(data ?? null);
    } catch {
      setUnreachable(true);
    }
  }, []);

  useEffect(() => {
    void loadMe();
  }, [loadMe]);

  if (unreachable) {
    return (
      <p role="alert" className="loading error">
        {t("common.unreachableReload")}
      </p>
    );
  }
  if (me === undefined) return <p className="loading">{t("common.loading")}</p>;
  if (me === null) return <SignIn onSignedIn={loadMe} />;
  const signOut = () => {
    void api.POST("/api/v1/auth/logout").finally(() => setMe(null));
  };
  if (me.mfa === "code_required") return <SecondStep onDone={loadMe} onSignOut={signOut} />;
  if (me.mfa === "enrolment_required") return <Enrol onDone={loadMe} onSignOut={signOut} />;
  return <Frame me={me} onSignedOut={() => setMe(null)} />;
}

function SignIn({ onSignedIn }: { onSignedIn: () => Promise<void> }) {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { response } = await api.POST("/api/v1/auth/login", { body: { email, password } });
      if (response.status === 204) {
        await onSignedIn();
        return;
      }
      if (response.status === 429) setError(tooManyAttempts(response, t));
      else setError(t(response.status === 401 ? "auth.wrongPassword" : "auth.signInFailed"));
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
        <h1>{t("auth.signIn")}</h1>
        <p className="muted">{t("auth.portal")}</p>
        <label>
          {t("auth.email")}
          <input type="email" autoComplete="username" required value={email}
            onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          {t("auth.password")}
          <input type="password" autoComplete="current-password" required value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p role="alert" className="error">{error}</p>}
        <button type="submit" disabled={busy}>{t("auth.signIn")}</button>
      </form>
    </main>
  );
}
