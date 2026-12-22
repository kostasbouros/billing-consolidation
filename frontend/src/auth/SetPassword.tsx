import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { UNREACHABLE } from "./messages";

export const SET_PASSWORD_PATH = "/set-password";

function tokenFromHash(): string | null {
  const match = /(?:^#|&)token=([^&]+)/.exec(window.location.hash);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

/** The page a one-time set-password link opens. The token is in the fragment, so it never
 * reaches a server log; the page reads it once and takes it out of the address bar. */
export function SetPassword() {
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
      setError("The two passwords are not the same");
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
        setError("This link is wrong, already used or expired. Ask an administrator for a new one.");
      else if (response.status === 422)
        setError("Choose a password of at least 12 characters that is not your e-mail address.");
      else setError("Setting the password failed, try again");
    } catch {
      setError(UNREACHABLE);
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <main className="signin">
        <section className="signin-card">
          <h1>Choose a password</h1>
          <p>Your password is set.</p>
          <a href="/">Sign in</a>
        </section>
      </main>
    );
  }

  return (
    <main className="signin">
      <form onSubmit={submit} className="signin-card">
        <h1>Choose a password</h1>
        {token === null ? (
          <p role="alert" className="error">
            This link is incomplete. Open the whole link you were sent, or ask for a new one.
          </p>
        ) : (
          <>
            <p className="muted" id="password-rule">
              At least 12 characters, and not your e-mail address.
            </p>
            <label>
              New password
              <input type="password" autoComplete="new-password" required minLength={12}
                maxLength={256} aria-describedby="password-rule" value={password}
                onChange={(e) => setPassword(e.target.value)} />
            </label>
            <label>
              New password again
              <input type="password" autoComplete="new-password" required minLength={12}
                maxLength={256} value={again} onChange={(e) => setAgain(e.target.value)} />
            </label>
            {error && <p role="alert" className="error">{error}</p>}
            <button type="submit" disabled={busy}>Set password</button>
          </>
        )}
      </form>
    </main>
  );
}
