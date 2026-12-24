# 0013. Widgets proposed by the AI: it chooses settings, the server decides

- Status: accepted (2026-12-24: the owner asked for it, made the two choices below and approved the plan)
- Date: 2026-12-24

## Context
The dashboard builder (ADR 0012) can show any approved number, but a person has to know which number,
split and filter answer their question. The owner asked that people say in their own words what they
want to see and that an AI proposes the widgets, always from the data the portal already has.

ADR 0007 sends the AI provider counts only. A request in someone's own words can name a customer, so
this needs its own decision.

## Decision
- The AI returns settings only, in a fixed form: up to 8 widgets of the type `measure`, or the ready
  connections, 12-month trend and top-customers-by-gap widgets. It gives no figure, formula or SQL.
- The choices it is offered are made from the registry of ADR 0012, so a newly approved number is
  offered at once, and nothing that is not approved ever is.
- **The server decides.** Every proposed widget passes the check of a widget built by hand. One that
  does not is listed with its reason, never changed into something else.
- **What is sent** (owner's choice): the sentence as typed, the language to answer in, and the fixed
  list of choices. The portal sends no customer list, device or figure. The screen says so under the box.
- **Names** of a customer, company, product or service are looked up by the portal, in the run on
  screen. One match is filled in; for several, or none, the person chooses. A name is never dropped,
  because the widget would then count everything.
- **Who** (owner's choice): everyone who may create dashboards, up to 20 requests in 24 hours each and
  one at a time, because each costs money.
- The request is kept in its job for 2 days and then deleted by the daily retention job. Only its
  author can read it. It is in no log; the audit row holds its length, not its words.
- The person ticks the widgets to add. They land in the open draft as one undo step, and nothing is
  stored until Save.
- The provider of ADR 0007 gets a third method, `propose_widgets()`, with the same model and key. It is
  off unless both `DASHBOARD_BUILDER` and `AI_SUMMARY_PROVIDER` are on.

## Consequences
- ADR 0007 still holds for the monthly summary: counts only. This feature is the one place where a
  customer's name can reach the provider, and only when a person types it.
- A proposal can be a valid widget and still not what was meant. The settings are shown in words
  before anything is added, with one sentence on why each was chosen.
- Tests never call the provider; they use a fake. How well the real model chooses has to be checked by
  asking it, which costs money and needs the owner's approval each time.
- A request waits for the worker, which does one job at a time, so it can wait behind an import or a run.
