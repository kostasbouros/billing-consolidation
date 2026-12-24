# Screen translations: short design

Status: approved by the owner on 2026-12-23. Decision: ADR 0008. Size: small feature, one page.

## Why
Colleagues who don't read Greek or English comfortably should be able to use the portal, and wording
should be correctable without a new release. The person doing it is a novice: no setup, no jargon.

## What the Administrator does (Administration > Translations)
1. Picks a language from a list.
2. Presses **Translate**. The AI fills in every missing text.
3. Answers the few texts under **Needs your help**, if there are any.
4. Switches on **Show this language to everyone**.

Any text can be corrected later: click it, type, Save. It is live at the next page load.

## Rules
- One switch per language; no approval of single texts. A new language is off until switched on.
- A text a person typed is never overwritten by the AI.
- Where the AI is unsure, it leaves the text empty and asks one short question. The person types the text.
- A text that lost a placeholder such as {{count}} is refused, with a plain message saying what is missing.
- A text with no translation shows in English, so no screen is ever blank.
- After a release with new or changed texts the page says "12 new texts" next to the same Translate button.
- Greek and English are in the same list, are always on, and have no Translate button; corrections
  there have **Use original**.
- Administrators only. Each change is in the audit log.
- Without an AI key everything except Translate still works, and the page says why.

## Not included
Glossary, extra role, approval steps, import/export of texts, right-to-left languages, and the texts
that come from the server (error reasons, setting and permission descriptions, role names), Excel
files, the AI summary and the manual.

## Approaches
1. **Texts in the portal's database, on top of the built-in ones (chosen).** Changes need no release, and
   the AI connection and background worker already exist. Costs one table and one page.
2. AI writes language files that ship with each release. Less code, but every correction needs a
   developer, so a novice can't do it.
3. An outside translation service. Good editor, but a new supplier, a new cost and another sign-in.

## Left to the builder (my calls)
- Two tables: `core.ui_language` (code, enabled) and `core.ui_text` (language, key, text, question, by
  person or AI, the English it was made from). The stored English is how a changed text is noticed.
- The page sends the built-in English and Greek with the Translate request; the texts live only in the
  front end, so the back end keeps no second copy.
- Translation is a job in the existing worker, in batches, with the provider in `app/ai_providers.py`
  and the existing on/off setting and key. Only screen texts are sent. ADR to follow; no new package.
- Enabled texts are readable without signing in, because the sign-in page needs them.
- The list offers left-to-right European languages. Plural forms and month names come from the browser (`Intl`).
- Tests use a fake AI. A live check of the real one costs money and needs the owner's yes.
