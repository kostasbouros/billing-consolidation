#!/usr/bin/env bash
# Nightly backup (Phase 8). Run from cron on the host, e.g.  0 2 * * *  /srv/portal/deploy/backup.sh
# Writes to BACKUP_DIR: a pg_dump of the database, the database roles, and the uploaded
# originals; on Sundays (or with BASE=1) also a base backup, which with the archived WAL in
# BACKUP_DIR/wal allows point-in-time recovery. Files older than KEEP_DAYS are removed.
# Every file holds personal data: BACKUP_DIR must be readable by root only and copied off-host.
set -euo pipefail
cd "$(dirname "$0")/.."
BACKUP_DIR=${BACKUP_DIR:-/var/backups/portal}
KEEP_DAYS=${KEEP_DAYS:-35}
COMPOSE=${COMPOSE:-docker compose -f docker-compose.yml -f deploy/compose.prod.yml}
DB=${DB:-}  # another database than POSTGRES_DB, for the restore drill's own test
stamp=$(date -u +%Y%m%dT%H%M%SZ)
umask 077
mkdir -p "$BACKUP_DIR"

pg() { $COMPOSE exec -T -e DB="$DB" postgres sh -c "$1"; }

# Written to .part first, so a failed run never leaves a file that looks complete.
pg 'pg_dump -Fc -U "$POSTGRES_USER" "${DB:-$POSTGRES_DB}"' > "$BACKUP_DIR/portal-$stamp.dump.part"
mv "$BACKUP_DIR/portal-$stamp.dump.part" "$BACKUP_DIR/portal-$stamp.dump"
pg 'pg_dumpall --roles-only -U "$POSTGRES_USER"' > "$BACKUP_DIR/roles-$stamp.sql"
$COMPOSE exec -T api tar -C /srv/uploads -cf - . | gzip > "$BACKUP_DIR/uploads-$stamp.tar.gz.part"
mv "$BACKUP_DIR/uploads-$stamp.tar.gz.part" "$BACKUP_DIR/uploads-$stamp.tar.gz"

if [ "$(date -u +%u)" = 7 ] || [ "${BASE:-0}" = 1 ]; then
    pg 'pg_basebackup -U "$POSTGRES_USER" -D - -Ft -X none' | gzip > "$BACKUP_DIR/base-$stamp.tar.gz.part"
    mv "$BACKUP_DIR/base-$stamp.tar.gz.part" "$BACKUP_DIR/base-$stamp.tar.gz"
fi

find "$BACKUP_DIR" -maxdepth 1 -type f -mtime +"$KEEP_DAYS" -delete
# Keep WAL as long as the oldest base backup that is kept could need it.
[ -d "$BACKUP_DIR/wal" ] && find "$BACKUP_DIR/wal" -type f -mtime +"$KEEP_DAYS" -delete
echo "backup: $BACKUP_DIR/portal-$stamp.dump"
