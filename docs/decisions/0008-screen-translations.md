# 0008. Screen translations: AI drafts, people decide, texts in the database

- Status: accepted (2026-12-23: the owner asked for it and approved the design)
- Date: 2026-12-23

## Context
The screens were in Greek and English, from two files built into the web app: any other language, or
one corrected word, needed a developer and a release. The owner asked for automatic translation by an
AI model with people filling in where needed, simple enough for a novice.

## Decision
- The built-in Greek and English stay in the web app and are the originals. The database keeps only
  what was added: `core.ui_text` (one row per language and text) and `core.ui_language` (which added
  languages people can choose). The web app lays them over the originals when it opens.
- The provider of ADR 0007 gets a second method, `translate()`, with the same switch, model and key.
  It is sent screen texts only: the keys, the English and Greek, and texts already translated.
- The AI fills in what is missing and what it made from an English text that has since changed. It
  never replaces a text a person saved: the database write itself skips those rows.
- When the AI is unsure it leaves the text empty with one question. A text that lost a
  `{{placeholder}}` is also left empty. Both wait for a person.
- A language is hidden until an Administrator shows it. A missing text appears in English.
- One permission, `texts:edit`, for Administrators. No glossary, no approval of single texts.
- `GET /ui-texts` needs no session, because the sign-in page is translated too. It holds nothing
  that is not already on the screens.

## Consequences
- The quality of a language nobody here reads is not checked by anyone. A speaker should look
  through the screens before it is shown to everyone.
- After a release, new texts appear in English in the added languages until Translate is pressed.
- Not translated: problem titles from the API, setting and permission descriptions, Excel files,
  the manual. The monthly summary stays Greek or English.
- Languages written right to left are not offered: the layout has not been made for them.
- Tests never call a provider; they use a fake.
