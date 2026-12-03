#!/usr/bin/env bash
# Manual deploy on the SHARED VPS. Run as the deploy user from /opt/sid/app (the git clone):
#   cd /opt/sid/app && infra/scripts/deploy.sh [git-ref]      # default ref: origin/main
# Rollback: infra/scripts/deploy.sh <previous sha>.
#
# Images are built here from the checked-out source (no registry). The build needs about
# 1.5 GB of free RAM.
#
# Safety: touches only the compose project `sid`, its sid-api/sid-web image tags, and
# /opt/sid. It never runs down -v or any prune, and never reads anything of the other apps.
set -euo pipefail

SID_DIR=/opt/sid
APP_DIR="$SID_DIR/app"
ENV_FILE="$SID_DIR/.env"
COMPOSE_FILE="$APP_DIR/infra/docker-compose.yml"
LAST_GOOD_FILE="$SID_DIR/.last_good_sha"
PROJECT=sid
READY_TIMEOUT_S=60
KEEP_TAGS=3
MIN_FREE_MB=1200

log() { printf '%s [deploy] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
die() { log "ERROR: $*"; exit 1; }

[ "$#" -le 1 ] || die "usage: $0 [git-ref]"
REF="${1:-origin/main}"
[[ "$REF" =~ ^[A-Za-z0-9._/-]+$ ]] || die "git ref contains unexpected characters"
[[ "$REF" != -* ]] || die "git ref must not start with '-'"

compose() {
  docker compose -p "$PROJECT" --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"
}

# Read a single KEY=value from the env file without sourcing it.
env_value() {
  grep -E "^$1=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' || true
}

exec 9>"$SID_DIR/.deploy.lock"
flock -n 9 || die "another deploy is running"

# --- guards ------------------------------------------------------------------------------
[ "$PROJECT" = sid ] || die "compose project must be 'sid'"
[ "$(pwd -P)" = "$APP_DIR" ] || die "run from $APP_DIR (currently $(pwd -P))"
[ -f "$ENV_FILE" ] || die "$ENV_FILE is missing (run infra/scripts/setup-vps.sh and fill it in)"
[ "$(stat -c '%a' "$ENV_FILE")" = 600 ] || die "$ENV_FILE must be mode 600 (chmod 600 $ENV_FILE)"
export SID_ENV_FILE="$ENV_FILE"

# Host ports: shell env wins, then the env file, then the defaults.
WEB_PORT="${SID_WEB_PORT:-$(env_value SID_WEB_PORT)}"
API_PORT="${SID_API_PORT:-$(env_value SID_API_PORT)}"
WEB_PORT="${WEB_PORT:-3310}"
API_PORT="${API_PORT:-8310}"
export SID_WEB_PORT="$WEB_PORT" SID_API_PORT="$API_PORT"
for p in "$WEB_PORT" "$API_PORT"; do
  [[ "$p" =~ ^[0-9]+$ ]] || die "port '$p' is not numeric"
  { [ "$p" -ne 8080 ] && [ "$p" -ne 3000 ]; } || die "port $p is reserved for another app on this host"
done

# Required settings: print names and OK/MISSING only, never values. Fail closed.
missing=0
for key in COINGECKO_API_KEY POSTGRES_PASSWORD PUBLIC_DOMAIN PUBLIC_BASE_URL ENV; do
  val="$(env_value "$key")"
  case "$val" in
    "" | replace-me | change-me) log "  $key: MISSING"; missing=1 ;;
    *) log "  $key: OK" ;;
  esac
done
unset val
[ "$missing" -eq 0 ] || die "fill the MISSING settings in $ENV_FILE"
[ "$(env_value ENV)" = prod ] || die "ENV in $ENV_FILE must be prod"

# Compose builds DATABASE_URL from POSTGRES_PASSWORD, so it must be URL-safe and not the placeholder.
PG_PASSWORD="$(env_value POSTGRES_PASSWORD)"
[[ "$PG_PASSWORD" =~ ^[A-Za-z0-9._~-]+$ ]] || die "POSTGRES_PASSWORD in $ENV_FILE must be set and URL-safe (use: openssl rand -hex 24)"
[ "$PG_PASSWORD" != change-me ] || die "POSTGRES_PASSWORD in $ENV_FILE is still the placeholder (use: openssl rand -hex 24)"
unset PG_PASSWORD

PUBLIC_DOMAIN="$(env_value PUBLIC_DOMAIN)"

api_ready() { curl -fsS --max-time 5 "http://127.0.0.1:${API_PORT}/api/v1/health/ready" >/dev/null 2>&1; }
web_ready() { curl -fsS --max-time 5 -o /dev/null "http://127.0.0.1:${WEB_PORT}/" >/dev/null 2>&1; }

wait_ready() {
  local deadline=$((SECONDS + READY_TIMEOUT_S))
  while [ "$SECONDS" -lt "$deadline" ]; do
    if api_ready && web_ready; then
      log "api and web are ready"
      return 0
    fi
    sleep 2
  done
  return 1
}

prune_images() {
  # Only sid-api / sid-web tags, by explicit repo:tag. `docker image ls` lists newest first.
  # Keep the newest $KEEP_TAGS per repo plus current and prev. Never a blanket prune.
  local repo tag n
  for repo in sid-api sid-web; do
    n=0
    while read -r tag; do
      [ -n "$tag" ] || continue
      [ "$tag" = "<none>" ] && continue
      [ "$tag" = dev ] && continue
      n=$((n + 1))
      [ "$n" -le "$KEEP_TAGS" ] && continue
      [ "$tag" = "$SHA" ] && continue
      [ -n "$prev" ] && [ "$tag" = "$prev" ] && continue
      log "removing old image $repo:$tag"
      docker rmi "$repo:$tag" >/dev/null 2>&1 || log "could not remove $repo:$tag (in use?), skipping"
    done < <(docker image ls "$repo" --format '{{.Tag}}')
  done
}

# --- step 1: source ----------------------------------------------------------------------
log "step 1/5: fetch and check out $REF"
git fetch --prune origin
git checkout --detach "$REF"
SHA="$(git rev-parse HEAD)"

prev=""
if [ -s "$LAST_GOOD_FILE" ]; then
  prev="$(tr -d '[:space:]' < "$LAST_GOOD_FILE")"
  [[ "$prev" =~ ^[0-9a-f]{40}$ ]] || { log "ignoring malformed $LAST_GOOD_FILE"; prev=""; }
fi
log "deploying $SHA (previous good: ${prev:-none})"

# --- step 2: build -----------------------------------------------------------------------
avail_mb="$(free -m | awk '/^Mem:/ {print $7}')"
if [ -n "$avail_mb" ] && [ "$avail_mb" -lt "$MIN_FREE_MB" ]; then
  log "WARNING: only ${avail_mb} MB RAM available; the image build needs about 1.5 GB. Another app shares this host."
fi
log "step 2/5: build images (sid-api:$SHA, sid-web:$SHA)"
IMAGE_TAG="$SHA" compose build api web

# --- step 3: migrate ---------------------------------------------------------------------
log "step 3/5: run migrations (expand-only)"
IMAGE_TAG="$SHA" compose run --rm migrate

# Steps 4-5 share one condition: a failed or partial `up` must reach the rollback below
# instead of exiting via set -e and leaving a half-replaced stack.
log "step 4/5: start services; step 5/5: wait for readiness (up to ${READY_TIMEOUT_S}s)"
if IMAGE_TAG="$SHA" compose up -d --no-build --remove-orphans && wait_ready; then
  printf '%s\n' "$SHA" > "$LAST_GOOD_FILE"
  log "deploy of $SHA succeeded; recorded in $LAST_GOOD_FILE"
  prune_images
  if [ -n "$PUBLIC_DOMAIN" ]; then
    if curl -fsS --max-time 10 -o /dev/null "https://$PUBLIC_DOMAIN/api/v1/health/ready"; then
      log "public URL https://$PUBLIC_DOMAIN is reachable"
    else
      log "WARNING: https://$PUBLIC_DOMAIN/api/v1/health/ready failed (DNS or host Caddy block not set up yet? see docs/runbook.md). Not a deploy failure."
    fi
  fi
  log "done"
  exit 0
fi

log "readiness failed for $SHA"
if [ -z "$prev" ]; then
  log "no previous good sha recorded; nothing to roll back to"
elif ! docker image inspect "sid-api:$prev" >/dev/null 2>&1 || ! docker image inspect "sid-web:$prev" >/dev/null 2>&1; then
  log "ERROR: images sid-api:$prev and/or sid-web:$prev are missing locally; SKIPPING rollback (it never builds). Redeploy the old ref by hand: infra/scripts/deploy.sh $prev"
else
  # No down-migration: schema changes are expand-only, so the previous image runs
  # fine against the already-migrated database. Never build here: use the existing images.
  log "rolling back to $prev"
  IMAGE_TAG="$prev" compose up -d --no-build --pull never || log "rollback 'compose up' failed"
  if wait_ready; then
    log "rollback to $prev is healthy"
  else
    log "rollback to $prev is NOT healthy; manual intervention needed"
  fi
fi
exit 1
