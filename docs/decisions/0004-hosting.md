# 0004. Hosting and where real data may live

- Status: proposed
- Date: 2026-12-20

## Context
The source files hold personal data: SIM phone numbers, vehicle plates and the names of private individuals (8,959 AX lines). No host has been chosen, and nobody has yet approved where this data may be stored.

## Decision
Until this ADR is accepted, we will:
- keep real files only on the owner's machine, in the git-ignored `data/` folder, which Claude Code is denied from reading;
- use anonymised fixtures for development and CI.

Recommended host: a company Linux VM or Azure (EU region) with Docker Compose and a managed Postgres, approved by IT and the data owner.

## Consequences
- Phase 8 (go-live) cannot start until this is accepted.
- Speed tests on the real files run only on the owner's machine.
- Open: who approves the host, the retention period (24 months planned) and the legal basis.
