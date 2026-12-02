#!/usr/bin/env bash
# One-time (idempotent) VPS bootstrap. Run as root on Ubuntu 22.04/24.04 or Debian 12.
#
# Usage: sudo ./bootstrap-vps.sh [--lock-root] (<deploy-public-key-file> | "<ssh public key>")
#
# Phase 6 TODO (intentionally not done here): fail2ban and unattended-upgrades.
set -euo pipefail

DEPLOY_USER=deploy
SID_DIR=/opt/sid
LOCK_ROOT=0
KEY_ARG=""

log() { printf '%s [bootstrap] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
die() { log "ERROR: $*"; exit 1; }

for arg in "$@"; do
  case "$arg" in
    --lock-root) LOCK_ROOT=1 ;;
    -*) die "unknown option: $arg" ;;
    *) KEY_ARG="$arg" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "run as root"
[ -n "$KEY_ARG" ] || die "usage: $0 [--lock-root] <public-key-file | 'ssh-ed25519 AAAA... comment'>"

if [ -f "$KEY_ARG" ]; then
  PUBKEY="$(head -n 1 "$KEY_ARG")"
else
  PUBKEY="$KEY_ARG"
fi
[[ "$PUBKEY" =~ ^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp[0-9]+)\ [A-Za-z0-9+/=]+ ]] \
  || die "does not look like an SSH public key"

# --- OS check -------------------------------------------------------------------------
[ -r /etc/os-release ] || die "cannot detect OS"
# shellcheck disable=SC1091
. /etc/os-release
case "${ID:-}:${VERSION_ID:-}" in
  ubuntu:22.04 | ubuntu:24.04 | debian:12) ;;
  *) die "unsupported OS ${ID:-?} ${VERSION_ID:-?} (need Ubuntu 22.04/24.04 or Debian 12)" ;;
esac
CODENAME="${VERSION_CODENAME:-}"
[ -n "$CODENAME" ] || die "no VERSION_CODENAME in /etc/os-release"
log "OS ok: $PRETTY_NAME"

export DEBIAN_FRONTEND=noninteractive

# --- Docker Engine + compose plugin (Docker's official apt repo) ----------------------
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  log "installing Docker Engine"
  apt-get update -y
  apt-get install -y ca-certificates curl ufw openssh-server
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  ARCH="$(dpkg --print-architecture)"
  printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/%s %s stable\n' \
    "$ARCH" "$ID" "$CODENAME" > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
else
  log "docker and compose plugin already installed"
  apt-get install -y ufw openssh-server
fi
systemctl enable --now docker

# --- deploy user ----------------------------------------------------------------------
if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
  log "creating user $DEPLOY_USER"
  adduser --disabled-password --gecos "" "$DEPLOY_USER"
fi
usermod -aG docker "$DEPLOY_USER"

SSH_DIR="/home/$DEPLOY_USER/.ssh"
install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$SSH_DIR"
touch "$SSH_DIR/authorized_keys"
if ! grep -qxF "$PUBKEY" "$SSH_DIR/authorized_keys"; then
  printf '%s\n' "$PUBKEY" >> "$SSH_DIR/authorized_keys"
  log "added key to authorized_keys"
fi
chown "$DEPLOY_USER:$DEPLOY_USER" "$SSH_DIR/authorized_keys"
chmod 600 "$SSH_DIR/authorized_keys"

# --- UFW ------------------------------------------------------------------------------
log "configuring UFW"
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

# --- sshd hardening -------------------------------------------------------------------
SSHD_DROPIN=/etc/ssh/sshd_config.d/60-sid.conf
install -d -m 755 /etc/ssh/sshd_config.d
{
  echo "PasswordAuthentication no"
  echo "KbdInteractiveAuthentication no"
  if [ "$LOCK_ROOT" -eq 1 ]; then
    echo "PermitRootLogin no"
  fi
} > "$SSHD_DROPIN"
chmod 644 "$SSHD_DROPIN"
if [ "$LOCK_ROOT" -eq 1 ]; then
  log "WARNING: --lock-root disables root SSH login. Confirm 'ssh $DEPLOY_USER@<host>' works"
  log "WARNING: from another terminal BEFORE closing this session, or you may be locked out."
fi
sshd -t || { rm -f "$SSHD_DROPIN"; die "sshd config invalid; drop-in removed"; }
systemctl reload ssh 2>/dev/null || systemctl reload sshd
log "sshd reloaded"

# --- /opt/sid -------------------------------------------------------------------------
install -d -m 755 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$SID_DIR"
install -d -m 755 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$SID_DIR/infra" "$SID_DIR/backups"
install -d -m 750 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$SID_DIR/certs"

if [ ! -e "$SID_DIR/.env" ]; then
  log "creating $SID_DIR/.env template (fill it in)"
  umask 177
  cat > "$SID_DIR/.env" <<'ENVTPL'
# Production environment. Mode 600. Fill every CHANGE_ME value.
# --- compose interpolation ---
GHCR_OWNER=CHANGE_ME_github_owner_lowercase
SITE_ADDRESS=CHANGE_ME_sid.example.com
PUBLIC_DOMAIN=CHANGE_ME_sid.example.com
# --- app ---
COINGECKO_API_KEY=CHANGE_ME
CG_BASE_URL=https://pro-api.coingecko.com/api/v3
CG_RATE_LIMIT_PER_MIN=400
CG_MONTHLY_BUDGET=500000
CG_SCHEDULED_MONTHLY_CAP=30000
CORE_SET_SIZE=100
WATCH_REFRESH_CAP=50
PUBLIC_BASE_URL=https://CHANGE_ME_sid.example.com
SIWS_CHAIN_ID=mainnet
SESSION_TTL_SECONDS=604800
ENV=prod
# --- postgres (DATABASE_URL must use the same credentials) ---
POSTGRES_USER=sid
POSTGRES_PASSWORD=CHANGE_ME
POSTGRES_DB=sid
DATABASE_URL=postgresql+asyncpg://sid:CHANGE_ME@postgres:5432/sid
REDIS_URL=redis://redis:6379/0
ENVTPL
  chown "$DEPLOY_USER:$DEPLOY_USER" "$SID_DIR/.env"
  chmod 600 "$SID_DIR/.env"
else
  log "$SID_DIR/.env exists; leaving it untouched"
fi

log "bootstrap complete. Next: place origin.pem/origin.key in $SID_DIR/certs and fill $SID_DIR/.env"
