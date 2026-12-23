# 0007. AI monthly summary: counts only, off by default

- Status: proposed
- Date: 2026-12-23

## Context
Plan Phase 10 offers an AI summary of each month over `period_kpi` and the top cases. It should
not be tied to one provider, and it should be off by default. Sending data to a model provider
means sending it off the host. The month's device rows name customers, vehicles and SIMs, and
some customers are private individuals. Adding a provider SDK is a new dependency, which needs
the owner's approval.

## Decision
- We will send the provider counts only: the month's `period_kpi` row, last month's, and the
  number of review cases by state, opened this month and overdue. We will send no device keys,
  SIMs, plates, customer codes or names, and no note text. A summary therefore talks about
  numbers, not about particular customers.
- We will keep the facts that were sent with each summary and show them to readers, so
  anyone can check what left the portal.
- The feature is off unless `AI_SUMMARY_PROVIDER` is set. Providers sit behind one
  `summarize()` method (`app/ai_providers.py`). The first one, `anthropic`, calls Claude
  (`claude-opus-5-5`) through the official SDK, with server-side refusal fallback. The SDK is
  imported only when the provider is turned on, and it is not a project dependency until the
  owner approves it.
- Anyone who may start a run may ask for a summary, because it costs money. Everyone who can
  read the month can read the summary. Each request is audited.

## Consequences
- Turning it on needs three things: the owner's approval of the `anthropic` package, a
  Console API key in the worker's environment, and the data owner's agreement that these
  counts may go to the provider.
- Tests never call a provider; they use a fake.
- A summary cannot name the customers that need attention. If that is wanted later, it needs
  its own decision about personal data.
