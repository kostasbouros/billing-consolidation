# 0005. Sign-in at go-live

- Status: accepted; the open point on Administrator MFA was decided on 2026-12-21 (see Update)
- Date: 2026-12-20

## Context
The portal has 2 to 5 staff users and some management viewers. The owner chose local accounts without MFA for go-live. The portal holds personal data, and Administrators can manage users and unlock periods.

## Decision
We will use local accounts with argon2id password hashes, httpOnly session cookies, CSRF tokens, and login rate limiting and lockout stored in Postgres. We will not use MFA at go-live. Entra ID single sign-on is a later option.

Open: TOTP for the Administrator role is recommended. If the owner declines it, this ADR records that the risk was accepted.

## Consequences
- Go-live is faster and needs no work from IT.
- A leaked Administrator password gives full access. Mitigations are lockout, the audit log of every login, and a short session lifetime.

## Update 2026-12-21: Administrator MFA and password reset (Phase 5)
The owner decided the open point when approving the Phase 5 spec.

We will require TOTP for every user holding the Administrator role:
- RFC 6238 in the standard library: HMAC-SHA1, 30-second step, 6 digits, one step of clock skew
  either way. A code is refused if its step was already used.
- The secret is stored encrypted (Fernet, from the `cryptography` package) with a key from the
  environment, `TOTP_ENCRYPTION_KEY`. Without the key, enrolment is refused.
- An Administrator who has not enrolled can reach only the enrolment endpoints. Enrolment ends
  with 8 one-time recovery codes, stored as SHA-256 hashes.
- Wrong codes are counted apart from wrong passwords: 5 per account in 15 minutes locks the
  second step.

Other roles keep password-only sign-in.

We will not send e-mail. A forgotten password is reset through a one-time set-password link that
an Administrator issues and passes on: valid 24 hours, used once, only its hash stored. An
Administrator who has lost their authenticator or password is recovered on the server with
`python -m app.auth.reset_admin`, which is audited.

Sign-in lockout: 5 failures per account or 20 per address in 15 minutes. These numbers and the
8-hour session length are settings (`lockout_*`, `session_ttl_minutes`). A session can be
refreshed, but never past 24 hours from sign-in.

### Consequences of the update
- A leaked Administrator password alone no longer gives access.
- Losing the phone and the recovery codes needs someone with shell access to the server.
- Every deployment needs `TOTP_ENCRYPTION_KEY`. Losing it makes every enrolment useless, so every
  Administrator has to enrol again after `reset_admin --totp`.
