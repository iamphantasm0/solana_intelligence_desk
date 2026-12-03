#!/usr/bin/env bash
# Prove a backup restores, without touching the live database:
#   infra/scripts/restore-check.sh /opt/sid/backups/sid-YYYYMMDD-HHMMSS.dump
# Uses a throwaway postgres container: no published ports, no volume, no compose.
# Exits non-zero if the restore fails.
set -Eeuo pipefail

IMAGE=postgres:16-alpine
NAME="sid-restore-check-$$"

log() { printf '%s [restore-check] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
die() { log "ERROR: $*"; exit 1; }

[ "$#" -eq 1 ] || die "usage: $0 <dump-file>"
DUMP="$1"
[ -f "$DUMP" ] && [ -s "$DUMP" ] || die "dump '$DUMP' is missing or empty"

started=0
cleanup() {
  if [ "$started" -eq 1 ]; then
    docker rm -f "$NAME" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT
trap 'die "command failed at line $LINENO"' ERR

log "starting throwaway container $NAME"
docker run -d --rm --name "$NAME" -e POSTGRES_PASSWORD=x "$IMAGE" >/dev/null
started=1

ready=0
for _ in $(seq 1 60); do
  # The entrypoint restarts postgres after init; require two consecutive successes.
  if docker exec "$NAME" pg_isready -U postgres -q 2>/dev/null; then
    sleep 2
    if docker exec "$NAME" pg_isready -U postgres -q 2>/dev/null; then ready=1; break; fi
  fi
  sleep 1
done
[ "$ready" -eq 1 ] || die "postgres did not become ready"

docker exec "$NAME" createdb -U postgres restorecheck

log "restoring $DUMP"
docker exec -i "$NAME" pg_restore -U postgres --no-owner -d restorecheck --exit-on-error < "$DUMP" \
  || die "pg_restore failed"

q() { docker exec "$NAME" psql -U postgres -d restorecheck -tAc "$1"; }

log "tokens: $(q 'SELECT count(*) FROM tokens')"
if [ "$(q "SELECT to_regclass('public.volume_baselines') IS NOT NULL")" = t ]; then
  log "volume_baselines: $(q 'SELECT count(*) FROM volume_baselines')"
fi
log "restore check passed"
