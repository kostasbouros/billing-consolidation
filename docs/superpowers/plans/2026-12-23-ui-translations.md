# Screen translations: plan

**Goal:** one Administration page where a novice adds or corrects a language of the portal's screens, with AI doing the bulk.
**Spec:** `docs/superpowers/specs/2026-12-23-ui-translations-design.md`. Executed natively, in one session.
**Constraints:** no new dependency; tests never call a real model; only screen texts are sent; Administrators only; raw SQL stays out of routers.

## Interfaces
- `app/ui_languages.py` (pure): `LANGUAGES: dict[code, English name]`, `BUILT_IN = ("el", "en")`, `placeholders(text) -> set[str]`.
- Tables (migration 0015): `core.ui_language(code unique, enabled)`; `core.ui_text(lang, key, text null, question null, source 'ai'|'person', english)`, unique `(lang, key)`.
- `app/db/ui_texts.py`: reads, `save_text`, `to_translate`, `start`, `translate_handler(provider)`, job kind `ui_translate`.
- `Provider.translate(request_json, language) -> list[{key, text, question}]` (structured output).
- API: `GET /ui-texts` (public: texts of the languages on show), `GET /ui-languages`, `GET|PATCH /ui-languages/{lang}`,
  `POST /ui-languages/{lang}/translate`, `PUT /ui-languages/{lang}/texts`; permission `texts:edit`.
- `frontend/src/i18n/texts.ts` (pure): `sourceTexts(lang)` lists the texts a language needs, with its own plural forms
  (`_few`, `_many`); `index.ts`: `loadTexts()`, `languages()`, `languageName()`.
- `frontend/src/admin/Translations.tsx`: the page.

## Tasks, each test-first
- [ ] 1. Tables, migration, permission, audit allow-lists.
- [ ] 2. Provider call and job: the AI never overwrites a person; a lost placeholder or a question leaves the text empty;
      a retry only sends what is still missing.
- [ ] 3. API and the permission matrix.
- [ ] 4. Start-up overlay: saved texts replace the built-in ones; missing ones show in English.
- [ ] 5. The page, in English and Greek, checked in a real browser with a stand-in AI.
- [ ] 6. ADR 0008, manual, README, CLAUDE.md.

## Review focus
- Polish and Romanian plurals: every form the language needs is listed and translated.
- A person corrects a text while the AI is running: the person's text stays.
- One AI batch fails: the others are kept, and trying again sends only the rest.
- A release drops or changes a text: a saved text that no longer fits is not shown.
- The server can't be reached at start-up: the page still opens in Greek or English.
