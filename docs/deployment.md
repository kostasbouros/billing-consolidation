# Deployment guide

For the IT administrator who installs and runs the portal. Phase 8.

The host is still to be approved (ADR 0004 is *proposed*). Nothing below assumes a particular
provider. It needs one Linux VM that IT and the data owner have approved for personal data. No real
files may go onto a host before that approval.

## 1. What you need

- A Linux VM (2 vCPU, 4 GB RAM and 40 GB of disk are enough for 24 months) in the EU.
- Docker Engine with the Compose plugin, version 2.24 or later (`docker compose version`).
- A DNS name for the portal, and a TLS certificate and key for it from the company CA.
- A folder for backups on another disk, copied off the host every night (section 4).
- Only ports 80 and 443 open to staff. Nothing else listens outside Docker.

## 2. Install

```sh
sudo git clone <repository> /srv/portal && cd /srv/portal
sudo cp .env.example .env && sudo chmod 600 .env
```

Fill in `.env`:

| Name | Value |
|---|---|
| `POSTGRES_PASSWORD` | a long random value |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | the first Administrator, used once (12+ characters) |
| `TOTP_ENCRYPTION_KEY` | `python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"` |
| `PUBLIC_BASE_URL` | `https://<dns name>`; set-password links point here |
| `COOKIE_SECURE` | `true` |
| `BACKUP_DIR` | for example `/var/backups/portal` (Postgres archives its WAL to `BACKUP_DIR/wal`) |
| `TLS_DIR` | the folder that holds `fullchain.pem` and `privkey.pem` (default `deploy/tls`) |
| `ANTHROPIC_API_KEY` | a Claude Console API key, for the monthly AI summary (ADR 0007), screen translations (ADR 0008) and widgets proposed by the AI (ADR 0013); `AI_SUMMARY_PROVIDER=` (empty) turns all three off |

Keep `TOTP_ENCRYPTION_KEY` somewhere safe outside the host as well. Without it, no Administrator
can sign in after a restore.

Start the portal:

```sh
sudo docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d --build
curl -k https://localhost/api/v1/health/ready      # {"status":"ready","database":"ok"}
```

Then sign in as the first Administrator and set up the authenticator app. Create the staff
accounts under Administration → Users. Each new user gets a set-password link; send it to them
yourself.

The production stack differs from the development one in these ways:

- nginx serves the built front end on 443 (80 redirects to it) and proxies `/api`.
- The API trusts only the client address that nginx forwards, so the sign-in limits count real
  addresses.
- Postgres archives its WAL.
- Every service restarts unless it was stopped.

## 3. Upgrade

```sh
cd /srv/portal && sudo deploy/backup.sh            # a fresh backup first
sudo git pull
sudo docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d --build
```

The `migrate` service applies new migrations before the API and worker start. Migrations only
add, so the previous version still runs on the upgraded schema while the new one starts.

Migration 0021 (own categories) cannot be downgraded while a rule or a result uses an own category; to go back
after that, restore the backup.

Migration 0022 adds the category to the Power BI views, as last columns, and the view `reporting.rule_category`;
reports made before keep working.

Migration 0025 adds a choice to the rules of own categories, "Only 3DT devices without a match" (`td_only`). The
version before it would apply such a rule to every device, and 0025 cannot be downgraded while a rule uses it.

Migration 0026 adds the region of a distributor, a column that may be empty. Rules use it once someone fills it in.

Rules on serial numbers (ADR 0019) need no migration. A version of the app before them reads such a rule as
matching nothing. The serials stay in saved versions of the rules; the retention job does not delete them.

Migration 0023 adds the distributors of 3DTracking files. Run the seed after it: it grants the new permission
`distributors:edit` to Administrators and Billing managers. Then a Billing manager adds the distributors, sets
one on each month's files, and runs and publishes those months again, oldest first.

Migration 0024 adds the distributor to the Power BI view `device_month`, as its last column, and the view
`reporting.distributor`; reports made before keep working.

## 4. Backups

Add both jobs to root's crontab (`sudo crontab -e`):

```cron
0 2 * * *  BACKUP_DIR=/var/backups/portal /srv/portal/deploy/backup.sh >> /var/log/portal-backup.log 2>&1
0 4 1 * *  BACKUP_DIR=/var/backups/portal /srv/portal/deploy/restore_drill.sh >> /var/log/portal-backup.log 2>&1
```

Each night `backup.sh` writes the following:

- `portal-<time>.dump`: the whole database (`pg_dump -Fc`).
- `roles-<time>.sql`: the database roles. It holds the login's password hash.
- `uploads-<time>.tar.gz`: the original uploaded files and the exports.
- `base-<time>.tar.gz`, on Sundays only: a base backup. Together with the WAL in `BACKUP_DIR/wal`,
  it can bring the database back to any moment since then.

Files older than `KEEP_DAYS` (35) are deleted. A step that fails stops the script and leaves only
a `.part` file. Every file holds personal data. Keep `BACKUP_DIR` readable by root only, and copy
it off the host every night (for example with rsync to the company backup store).

On the 1st of each month, `restore_drill.sh` restores the newest dump into a throwaway Postgres.
It then compares the published runs' totals with the live database, month by month: the stored
totals, the device and customer rows counted by outcome, and the KPIs. It appends one line to
`BACKUP_DIR/restore-drills.log`, for example
`2026-12-23T01:07:14Z portal-20261223T010654Z.dump restore 2s passed: 1 published months identical`.
A backup counts only once a drill has passed with it. A `FAILED` line needs action the same day.

## 5. Restore onto a clean host

1. Install as in section 2. Use the same `.env`, above all `POSTGRES_USER` and
   `TOTP_ENCRYPTION_KEY`. Start only the database:
   `docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d postgres`.
2. Load the roles, then the database. In the first command, "role already exists" errors are
   expected:

   ```sh
   C="docker compose -f docker-compose.yml -f deploy/compose.prod.yml"
   $C exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres' < roles-<time>.sql
   $C exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < portal-<time>.dump
   gunzip -c uploads-<time>.tar.gz | $C run --rm --no-deps -T api tar -C /srv/uploads -xf -
   ```

3. Start everything with `$C up -d`.
4. Run `deploy/restore_drill.sh portal-<time>.dump`. It must print `passed`.
5. Open the portal and check the newest published month on the dashboard.

**Point in time** (for example, just before a mistake at 14:05): stop the stack. Empty the
`pgdata` volume and unpack the newest `base-*.tar.gz` taken before that time into it. Create
`recovery.signal` in the data folder. Start Postgres with these settings:

- `restore_command='cp /wal/%f %p'`
- `recovery_target_time='<date> 14:04:00+02'`

After recovery, run `SELECT pg_wal_replay_resume();` and then the drill.

## 6. Running it

- **Health:** `GET /api/v1/health/ready` answers 200 while the API can reach the database.
  Point the company monitor at it.
- **Logs:** `docker compose ... logs -f api worker`. The logs are one JSON object per line, on
  stdout. They never hold IMEIs, SIMs, plates or customer names at INFO or above.
- **Retention:** the worker purges every day, with no cron entry. It deletes months older than
  `retention_months` (Administration → Settings, default 24): their files, staging lines, runs and
  exports. It also deletes closed cases last changed before that month, and the marks set by hand on
  devices that are in no run any more. Each month's headline
  KPIs stay for the trend chart. Each purge writes a `retention.purge` row to the audit log with
  the counts. It also deletes finished folder-import and retention jobs older than 30 days (the
  folder import adds one every 5 minutes); summary and export jobs stay.
- **Removing files and months:** an Administrator or Billing manager can do this on Imports, at
  once and for good (audited as `import.remove` and `period.delete`). The only way back is a backup:
  restore the newest dump from before the removal, or a point in time (section 5). Backups and the
  folder import's `processed/` folder keep their copies of a removed file. Delete those by hand if
  the file had to go for data protection reasons; backups go by themselves after `KEEP_DAYS`.
- **Speed:** the load test (`uv run pytest -m load tests/api -s`) loads twelve months at the real
  files' size, about 17,700 invoice devices a month. On the development machine (2026-12-23), each
  month's three files imported in 29 to 46 s (target 60 s). Each run took 6 to 9 s (target 2 min),
  and the trend chart answered in 0.15 s or less, with no slowdown as the months added up. Removing a
  month took 1.9 s and a file 1.8 s (2026-12-24, about 25,000 units a month).
- **Dashboard builder:** `DASHBOARD_BUILDER=true` turns on widgets made from approved measures (ADR
  0012); it is off by default. On twelve months of about 17,700 invoice devices, a dashboard of 10
  such widgets answered in 1.0 s (target 2 s) and one of 50 in 4.3 s (target 20 s) (development machine, 2026-12-25,
  `uv run pytest -m load tests/api/test_load_measures.py -s`). Turned off again, a widget made with it
  shows "Widget no longer available" and comes back when it is turned on. A widget over twelve such
  months, growth included, answered in 0.6 s or less without a split (target 1 s) and in 0.8 s or less
  with one (target 2 s), or up to 1.8 s when split by a column of the files. Connections and
  subscriptions are counted from twelve agreements files: 1.0 s, and 2.0 to 2.1 s by customer, the
  slowest split (targets 1.1 s and 2.2 s, accepted by the owner on 2026-12-25).
  With 20 own categories holding two devices in three, a category split or filter answered in 0.6 s or
  less over twelve months. One busy run measured 2.7 s for connections by customer; eight repeats
  measured 1.6 to 2.0 s, so repeat a single slow result before looking for a cause.
- **Growth over years** needs files as old as the comparison: `retention_months` (24 by default) deletes
  older months, so for three or five years raise it before those months are deleted (ADR 0014).
- **Widgets proposed by the AI** (ADR 0013): on when both `DASHBOARD_BUILDER` and the AI are on. The
  sentence a person types is sent to the provider and may name a customer, so the data owner should
  agree to that first. Requests are deleted after 2 days, and backups keep them for as long as the
  backup is kept. Each request costs money; a person can make 20 in 24 hours.
