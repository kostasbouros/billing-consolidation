import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { UNREACHABLE } from "./messages";

type Enrolment = components["schemas"]["TotpEnrolment"];

const NOT_CONFIGURED =
  "Two-factor sign-in is not configured on this server. Ask whoever runs it to set TOTP_ENCRYPTION_KEY.";

/** First sign-in of an administrator: add the portal to an authenticator app, prove it with a
 * code, then keep the recovery codes, which are shown only here. */
export function Enrol({ onDone, onSignOut }: { onDone: () => Promise<void>; onSignOut: () => void }) {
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
      else setError(response.status === 503 ? NOT_CONFIGURED : "Setup failed, try again");
    } catch {
      setError(UNREACHABLE);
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
        setError("That code is wrong. Check the clock on your phone, then try the newest code.");
      else if (response.status === 503) setError(NOT_CONFIGURED);
      else setError("Setup failed, try again");
    } catch {
      setError(UNREACHABLE);
    } finally {
      setBusy(false);
    }
  }

  if (codes) {
    return (
      <main className="signin">
        <section className="signin-card">
          <h1>Save your recovery codes</h1>
          <p>
            Each code signs you in once if you lose your phone. They are shown only now: print them
            or keep them in a password manager.
          </p>
          <ul aria-label="Recovery codes" className="codes">
            {codes.map((c) => <li key={c}><code>{c}</code></li>)}
          </ul>
          <button type="button" onClick={() => void onDone()}>I have saved these codes</button>
        </section>
      </main>
    );
  }

  return (
    <main className="signin">
      <form onSubmit={confirm} className="signin-card">
        <h1>Set up two-factor sign-in</h1>
        <p className="muted">
          Administrators sign in with a code from an authenticator app as well as a password.
        </p>
        {enrolment ? (
          <>
            <p>
              <a href={enrolment.otpauth_uri}>Open in my authenticator app</a>, or type this setup
              key into it:
            </p>
            <p><code className="secret">{enrolment.secret}</code></p>
            <label>
              Code from your authenticator
              <input autoComplete="one-time-code" inputMode="numeric" required minLength={6}
                maxLength={10} value={code} onChange={(e) => setCode(e.target.value)} />
            </label>
            {error && <p role="alert" className="error">{error}</p>}
            <button type="submit" disabled={busy}>Confirm</button>
          </>
        ) : (
          <>
            {error && <p role="alert" className="error">{error}</p>}
            <button type="button" disabled={busy} onClick={() => void start()}>
              Show my setup key
            </button>
          </>
        )}
        <button type="button" className="link" onClick={onSignOut}>Sign out</button>
      </form>
    </main>
  );
}
