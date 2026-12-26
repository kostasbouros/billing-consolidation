# Part 1. Installation

For the IT administrator. The terminal output shown was taken from a test installation. The remaining placeholders (`[shot I-03]`, `[shot I-04]`) refer to `_plan/shots.md`.

> **Host approval.** The hosting decision (ADR 0004) is still *proposed*. Put no real source files on any host until IT and the data owner have approved it for personal data.

## 1.1 What you need

| Item | Requirement |
|---|---|
| Server | One Linux VM in the EU: 2 vCPU, 4 GB RAM, 40 GB disk (enough for 24 months) |
| Docker | Docker Engine with the Compose plugin, version 2.24 or later (`docker compose version`) |
| Name and certificate | A DNS name, and a TLS certificate and key from the company CA (`fullchain.pem`, `privkey.pem`) |
| Ports | 80 and 443 open to staff only. Nothing else listens outside Docker |
| Backups | A folder on another disk, copied off the host every night |
| Browser | Tested on Chromium (the project's browser tests); other browsers are untested |

For a trial on one machine you need only Docker Desktop.

## 1.2 Try it on one machine

```sh
cp .env.example .env
```

Set these in `.env`:

- `POSTGRES_PASSWORD`: letters and digits only (see the warning below)
- `ADMIN_EMAIL` and `ADMIN_PASSWORD` (12 characters or more)
- `TOTP_ENCRYPTION_KEY`, made with:

```sh
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

> **Database password: letters and digits only.** The password is written into the database address unencoded, so `@ : / ? # %` break it. With an `@`, the `migrate` service stops with "Name or service not known", and the API, worker and web never start. A long password of letters and digits is just as strong.

Then start everything:

```sh
docker compose up --build
```

When it is up, `docker compose ps` shows the services like this (`migrate` runs once and exits):

```text
SERVICE    STATUS
api        Up 13 seconds (healthy)
migrate    Exited (0) 13 seconds ago
postgres   Up 22 seconds (healthy)
web        Up 7 seconds
worker     Up 13 seconds
```

Open <http://localhost:5173> and sign in with `ADMIN_EMAIL` and `ADMIN_PASSWORD`. The `migrate` service creates this Administrator on the first run only; changing `ADMIN_PASSWORD` later does not reset it.

Check the API:

```sh
curl http://localhost:5173/api/v1/health/ready     # {"status":"ready","database":"ok"}
```

API documentation is at <http://localhost:8000/api/docs>. Stop with `docker compose down`; add `-v` to delete the local database.

The development stack uses throwaway defaults (for example a database password of `portal` if you set none). Never use it on a shared host.

## 1.3 Install on a server

1. Get the code and create the settings file:

   ```sh
   sudo git clone <repository> /srv/portal && cd /srv/portal
   sudo cp .env.example .env && sudo chmod 600 .env
   ```

2. Fill in `.env`:

   | Name | Value |
   |---|---|
   | `POSTGRES_PASSWORD` | a long random value of letters and digits only, with no `@ : / ? # %` (see 1.2) |
   | `ADMIN_EMAIL`, `ADMIN_PASSWORD` | the first Administrator, used once |
   | `TOTP_ENCRYPTION_KEY` | made with the `python3 -c` line above |
   | `PUBLIC_BASE_URL` | `https://<dns name>`; set-password links point here |
   | `COOKIE_SECURE` | `true` |
   | `BACKUP_DIR` | for example `/var/backups/portal` |
   | `TLS_DIR` | folder holding `fullchain.pem` and `privkey.pem` (default `deploy/tls`) |
   | `ANTHROPIC_API_KEY` | optional, for the AI summary (see 1.4) |

   `[shot I-03]` Keep a copy of `TOTP_ENCRYPTION_KEY` outside the host. Without it, no Administrator can sign in after a restore.

3. Start the production stack:

   ```sh
   sudo docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d --build
   curl -k https://localhost/api/v1/health/ready
   ```

   `[shot I-04]` The production stack differs from the trial in four ways: nginx serves the built front end on 443 and redirects 80; the API trusts only the address nginx forwards, so sign-in limits count real addresses; Postgres archives its write-ahead log; every service restarts unless stopped.

4. Sign in as the first Administrator and set up the authenticator app (Part 4, section 4.1).
5. Create staff accounts under **Administration → Users**. Each new user gets a set-password link; send it to them yourself, as the portal sends no e-mail.
6. Schedule backups (Part 4, section 4.7).

## 1.4 Optional parts

**AI summary.** Roles that start runs can ask for a short summary of a published month. Only counts are sent (the month's and last month's headline numbers and cases by state), and the screen shows them. It is on in the Docker stack by default. Put a Claude Console API key in `.env` as `ANTHROPIC_API_KEY=...` and run `docker compose up -d --build`. Without a key, a request fails and the summary panel on Reconciliation shows "The last attempt failed: PermanentJobError: no Anthropic API key is set (ANTHROPIC_API_KEY)". The same key serves automatic translation of the screens (Part 4, section 4.11). To turn both off, set `AI_SUMMARY_PROVIDER=` (empty).

**Folder import.** With `IMPORT_WATCH_DIR` set, the worker imports files from a shared folder every 5 minutes, as uploads with no user. Set `IMPORT_SHARE` in `.env` to the host folder and add `-f deploy/compose.folder-import.yml` to the start command. The worker runs as user id 10001 and must be able to read the folder and to create and move files in it. Layout: `<dir>/2026-11/*.xlsx`, and `<dir>/2026-11/41/*.csv` (or `49`) for an AX CSV. Imported files move to `processed/2026-11/`; refused ones go to `failed/2026-11/` with a `.txt` saying why. `Thumbs.db`, `desktop.ini`, Excel lock files (`~$...`) and names starting with `.` are skipped. Confirming stays manual.

**Power BI.** The `reporting` schema has read-only views over published months (`period_kpi`, `device_month`, `customer_month`, `review_case`, `rule_category`, `distributor`) for a login holding the role `portal_reporting`, which can read nothing else. `device_month` carries no names, plates or SIMs. It can hold devices with the outcome `inactive_not_billed`, which `period_kpi` does not count: leave them out of your own counts. For your own categories, join `category_id` in `device_month` to `id` in `rule_category`, which holds the names; `own_category` in `customer_month` counts the devices that only a category explains. For distributors, join `distributor_id` in `device_month` to `id` in `distributor`. To set it up:

1. In `.env`, set `REPORTING_BIND` to the host address that the Power BI gateway reaches (the default, `127.0.0.1`, is this host only). Never use `0.0.0.0` on a host the internet can see. Firewall port 5432 to the gateway's address: the database does not encrypt this connection by default.
2. Start the stack with the reporting file added:

   ```sh
   sudo docker compose -f docker-compose.yml -f deploy/compose.prod.yml -f deploy/compose.reporting.yml up -d
   ```

3. Open the database console:

   ```sh
   sudo docker compose -f docker-compose.yml -f deploy/compose.prod.yml exec postgres \
        sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
   ```

4. Create the login, with a password of your own:

   ```sql
   CREATE ROLE powerbi LOGIN PASSWORD '<password>' IN ROLE portal_reporting;
   ```

5. In Power BI, connect to the PostgreSQL database (name `portal` unless you changed `POSTGRES_DB`) as `powerbi`, and choose the views in the `reporting` schema.

> **Not tested yet.** These Power BI steps were written from the project's code and compose files. Try them on a test installation first.

## 1.5 Check the install worked

1. The health URL answers `ready`.
2. You can sign in and finish the authenticator set-up.
3. Open a month and upload the three anonymised files from `backend/tests/fixtures/`, confirm them and start a run. This proves the worker, the database and the upload folder all work. Do it on a test month, and not with real data until the host is approved.

## 1.6 Upgrade

```sh
cd /srv/portal && sudo deploy/backup.sh      # a fresh backup first
sudo git pull
sudo docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d --build
```

The `migrate` service applies new migrations, and adds new roles and ready-made dashboards, before the API and worker start. If you upgrade without Docker, run `alembic upgrade head` and then `python -m app.db.seed` in `backend/`; without the second command the Operations role and the ready-made dashboards are missing. Migrations only add, so the previous version still runs on the upgraded schema while the new one starts.
