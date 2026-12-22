# Phase 6 slice 3: Imports screen — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Imports screen of plan 7.3: choose or open a month, drop the month's files, follow each file to its preview, confirm or replace it, see the history with its issues, and start and publish the month's run.

**Architecture:** Front end only, on the existing API (Phase 3 imports and periods, Phase 4 runs). One component folder `src/imports/`; every call through the generated client. Uploads go one file per request, so each CSV carries its own business line and each file gets its own result. Progress is shown as stages, read by polling the batch, because the generated client (fetch) cannot report bytes sent.

**Tech Stack:** React 19, TypeScript, openapi-fetch, react-i18next, Vitest + testing-library. No new dependency (the dropzone uses the browser's drag-and-drop and a file input).

**Spec:** `docs/specs/phase-6.json`, must-have "Imports screen (plan 7.3)" and slice 3.

## Global Constraints
- Accept (spec): "Vitest with the fake API: loading, empty, error and success for upload, preview and confirm; a refused re-upload shows the server's message; a user without imports:create sees no dropzone."
- Every UI string in `src/i18n/en.json` and `el.json` (the parity and Greek guard tests cover the new screen).
- Permissions as the API has them: upload `imports:create`; confirm and supersede `imports:confirm`; open a month `periods:create`; start a run `runs:create`; publish `runs:publish`; download the original `imports:download`; the screen itself `imports:read`.
- A locked month refuses upload, confirm, supersede, runs and publish (Phase 4 decision): the screen says so and offers none of them.
- The server's problem title is shown as sent (it names the file and the reason); the screen adds no guessed reason.
- Times in Europe/Athens through `formatDateTime`; counts through `formatNumber`.
- No euro fields. No IMEI, SIM or plate in any log or console line.

## Review Focus
1. Two files dropped at once where one is refused (already imported, wrong type, too large): the other still uploads, and each row shows its own result. Task 2 test.
2. Leaving the screen, or the month, while files are still being checked: polling stops and nothing updates an unmounted screen. Task 3 test.
3. A batch that fails while being checked (`failed`): the row says so and lists its issues, never spins forever. Task 3 test.
4. A month that becomes locked while the screen is open: the next action gets 409 and its message is shown; the screen reloads the month's state. Task 6 test.
5. An AX CSV dropped without a business line: the server's `ax_entity_required` issue is shown on that file, so the user knows to upload again with one. Task 3 test.

---

### Task 1: Month bar: choose or open a month

**Files:**
- Create: `src/imports/ImportsScreen.tsx`, `src/imports/MonthBar.tsx`
- Modify: `src/frame/Frame.tsx` (the `imports` screen renders `ImportsScreen`), `src/i18n/*.json`
- Test: `src/imports/MonthBar.test.tsx`

**Interfaces:**
- Consumes: `GET /api/v1/periods` (`PeriodOut[]`: `period`, `status` open | in_review | locked), `POST /api/v1/periods` (`{ period }`, 201, 409 already open), `useRoute` (`period` in the hash).
- Produces: `<ImportsScreen me />`; `<MonthBar me period onChange />`; `type Month = { period: string; status: string }`.
- [ ] **Step 1: failing tests:** the months are listed newest first with their status in words; the default is the newest month that is not locked, else the newest, and it is put in the hash with replace; a `period` in the hash that is a listed month is kept; with no months there is a note ("No month is open yet") and, with `periods:create`, the open form; opening `2026-12` posts `{ period: "2026-12" }` and selects it; a 409 shows the server's title; without `periods:create` there is no open form; a failed list shows a short error.
- [ ] **Step 2:** implement; the open form is an `<input type="month">` defaulting to the month after the newest listed (or the current Athens month when none).
- [ ] **Step 3: Commit** `feat(web): imports month bar`.

### Task 2: Dropzone and upload, one file per request

**Files:**
- Create: `src/imports/Dropzone.tsx`, `src/imports/upload.ts`
- Modify: `src/testing/fakeApi.ts` (record a multipart body as `{ field: value }`, a file as its name), `src/i18n/*.json`
- Test: `src/imports/Dropzone.test.tsx`

**Interfaces:**
- Consumes: `POST /api/v1/imports` (multipart: `files`, `period`, optional `ax_entity`; header `Idempotency-Key`; 202 `UploadResult`; 409, 413, 415, 422 with a problem title).
- Produces: `uploadOne(file: File, period: string, axEntity: "41" | "49" | null, key: string): Promise<{ ok: true; batchId: number } | { ok: false; message: string }>` (openapi-fetch with a `bodySerializer` that builds `FormData`); `<Dropzone period locked onUploaded(batchIds) />`.
- [ ] **Step 1: failing tests:**
  - A user without `imports:create` sees no dropzone (the screen test, through `ImportsScreen`).
  - Choosing two files (file input) lists them before sending; a `.csv` row has a business line select: "Not an AX file" (default), "41 monitoring", "49 subscriptions"; an `.xlsx` row has none.
  - Send posts one request per file with that file's `ax_entity` (absent for "Not an AX file"), the month, and a different `Idempotency-Key` per file.
  - One file refused with 409 "invoice.xlsx was already imported" and the other accepted: the refused row shows that text, the other row moves on (Review focus 1).
  - A `.xls` is refused in the browser before sending, with "Only .xlsx and .csv files can be imported" (the server says the same; this saves a round trip).
  - Dropping files (a `drop` event with `dataTransfer.files`) lists them like the input.
  - A locked month shows no dropzone but "This month is locked; files can't be added".
  - A network error on one file shows "Cannot reach the API, try again" on that row and allows sending it again.
- [ ] **Step 2:** implement; the zone is a `<label>` around a visually hidden multiple file input (keyboard and screen readers reach it), with drag-over styling.
- [ ] **Step 3: Commit** `feat(web): drop the month's files, one upload per file`.

### Task 3: Progress per file by stages

**Files:**
- Create: `src/imports/useBatch.ts`, `src/imports/BatchStage.tsx`
- Test: `src/imports/useBatch.test.tsx`

**Interfaces:**
- Consumes: `GET /api/v1/imports/{id}` (`BatchOut`), `GET /api/v1/imports/{id}/issues` (first page).
- Produces: `useBatch(id: number | null, everyMs = 2000): { batch?: BatchOut; error?: string }` — polls until the status is `needs_review`, `ready`, `failed` or `superseded`, and stops on unmount or a change of `id`; `<BatchStage batch />` — "Sending", "Waiting to be read" (`uploaded`), "Being checked" (`validating`), "Ready for review", "Confirmed", "Failed", "Replaced", always in words, with the detected source type ("3DT invoice", "AX agreements", "Unit listing").
- [ ] **Step 1: failing tests** (tests pass `everyMs = 10`): `uploaded` → `validating` → `needs_review` shows each stage and then stops asking (no call after the settled one); unmount mid-way makes no further call (Review focus 2); `failed` shows "Failed" and the first issues' messages, including `ax_entity_required` (Review focus 3 and 5); a 404 shows "This import no longer exists".
- [ ] **Step 2:** implement with `setTimeout` chained after each answer (no overlapping requests).
- [ ] **Step 3: Commit** `feat(web): follow each import to its review`.

### Task 4: Preview, confirm and replace

**Files:**
- Create: `src/imports/Preview.tsx`
- Test: `src/imports/Preview.test.tsx`

**Interfaces:**
- Consumes: `GET /api/v1/imports/{id}/preview` (`PreviewOut`; 409 not loaded), `POST /api/v1/imports/{id}/confirm` (409 with title), `POST /api/v1/imports/{old}/supersede` (`{ by: new }`), the month's batches (Task 5's list) to find a ready batch of the same source.
- Produces: `<Preview batch ready={BatchOut | undefined} canConfirm onChanged />`.
- [ ] **Step 1: failing tests:** loading, then rows read, rows rejected, unique devices and blank-key rows each shown apart, rows per sheet, issues by code with their severity in words, and the change against the previous month (new devices, removed devices, new companies; "No earlier month to compare" when `previous` is null); a 409 preview shows "Not read yet"; Confirm posts confirm and calls `onChanged`; a refused confirm shows the server's title; when a ready import of the same source exists, the action is "Confirm and replace import #7", which posts supersede `{ by: new }` on #7 then confirm on the new one, and a refused supersede stops before confirm; without `imports:confirm` there is no button.
- [ ] **Step 2:** implement.
- [ ] **Step 3: Commit** `feat(web): import preview, confirm and replace`.

### Task 5: Import history with issues

**Files:**
- Create: `src/imports/History.tsx`
- Test: `src/imports/History.test.tsx`

**Interfaces:**
- Consumes: `GET /api/v1/imports?period=YYYY-MM&limit=200` (newest first), `GET /api/v1/imports/{id}/issues` (pages of 200, `next_cursor`), `GET /api/v1/imports/{id}/download` (link, `imports:download` only).
- Produces: `<History period reloadKey onSelect(batch) />`.
- [ ] **Step 1: failing tests:** an empty month says "No files for this month yet"; each row shows file name, source in words, stage in words, rows read and rejected, uploaded at (Athens time); a row's issues open on demand with severity, code, message and sheet/row/column, and "More issues" fetches the next page; the download link appears only with `imports:download` and points at the API path; a failed list shows a short error.
- [ ] **Step 2:** implement.
- [ ] **Step 3: Commit** `feat(web): import history with issues`.

### Task 6: Month status strip: start the run, publish

**Files:**
- Create: `src/imports/StatusStrip.tsx`
- Modify: `src/imports/ImportsScreen.tsx` (wires Tasks 1-6), `src/i18n/*.json`
- Test: `src/imports/StatusStrip.test.tsx`, `src/imports/ImportsScreen.test.tsx`

**Interfaces:**
- Consumes: the month's batches, `GET /api/v1/runs?period=YYYY-MM&limit=20`, `POST /api/v1/runs` (`{ period }`, `Idempotency-Key`; 409 with `missing`), `GET /api/v1/runs/{id}` (poll while queued or running), `POST /api/v1/runs/{id}/publish`.
- Produces: `<StatusStrip me month batches onChanged />`.
- [ ] **Step 1: failing tests:**
  - The three sources (3DT invoice, AX agreements, Unit listing) each show "Ready" or "Missing" from the month's `ready` batches.
  - Start run (only with `runs:create`) posts `{ period }`; a 409 with `missing` names the missing sources in words; while the run is queued or running the strip says so and polls; a succeeded run shows "Run #12 finished" and, with `runs:publish`, Publish, which posts publish and then shows "Published".
  - A failed run shows "The run failed".
  - A locked month shows "This month is locked: files, runs and publishing are refused" and no action buttons.
  - The month locked meanwhile: an action answered 409 shows the server's title and the screen reloads the month (Review focus 4).
  - Through `ImportsScreen`: after Confirm in the preview, the history and the strip reload.
- [ ] **Step 2:** implement.
- [ ] **Step 3: Commit** `feat(web): imports status strip with start run and publish`.

### Task 7: Records

**Files:** `CHANGELOG.md`, `README.md` (the Imports screen: steps for a month), `docs/specs/phase-6-slices.md` (slice 2 done with PR #27, slice 3 in progress and its decisions).
- [ ] **Step 1:** `npm run lint`, `npm run typecheck`, `npm test` all green; backend untouched.
- [ ] **Step 2: Commit** `docs: Phase 6 slice 3 records`.

## Calls made in this plan (the owner may correct them)
- **One request per file.** The API takes the business line once per upload, so separate requests let each CSV have its own, and one refused file does not stop the others. Each request has its own Idempotency-Key.
- **Progress by stages, not a percentage.** The generated client uses fetch, which cannot report bytes sent, and the project allows only the generated client. The stages come from the batch status.
- **Polling every 2 seconds** while a file or a run is not settled; it stops when settled or when the screen or month changes.
- **The Imports screen has its own month list** (from `GET /periods`, every open, in review or locked month), not the period picker, because files are added to months that have no run yet. Default: the newest month that is not locked.
- **"Confirm and replace".** When a ready import of the same source exists, confirming the new one first replaces the old one (supersede, then confirm), in one action.
- **Lock and unlock stay out of this screen** (spec lists only start run and publish); they remain API actions.
- **A `.xls` is refused in the browser** with the server's own wording, to save the round trip; the server still checks.
