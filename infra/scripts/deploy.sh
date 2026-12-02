#!/usr/bin/env bash
# Deploy a given image sha on the VPS. Runs as the `deploy` user, normally via SSH from
# .github/workflows/deploy.yml. Safe to re-run with the same sha.
#
# Layout under /opt/sid: .env (600), certs/, backups/, infra/docker-compose.yml,
# infra/Caddyfile, deploy.sh, .last_good_sha
#
# Usage: /opt/sid/deploy.sh <40-hex-sha>
set -euo pipefail

SID_DIR=/opt/sid
LAST_GOOD_FILE="$SID_DIR/.last_good_sha"
READY_TIMEOUT_S=60
KEEP_TAGS=3

log() { printf '%s [deploy] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
die() { log "ERROR: $*"; exit 1; }

[ "$#" -eq 1 ] || die "usage: $0 <40-hex-sha>"
SHA="$1"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || die "sha must be 40 lowercase hex characters"

export SID_ENV_FILE="$SID_DIR/.env"
export SID_CERTS_DIR="$SID_DIR/certs"
[ -f "$SID_ENV_FILE" ] || die "$SID_ENV_FILE is missing (run bootstrap-vps.sh and fill it in)"

compose() {
  docker compose --env-file "$SID_ENV_FILE" -f "$SID_DIR/infra/docker-compose.yml" -p sid "$@"
}

# Read a single KEY=value from the env file without sourcing it.
env_value() {
  grep -E "^$1=" "$SID_ENV_FILE" | tail -n 1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' || true
}

PUBLIC_DOMAIN="$(env_value PUBLIC_DOMAIN)"
[ -n "$PUBLIC_DOMAIN" ] || die "PUBLIC_DOMAIN is not set in $SID_ENV_FILE"

# Readiness: first the api container directly, then through Caddy.
api_ready() {
  compose exec -T api python -c \
    "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=3).status == 200 else 1)" \
    >/dev/null 2>&1
}

edge_ready() {
  # -k is acceptable: this is a loopback check (--resolve pins the domain to 127.0.0.1)
  # against the Cloudflare Origin CA cert, which public trust stores do not recognise.
  curl -fsS -o /dev/null --max-time 5 --resolve "$PUBLIC_DOMAIN:443:127.0.0.1" -k \
    "https://$PUBLIC_DOMAIN/api/v1/health/ready" >/dev/null 2>&1
}

wait_ready() {
  local deadline=$((SECONDS + READY_TIMEOUT_S))
  local stage=api
  while [ "$SECONDS" -lt "$deadline" ]; do
    if [ "$stage" = api ] && api_ready; then
      log "api ready (container)"
      stage=edge
    fi
    if [ "$stage" = edge ] && edge_ready; then
      log "ready through Caddy"
      return 0
    fi
    sleep 2
  done
  return 1
}

prune_images() {
  # Remove old sid-api / sid-web tags only; never a blanket prune. `docker image ls`
  # lists newest first. Keep the newest $KEEP_TAGS tags per repo plus current and prev.
  local repo tag n
  local repos
  repos="$(docker image ls --format '{{.Repository}}' | grep -E '^ghcr\.io/[^/]+/sid-(api|web)$' | sort -u || true)"
  for repo in $repos; do
    n=0
    while read -r tag; do
      [ -n "$tag" ] || continue
      [ "$tag" = "<none>" ] && continue
      [ "$tag" = latest ] && continue
      n=$((n + 1))
      [ "$n" -le "$KEEP_TAGS" ] && continue
      [ "$tag" = "$SHA" ] && continue
      [ -n "$prev" ] && [ "$tag" = "$prev" ] && continue
      log "removing old image $repo:$tag"
      docker rmi "$repo:$tag" >/dev/null 2>&1 || log "could not remove $repo:$tag (in use?), skipping"
    done < <(docker image ls "$repo" --format '{{.Tag}}')
  done
}

prev=""
if [ -s "$LAST_GOOD_FILE" ]; then
  prev="$(tr -d '[:space:]' < "$LAST_GOOD_FILE")"
  [[ "$prev" =~ ^[0-9a-f]{40}$ ]] || { log "ignoring malformed $LAST_GOOD_FILE"; prev=""; }
fi
log "deploying $SHA (previous good: ${prev:-none})"

log "step 2/5: pull images"
IMAGE_TAG="$SHA" compose pull api web

log "step 3/5: run migrations (expand-only)"
IMAGE_TAG="$SHA" compose run --rm migrate

# Steps 4-5 share one condition: a failed or partial `up` must reach the rollback below
# instead of exiting via set -e and leaving a half-replaced stack.
log "step 4/5: start services; step 5/5: wait for readiness (up to ${READY_TIMEOUT_S}s)"
if IMAGE_TAG="$SHA" compose up -d --remove-orphans && wait_ready; then
  printf '%s\n' "$SHA" > "$LAST_GOOD_FILE"
  log "deploy of $SHA succeeded; recorded in $LAST_GOOD_FILE"
  prune_images
  log "done"
  exit 0
fi

log "readiness failed for $SHA"
if [ -n "$prev" ]; then
  # No down-migration: schema changes are expand-only, so the previous image runs
  # fine against the already-migrated database.
  log "rolling back to $prev"
  IMAGE_TAG="$prev" compose up -d || log "rollback 'compose up' failed"
  if wait_ready; then
    log "rollback to $prev is healthy"
  else
    log "rollback to $prev is NOT healthy; manual intervention needed"
  fi
else
  log "no previous good sha recorded; nothing to roll back to"
fi
exit 1
