#!/usr/bin/env bash
# Restore drill (Phase 8 acceptance). Restores a dump (default: the newest in BACKUP_DIR) into a
# throwaway Postgres, a clean host in miniature, then compares the published runs' totals there
# with the live database's (python -m app.run_totals). Passes only if they are identical.
# Appends the result to BACKUP_DIR/restore-drills.log: a backup counts once a restore has worked.
# Run monthly from cron, e.g.  0 4 1 * *  /srv/portal/deploy/restore_drill.sh
set -euo pipefail
cd "$(dirname "$0")/.."
BACKUP_DIR=${BACKUP_DIR:-/var/backups/portal}
COMPOSE=${COMPOSE:-docker compose -f docker-compose.yml -f deploy/compose.prod.yml}
NETWORK=${NETWORK:-billing-portal_default}
DUMP=${1:-$(ls -1t "$BACKUP_DIR"/portal-*.dump | head -n 1)}
NAME=portal-restore-drill-$$
# Where the live totals come from; empty = the API service's own settings.
LIVE_DATABASE_URL=${LIVE_DATABASE_URL:-}
work=$(mktemp -d)
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT

docker run -d --name "$NAME" --network "$NETWORK" -e POSTGRES_USER=drill \
    -e POSTGRES_PASSWORD=drill -e POSTGRES_DB=portal postgres:16-alpine >/dev/null
i=0
until docker exec "$NAME" pg_isready -q -U drill -d portal; do
    i=$((i + 1)); [ "$i" -lt 60 ] || { echo "restore drill: Postgres did not start"; exit 1; }
    sleep 1
done
sleep 2  # the image restarts Postgres once after its first start
until docker exec "$NAME" pg_isready -q -U drill -d portal; do sleep 1; done

started=$(date +%s)
docker exec -i "$NAME" pg_restore -U drill -d portal --no-owner --no-privileges --exit-on-error < "$DUMP"
restore_s=$(( $(date +%s) - started ))

totals() {
    if [ -n "$1" ]; then
        $COMPOSE run --rm --no-deps -T -e DATABASE_URL="$1" -e DATABASE_ROLE= api python -m app.run_totals
    else
        $COMPOSE run --rm --no-deps -T api python -m app.run_totals
    fi
}
totals "$LIVE_DATABASE_URL" > "$work/live.json"
totals "postgresql+asyncpg://drill:drill@$NAME:5432/portal" > "$work/restored.json"

months=$(grep -c '^ "[0-9]' "$work/live.json" || true)
if diff "$work/live.json" "$work/restored.json" >/dev/null; then
    result="passed: $months published months identical"
else
    result="FAILED: totals differ"
    diff "$work/live.json" "$work/restored.json" || true
fi
line="$(date -u +%Y-%m-%dT%H:%M:%SZ) $(basename "$DUMP") restore ${restore_s}s $result"
echo "$line" | tee -a "$BACKUP_DIR/restore-drills.log"
case $result in passed*) ;; *) exit 1 ;; esac
