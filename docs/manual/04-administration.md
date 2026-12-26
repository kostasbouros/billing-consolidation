# Part 4. Administration

For the Administrator and the IT administrator. Administration is in the menu for roles that hold one of its permissions, and has four pages: Users, Roles, Settings and Audit log. Screenshots come from a test copy with made-up data; the two remaining placeholders, `[shot M-12]` and `[shot M-13]`, need a production installation with backups and refer to `_plan/shots.md`.

## 4.1 Two-factor sign-in (Administrators)

Everyone signs in with e-mail and password. Administrators also need a code from an authenticator app (TOTP).

- **First sign-in:** choose **Show my setup key**. The page then shows the key and an **Open in my authenticator app** link (`otpauth://`). Add the key to your authenticator app, enter its first code, then keep the **8 recovery codes**. They are shown only once. ![Two-factor set-up: first step](img/A-02a-two-factor-start.jpg) ![Two-factor set-up: the setup key shown](img/A-02b-two-factor-setup-key.jpg) ![Recovery codes, shown once](img/A-03-recovery-codes.jpg)
- **Later sign-ins:** the page asks for the current code, or one recovery code. ![Two-factor code at sign-in](img/A-04-two-factor-code.jpg) Each code works once: signing in twice within the same 30 seconds needs the next code.
- **Wrong codes:** after 5 wrong codes within `lockout_window_minutes` (15), the code step refuses that account until the failures age out. This lock is counted apart from wrong passwords, so a correct password does not lift it. The message for a wrong code is "That code is wrong. Check the clock on your phone, then try the newest code."
- **The key:** the server needs `TOTP_ENCRYPTION_KEY`. Without it, set-up is refused. If it is lost, every Administrator must be reset and enrol again.
- **Lost authenticator or password:** an Administrator is recovered on the server. Each run is audited and ends the user's sessions:

  ```sh
  uv run python -m app.auth.reset_admin --email admin@example.com --totp       # enrol again at next sign-in
  uv run python -m app.auth.reset_admin --email admin@example.com --password   # prints a set-password link
  ```

  In Docker: `docker compose run --rm migrate python -m app.auth.reset_admin --email ... --totp`. It answers:

  ```text
  The authenticator is cleared; the next sign-in asks to set it up again.
  ```

## 4.2 Users

**Administration → Users** ![Users](img/M-01-users.jpg)

- **Add a user** with e-mail, name and roles. For sales, support, implementation and management staff choose **Operations**; choose **Viewer** for someone who should look but not download. ![Add a user](img/M-02-add-user.jpg)
- **Rename**, **change roles** and **deactivate** from the user's row. You cannot change your own roles. ![User details](img/M-04-user-details.jpg) ![Own roles cannot be changed](img/M-05-own-roles.jpg)
- **Set-password link:** create one for a new user, or for anyone who forgot their password. There is no e-mail: copy the link and send it yourself. It works once, for 24 hours, and points at `PUBLIC_BASE_URL`. ![Set-password link](img/M-03-set-password-link.jpg)
- A duplicate e-mail is refused ("That e-mail is already in use").

## 4.3 Roles

**Administration → Roles** shows which role holds which permission, read-only. The page says: "Roles and their permissions are fixed. Assign roles to people on the Users page." ![Roles](img/M-06-roles.jpg)

> Note for developers: grants are seeded from `backend/app/auth/permissions.py`; changing one is a code change and a reseed.

An Administrator holds `dashboards:edit_default`: saving the default dashboard changes it for everyone, where other roles get their own copy.

The permission list:

| Permission | Allows |
|---|---|
| users:manage | Manage users and their roles |
| periods:read / create / lock / unlock / delete | See, open, lock, reopen, delete a month |
| imports:read / create / confirm / download / delete | See, upload and match columns, confirm or supersede, download an original file, remove a file with the runs that used it |
| distributors:edit | Add, rename and remove distributors, and set their region |
| profiles:read, jobs:read | See import profiles and background jobs |
| runs:read / create / publish | See, start and publish runs (Viewer, Operations and Auditor: published only) |
| exports:create | Export a run |
| lists:export | Copy and download the list behind a KPI card |
| roles:read | See roles |
| settings:read / edit | See and change settings |
| texts:edit | Translate the screens and correct their wording |
| audit:read | Read the audit log |
| dashboards:read / create / share / edit_default | See, own, share dashboards; change the system default |
| cases:read / work | See and work review cases |
| rules:read / edit | See and save classification rules |
| mappings:read / edit | See and confirm customer mappings |

Role grants:

| Role | Permissions |
|---|---|
| Administrator | all |
| Billing manager | read set; periods create, lock and delete; imports create, confirm, download and delete; runs create and publish; exports; roles and settings read; distributors edit; rules edit; own dashboards; case and mapping work |
| Analyst | read set; imports create; runs create; exports; own dashboards; case work; mapping edit; rules read |
| Viewer | periods and runs read; own dashboards |
| Operations | as Viewer, plus lists:export |
| Auditor | read set; roles read; audit read; dashboards read; cases, rules and mappings read |

("Read set" is periods, imports, profiles, jobs and runs read.)

## 4.4 Settings

**Administration → Settings.** Only an Administrator edits; each save is audited as `setting.update`, and a stale value is refused. ![Settings](img/M-07-settings.jpg)

| Setting | Default | Range | Effect |
|---|---|---|---|
| `silent_unit_days` | 90 | 1–36500 | A unit with no data for longer than this is silent |
| `upload_max_mb` | 50 | 1–500 | Largest file accepted by an upload |
| `overdue_grace_days` | 0 | 0–365 | Stored for later; nothing reads it yet |
| `match_pct_alert` | 0 | 0–100, 2 decimals | Stored for later; nothing reads it yet (0 = no alert) |
| `lockout_max_email_failures` | 5 | 3–20 | Failures for one account within the window that lock it |
| `lockout_max_ip_failures` | 20 | 5–200 | Failures from one address within the window that refuse it |
| `lockout_window_minutes` | 15 | 5–1440 | Minutes failures are counted over, and a lock lasts |
| `retention_months` | 24 | 13–120 | Months that files and rows naming people are kept |
| `session_ttl_minutes` | 480 | 15–1440 | Session length without refresh; never past 24 hours |

Each field shows its range ("From 5 to 1440"). A value outside it is stopped by the browser before saving, with its own message, for example "Value must be greater than or equal to 5." If that check is bypassed, the server refuses it with a message such as "lockout_window_minutes must be from 5 to 1440". ![A setting out of range](img/M-08-setting-out-of-range.jpg) If someone else saved the setting since you opened it, the save is refused with "Someone else changed this setting meanwhile. It now shows their value; change it again if you still need to." A Billing manager sees the page read-only. ![Settings, read-only for a Billing manager](img/M-09-settings-read-only.jpg)

### Distributors

**Administration → Distributors** holds the 3DTracking distributors that a file can belong to. Administrators and Billing managers edit it. ![Distributors](img/M-16-distributors.jpg)

- **Add** one by its name. A name can be used once; capitals and extra spaces do not matter.
- **Edit** changes the name and the region. A new name shows everywhere, past months included.
- **Region** is optional, for rules on the devices of a region (see 3.7). Write one region the same way on each of its distributors; the box suggests those in use. A change counts from the next run.
- **Remove** asks first. A distributor that no file or run uses is deleted. Any other can't be chosen any more, and files and past months keep it, marked "(removed)". **Bring back** undoes it.

## 4.5 Audit log

**Administration → Audit log** lists every change and sign-in with who, when (UTC), where from, and before and after values. "Who" is a user number, such as "User 5", not a name; type that number in **User id** to filter by one person. **Details** opens the before and after values, with the address and browser. Filter by action, for example `setting.update`. ![Audit log](img/M-10-audit-log.jpg) ![Audit entry details, before and after](img/M-11-audit-details.jpg)

- A failed sign-in is recorded with no actor and only the SHA-256 of the e-mail.
- Imports, runs, exports, retention purges (`retention.purge`) and folder imports (user agent `folder-import`) are recorded.
- Removing a file is `import.remove`, with its name and how many runs and exports went with it. Deleting a month is `period.delete`. Matching columns by hand is `import.match`, with the kind of file and how many columns were chosen, not the headings or any value.
- Marking devices by hand is `device.mark` and taking it back `device.mark_undo`: the product, the status and the number of devices and cases, not which devices.
- It never holds IMEIs, note text, rule patterns, category names, distributor names or regions, or company names.

## 4.6 Environment reference

Values come from `.env`; `.env.example` lists the names an installer sets. The last five rows are set by the Compose files or rarely changed.

| Name | Default | Effect |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER` | portal | Database name and owner |
| `POSTGRES_PASSWORD` | `portal` in the trial stack | Set a long random value in production, letters and digits only (no `@ : / ? # %`) |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | none | First Administrator, created once, 12+ characters |
| `TOTP_ENCRYPTION_KEY` | none | Encrypts the stored authenticator secrets |
| `LOG_LEVEL` | INFO | Log level |
| `COOKIE_SECURE` | true | Secure cookies; accepted on http://localhost |
| `PUBLIC_BASE_URL` | http://localhost:5173 | Base of set-password links |
| `DATABASE_ROLE` | portal_app (Docker) | Role the app uses; may add audit rows but never change them |
| `UPLOAD_DIR` | /srv/uploads | Originals by SHA-256, and exports |
| `AI_SUMMARY_PROVIDER` | anthropic in Docker; empty = off | Turns the AI on or off: the monthly summary, automatic translation and **Ask the AI** for widgets |
| `ANTHROPIC_API_KEY` | empty | Needed for summaries, automatic translation and **Ask the AI** |
| `AI_SUMMARY_MODEL` | claude-opus-5-5 | Model used |
| `DASHBOARD_BUILDER` | false | Lets people build widgets from the approved measures (section 2.6). With the AI on, also **Ask the AI**, which sends what a person types to the provider |
| `IMPORT_WATCH_DIR` | unset (off) | Folder the worker imports from |
| `BACKUP_DIR` | /var/backups/portal | Backups and WAL archive |
| `TLS_DIR` | deploy/tls | Folder with the certificate and key |
| `KEEP_DAYS` | 35 | How long `backup.sh` keeps files |
| `DATABASE_URL` | built by Compose from the `POSTGRES_*` values | Database connection |
| `DB_CONNECT_TIMEOUT_S` | 5 | Seconds to wait for the database |
| `TOTP_ISSUER` | Billing Consolidation Portal | Name shown in the authenticator app |
| `AI_SUMMARY_TIMEOUT_S` | 120 | Seconds to wait for a summary (a translation request waits up to 300) |
| `API_PROXY_TARGET` | http://api:8000 | Development web server only: where `/api` is sent |

## 4.7 Backups and restore

Add both jobs to root's crontab (`sudo crontab -e`):

```cron
0 2 * * *  BACKUP_DIR=/var/backups/portal /srv/portal/deploy/backup.sh >> /var/log/portal-backup.log 2>&1
0 4 1 * *  BACKUP_DIR=/var/backups/portal /srv/portal/deploy/restore_drill.sh >> /var/log/portal-backup.log 2>&1
```

Each night `backup.sh` writes: `portal-<time>.dump` (whole database), `roles-<time>.sql` (roles, holding the login's password hash), `uploads-<time>.tar.gz` (original files and exports), and on Sundays `base-<time>.tar.gz` (a base backup; with the WAL in `BACKUP_DIR/wal` it can restore to any moment since). `[shot M-12]`

Files older than `KEEP_DAYS` (35) are deleted. A failing step stops the script and leaves only a `.part` file. Every file holds personal data: keep `BACKUP_DIR` readable by root only, and copy it off the host every night.

**Restore drill.** On the 1st of each month `restore_drill.sh` restores the newest dump into a throwaway Postgres, compares the published runs' totals with the live database, and appends a line to `BACKUP_DIR/restore-drills.log`. `[shot M-13]` A backup counts only once a drill has passed with it. A `FAILED` line needs action the same day.

**Restore onto a clean host**

1. Install as in Part 1. Use the same `.env`, above all `POSTGRES_USER` and `TOTP_ENCRYPTION_KEY`. Start only the database: `docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d postgres`.
2. Load roles, then the database, then the files ("role already exists" errors in the first command are expected):

   ```sh
   C="docker compose -f docker-compose.yml -f deploy/compose.prod.yml"
   $C exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres' < roles-<time>.sql
   $C exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < portal-<time>.dump
   gunzip -c uploads-<time>.tar.gz | $C run --rm --no-deps -T api tar -C /srv/uploads -xf -
   ```

3. Start everything with `$C up -d`.
4. Run `deploy/restore_drill.sh portal-<time>.dump`. It must print `passed`.
5. Open the portal and check the newest published month on the dashboard.

**Point in time** (for example, just before a mistake at 14:05): stop the stack. Empty the `pgdata` volume and unpack the newest `base-*.tar.gz` taken before that time into it. Create `recovery.signal` in the data folder. Start Postgres with `restore_command='cp /wal/%f %p'` and `recovery_target_time='<date> 14:04:00+02'`. After recovery run `SELECT pg_wal_replay_resume();` and then the drill.

## 4.8 Running it

- **Health:** `GET /api/v1/health/ready` answers 200 while the API can reach the database. Point the company monitor at it.
- **Logs:** `docker compose ... logs -f api worker`. Standard output. The app's own lines are one JSON object each; the web server's request lines are plain text. For example:

  ```text
  {"at": "2026-12-23T12:34:51.139356+00:00", "level": "INFO", "logger": "app.runs", "message": "run 2: succeeded, 184 devices, integrity ok"}
  INFO:     127.0.0.1:56860 - "GET /api/v1/health/ready HTTP/1.1" 200 OK
  ```
- **Retention:** the worker purges every day with no cron entry; see Part 2, section 2.10. It also removes finished folder-import and retention jobs older than 30 days, and requests to the AI for widgets older than 2 days.
- **Speed (development machine, 2026-12-23):** a month's three files import in 29–46 s (target 60 s); a run takes 6–9 s (target 2 min).

## 4.9 Sign-in lockout

Failures are counted over `lockout_window_minutes` (15). After `lockout_max_email_failures` (5) wrong passwords, every sign-in to that account is refused, with the same answer as a wrong password so nobody learns it is locked. After `lockout_max_ip_failures` (20), the address gets 429 with `Retry-After`. Both lift as failures age out. A set-password link does not lift them. To let someone in sooner, raise the limit temporarily under Settings (audited), then set it back. The production stack trusts only the address nginx forwards, so the limit counts real client addresses.

## 4.10 Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| Administrator cannot enrol | `TOTP_ENCRYPTION_KEY` missing | Set it in `.env`, rebuild |
| No Administrator can sign in after a restore | The key differs from the one used before | Restore the original key, or reset each Administrator (4.1) |
| Uploads sit at "waiting to be read" | The worker is not running | `docker compose ps`; check `logs worker` |
| Upload refused as too large | Over `upload_max_mb` | Raise the setting (nginx allows 510 MB) |
| `migrate` stops with "Name or service not known"; API, worker and web never start | `POSTGRES_PASSWORD` contains `@` or another URL character | Use letters and digits only. If the database already exists, also change the password inside Postgres to match (`ALTER ROLE ... PASSWORD`), or recreate the volume if its data is disposable |
| Summary panel: "The last attempt failed: PermanentJobError: no Anthropic API key is set (ANTHROPIC_API_KEY)" | `ANTHROPIC_API_KEY` empty | Set it, then `docker compose up -d --build` |
| **Ask the AI** is not offered under Add widget | The builder or the AI is off | Set `DASHBOARD_BUILDER=true` and `AI_SUMMARY_PROVIDER=anthropic`, then `docker compose up -d --build` |
| AI summary, or the Translations page, shows "off on this server" | `AI_SUMMARY_PROVIDER` empty | Set it to `anthropic` |
| Someone removed the wrong file or month | Removing cannot be undone | Upload the files again and run the month. If they are lost, restore a backup from before the removal (4.7) |
| A file had to go for data protection reasons | Copies remain in backups, in downloads and in the folder import's `processed/` folder | Delete those by hand; nightly backups are deleted by age |
| A file keeps loading with the wrong columns | A saved match is wrong | Upload the file, choose **Change columns** on its review page and correct it. The saved match is replaced |
| Set-password link says invalid or expired | Used once or older than 24 hours | Issue a new link |
| Restore drill prints `FAILED` | Backup unreadable or totals differ | Same-day action; run `backup.sh` and rerun the drill |
| A month will not accept changes | It is locked | An Administrator unlocks it through the API (`POST /api/v1/periods/<month>/unlock`; see Part 3, step 9); there is no button yet |

## 4.11 Translations

**Administration → Translations** shows the portal in one more language, or corrects its wording. Only an Administrator sees it. ![Translations: a text that needs your help](img/M-12-translations.jpg)

**To add a language:**

1. Choose it under **Language**.
2. Press **Translate with AI**. You can leave the page while it works.
3. Under **Needs your help**, answer what the AI was not sure of: read the question, type the text, press **Save**.
4. Tick **Show this language to everyone**. It then appears in the account menu, for everyone who opens or reloads the portal.

Until step 4 nobody sees the language. A text without a translation appears in English.

**To correct a text**, in any language: search for it under **All texts**, press **Change**, type yours and press **Save**. In Greek and English, **Use original** brings the built-in text back. People see the change the next time they open or reload the portal.

- The AI never replaces a text that a person saved.
- Some texts hold a mark such as `{{count}}`, where the portal puts a value. Keep it exactly as it is; the page refuses a text without it.
- After an update of the portal, the page says how many texts are new. Press **Translate with AI** again: only those are sent. If the English behind a text you typed has changed, it comes back under **Needs your help** for a look.
- Only the texts of the screens are sent to the AI, never customer data. Each use costs a little on the Claude account that owns the key.
- Without an AI key you can still type every text yourself.
- Not translated: reasons sent by the server (such as why a file was refused), the descriptions of settings and permissions, Excel files and this manual. The AI summary is written in Greek or English only.
- Each change is in the audit log: `ui_text.translate`, `ui_text.update`, `ui_text.restore`, `ui_language.update`.

## 4.12 Appendix

**Commands (run in `backend/` unless noted)**

```sh
uv run alembic upgrade head                              # apply migrations
uv run python -m app.db.seed                             # seed roles and the first Administrator
uv run python -m app.run_totals                          # published runs' totals as JSON
uv run python -m app.db.load_history dash_history.csv    # load earlier months' KPIs once
uv run pytest -q tests/unit                              # fast tests
uv run pytest -q tests/api                               # database tests (Postgres running)
```

**Outcome names** are the engine's own: for example `matched_id`, `matched_vehicle` and `unexplained`. `inactive_not_billed` is a device on the 3DT invoice that AX does not bill and that is Inactive in the unit listing; no figure counts it. `own_category` is a device without a match that a user's own category explains. A full glossary of outcomes is not in this edition (see the review notes).
