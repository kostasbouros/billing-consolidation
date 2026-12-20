# 0005. Sign-in at go-live

- Status: accepted (Administrator MFA open)
- Date: 2026-12-20

## Context
The portal has 2 to 5 staff users and some management viewers. The owner chose local accounts without MFA for go-live. The portal holds personal data, and Administrators can manage users and unlock periods.

## Decision
We will use local accounts with argon2id password hashes, httpOnly session cookies, CSRF tokens, and login rate limiting and lockout stored in Postgres. We will not use MFA at go-live. Entra ID single sign-on is a later option.

Open: TOTP for the Administrator role is recommended. If the owner declines it, this ADR records that the risk was accepted.

## Consequences
- Go-live is faster and needs no work from IT.
- A leaked Administrator password gives full access. Mitigations are lockout, the audit log of every login, and a short session lifetime.
