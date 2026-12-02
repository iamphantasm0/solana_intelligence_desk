#!/usr/bin/env bash
# Non-invasive, idempotent setup of /opt/sid on the SHARED VPS. Run as the deploy user.
# Needs sudo only to create and chown /opt/sid. It does NOT touch UFW, sshd, Docker
# installation, users, or the host Caddy, and never overwrites an existing /opt/sid/.env.
#
# Usage: ./setup-vps.sh        (no sudo needed if /opt/sid already exists and is writable)
set -euo pipefail

SID_DIR=/opt/sid
APP_DIR="$SID_DIR/app"
REPO_URL=https://github.com/iamphantasm0/solana_intelligence_desk.git
WEB_PORT=3310
API_PORT=8310

log() { printf '%s [setup] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
die() { log "ERROR: $*"; exit 1; }

[ "$(id -u)" -ne 0 ] || die "run as the deploy user, not root (sudo is used only for /opt/sid)"

command -v docker >/dev/null 2>&1 || die "docker is not installed"
docker compose version >/dev/null 2>&1 || die "docker compose plugin is not installed"
command -v git >/dev/null 2>&1 || die "git is not installed"

# --- /opt/sid ----------------------------------------------------------------------------
if [ ! -d "$SID_DIR" ] || [ ! -w "$SID_DIR" ]; then
  log "creating $SID_DIR (sudo needed once for mkdir and chown)"
  sudo mkdir -p "$SID_DIR"
  sudo chown "$(id -un):$(id -gn)" "$SID_DIR"
fi
mkdir -p "$SID_DIR/backups"

# --- repo --------------------------------------------------------------------------------
if [ ! -d "$APP_DIR/.git" ]; then
  log "cloning $REPO_URL to $APP_DIR"
  git clone "$REPO_URL" "$APP_DIR"
else
  log "$APP_DIR is already a git clone; leaving it"
fi

# --- env file ----------------------------------------------------------------------------
if [ ! -e "$SID_DIR/.env" ]; then
  [ -f "$APP_DIR/.env.example" ] || die "$APP_DIR/.env.example not found"
  log "creating $SID_DIR/.env from .env.example (mode 600)"
  (umask 177 && cp "$APP_DIR/.env.example" "$SID_DIR/.env")
  chmod 600 "$SID_DIR/.env"
else
  log "$SID_DIR/.env exists; leaving it untouched"
fi

# --- ports -------------------------------------------------------------------------------
for p in "$WEB_PORT" "$API_PORT"; do
  listener="$(ss -ltnH "sport = :$p" 2>/dev/null || true)"
  if [ -n "$listener" ]; then
    log "WARNING: port $p is already in use:"
    printf '    %s\n' "$listener"
    log "set SID_WEB_PORT / SID_API_PORT in $SID_DIR/.env (and the host Caddy block) to free ports"
  else
    log "port $p is free"
  fi
done

cat <<NEXT

Next steps:
  1. Create a DNS A record for the SID domain pointing at this server (before the Caddy reload).
  2. Edit $SID_DIR/.env: COINGECKO_API_KEY, POSTGRES_PASSWORD (same value inside DATABASE_URL),
     DATABASE_URL host must be 'postgres', PUBLIC_DOMAIN / PUBLIC_BASE_URL, ENV=prod.
  3. First deploy:  cd $APP_DIR && infra/scripts/deploy.sh
  4. Add the host Caddy site block (manual, see docs/runbook.md): infra/caddy/sid.caddy
NEXT
