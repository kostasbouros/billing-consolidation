import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { UNREACHABLE, tooManyAttempts } from "./messages";

/** The second sign-in step for an enrolled administrator: a TOTP or a recovery code. */
export function SecondStep({ onDone, onSignOut }: { onDone: () => Promise<void>; onSignOut: () => void }) {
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
      if (response.status === 429) setError(tooManyAttempts(response));
      else if (response.status === 401 || response.status === 422) setError("Wrong code, try again");
      else setError("Sign-in failed, try again");
    } catch {
      setError(UNREACHABLE);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="signin">
      <form onSubmit={submit} className="signin-card">
        <h1>Two-factor sign-in</h1>
        <p className="muted">Enter the 6-digit code your authenticator app shows now.</p>
        <label>
          Code from your authenticator, or a recovery code
          <input autoComplete="one-time-code" required minLength={6} maxLength={20} value={code}
            onChange={(e) => setCode(e.target.value)} />
        </label>
        {error && <p role="alert" className="error">{error}</p>}
        <button type="submit" disabled={busy}>Continue</button>
        <button type="button" className="link" onClick={onSignOut}>Sign out</button>
      </form>
    </main>
  );
}
