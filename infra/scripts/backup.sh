#!/usr/bin/env bash
# Verified Postgres backup for project `sid` on the SHARED VPS. Run as the deploy user (cron):
#   17 3 * * * /opt/sid/app/infra/scripts/backup.sh >> /opt/sid/backups/backup.log 2>&1
#
# Dumps the `sid` database (custom format), proves the dump is readable with
# `pg_restore --list`, moves it into place atomically and keeps the newest 7.
# Optional in the env file: BACKUP_FAIL_PING_URL, called (curl) when a backup fails.
#
# Safety: touches only the compose project `sid` and files named sid-YYYYMMDD-HHMMSS.dump in
# the backup dir. Overrides for local testing: SID_ENV_FILE, SID_COMPOSE_FILE,
# SID_COMPOSE_EXTRA (an extra -f file), SID_BACKUP_DIR.
set -Eeuo pipefail

PROJECT=sid
ENV_FILE="${SID_ENV_FILE:-/opt/sid/.env}"
COMPOSE_FILE="${SID_COMPOSE_FILE:-/opt/sid/app/infra/docker-compose.yml}"
COMPOSE_EXTRA="${SID_COMPOSE_EXTRA:-}"
BACKUP_DIR="${SID_BACKUP_DIR:-/opt/sid/backups}"
KEEP=7

log() { printf '%s [backup] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

TMP_FILE=""
FAILED=0
PING_URL=""

fail() {
  local msg="$1"
  if [ "$FAILED" -eq 0 ]; then
    FAILED=1
    log "ERROR: $msg"
    [ -z "$TMP_FILE" ] || rm -f -- "$TMP_FILE"
    if [ -n "$PING_URL" ]; then
      curl -fsS -m 10 --retry 2 "$PING_URL" >/dev/null 2>&1 || log "failure ping could not be delivered"
    fi
  fi
  exit 1
}
trap 'fail "command failed at line $LINENO"' ERR
trap '[ -z "$TMP_FILE" ] || rm -f -- "$TMP_FILE"' EXIT

# Read a single KEY=value from the env file without sourcing it.
env_value() {
  { grep -E "^$1=" "$ENV_FILE" || true; } | tail -n 1 | cut -d= -f2- | tr -d '\r' | sed -e 's/^"//' -e 's/"$//'
}

[ "$PROJECT" = sid ] || fail "compose project must be 'sid'"
[ -f "$ENV_FILE" ] || fail "$ENV_FILE is missing"
[ -f "$COMPOSE_FILE" ] || fail "$COMPOSE_FILE is missing"

PING_URL="$(env_value BACKUP_FAIL_PING_URL)"
POSTGRES_USER="$(env_value POSTGRES_USER)"
POSTGRES_DB="$(env_value POSTGRES_DB)"
[ -n "$POSTGRES_USER" ] || fail "POSTGRES_USER not set in $ENV_FILE"
[ -n "$POSTGRES_DB" ] || fail "POSTGRES_DB not set in $ENV_FILE"

compose_args=(-p "$PROJECT" --env-file "$ENV_FILE" -f "$COMPOSE_FILE")
[ -z "$COMPOSE_EXTRA" ] || compose_args+=(-f "$COMPOSE_EXTRA")
compose() { docker compose "${compose_args[@]}" "$@"; }

umask 077
mkdir -p -- "$BACKUP_DIR"
chmod 700 -- "$BACKUP_DIR" 2>/dev/null || true

STAMP="$(date +%Y%m%d-%H%M%S)"
TMP_FILE="$BACKUP_DIR/.sid-$STAMP.dump.tmp"
FINAL_FILE="$BACKUP_DIR/sid-$STAMP.dump"
[ ! -e "$FINAL_FILE" ] || fail "$FINAL_FILE already exists"

log "dumping database '$POSTGRES_DB' (project $PROJECT)"
compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$TMP_FILE"
chmod 600 -- "$TMP_FILE"

[ -s "$TMP_FILE" ] || fail "dump is empty"

log "verifying dump with pg_restore --list"
compose exec -T postgres pg_restore --list < "$TMP_FILE" >/dev/null

mv -- "$TMP_FILE" "$FINAL_FILE"
TMP_FILE=""

# Retention: newest $KEEP files matching exactly sid-YYYYMMDD-HHMMSS.dump (names sort by time).
shopt -s nullglob
files=("$BACKUP_DIR"/sid-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9].dump)
if [ "${#files[@]}" -gt "$KEEP" ]; then
  for f in "${files[@]:0:${#files[@]}-KEEP}"; do
    log "removing old backup $f"
    rm -f -- "$f"
  done
fi

size="$(wc -c < "$FINAL_FILE" | tr -d ' ')"
log "backup ok: $FINAL_FILE (${size} bytes)"
