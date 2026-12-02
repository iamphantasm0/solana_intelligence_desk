# Runbook

Solo-operator guide for Solana Intelligence Desk. Production is one VPS running Docker Compose (Caddy, web, api, postgres, redis) behind Cloudflare. Images are `ghcr.io/iamphantasm0/sid-api` and `sid-web`.

## First-time setup

1. **Cloudflare.**
   1. Add a proxied (orange cloud) `A` record for the site hostname pointing at the VPS IP.
   2. SSL/TLS mode: **Full (strict)**.
   3. SSL/TLS, Origin Server: create an Origin CA certificate for the hostname. Keep the PEM and key for step 4.
2. **Deploy keypair (on your machine).** One dedicated key, no passphrase because CI uses it:
   ```bash
   ssh-keygen -t ed25519 -N "" -C "sid-deploy" -f ./sid_deploy
   ```
3. **Bootstrap the VPS** (Ubuntu 22.04/24.04 or Debian 12, as root). Copy `infra/scripts/bootstrap-vps.sh` and `sid_deploy.pub` over, then:
   ```bash
   sudo ./bootstrap-vps.sh ./sid_deploy.pub
   ```
   From a second terminal, confirm `ssh -i ./sid_deploy deploy@<host>` works. Only then optionally lock root login with `sudo ./bootstrap-vps.sh --lock-root ./sid_deploy.pub`. Re-running is safe; an existing `/opt/sid/.env` is never overwritten.
4. **Origin certificate.** On the VPS as `deploy`:
   ```bash
   install -m 600 /dev/null /opt/sid/certs/origin.key   # then paste the private key
   install -m 600 /dev/null /opt/sid/certs/origin.pem   # then paste the certificate
   ```
5. **Fill `/opt/sid/.env`** (mode 600). Replace every `CHANGE_ME`: `GHCR_OWNER` (`iamphantasm0`), `SITE_ADDRESS` and `PUBLIC_DOMAIN` (the hostname), `PUBLIC_BASE_URL`, `COINGECKO_API_KEY`, and the Postgres password (set the same value inside `DATABASE_URL`).
6. **GitHub secrets** (repo Settings, Secrets and variables, Actions; or on the `production` environment):

   | Secret | Value |
   |---|---|
   | `VPS_HOST` | VPS hostname or IP |
   | `VPS_USER` | `deploy` |
   | `VPS_SSH_KEY` | full contents of `sid_deploy` (private key) |
   | `VPS_SSH_KNOWN_HOSTS` | output of `ssh-keyscan -t ed25519 <host>` |

   Get known_hosts from a trusted network and compare the fingerprint with the VPS console (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`):
   ```bash
   ssh-keyscan -t ed25519 <host>
   ```
7. **GitHub environment.** Settings, Environments, New environment `production`. Optionally add yourself as a required reviewer to gate deploys.
8. **Merge to `main`.** CI runs, then Deploy builds and pushes both images.
9. **GHCR visibility.** After the first push, open each package (`sid-api`, `sid-web`) in GitHub Packages, Package settings, and set visibility to **public** (the repo is public and the images hold no secrets). Alternative: keep them private and on the VPS run `docker login ghcr.io` as `deploy` with a read-only PAT (`read:packages`).
10. Re-run the failed Deploy job if the first pull failed on visibility.

## Deploy flow

1. A push to `main` runs CI. When CI succeeds, the Deploy workflow starts (`workflow_run`).
2. `build-push` builds `sid-api` and `sid-web`, tagged with the full commit sha and `latest`.
3. `deploy` copies `infra/docker-compose.yml`, `infra/Caddyfile` and `infra/scripts/deploy.sh` to `/opt/sid/` over SSH, then runs `/opt/sid/deploy.sh <sha>`.
4. `deploy.sh` pulls images, runs `alembic upgrade head`, runs `up -d`, then polls readiness for 60 s (api container, then through Caddy). On failure it restarts the previous good sha and exits 1.
5. Migrations are expand-only (CI migration lint), so rolling back needs no down-migration.

**Manual deploy:** Actions, Deploy, Run workflow, optionally enter a full 40-char sha (default is the selected ref's head). The sha's images must already exist in GHCR (they are built by the same run).

## Manual rollback

On the VPS as `deploy`, with the previous good sha (see `git log`, or `cat /opt/sid/.last_good_sha` for the current one):

```bash
/opt/sid/deploy.sh <previous-40-char-sha>
```

The image for that sha must still be pullable (GHCR keeps it).

## Logs and status

```bash
C="docker compose --env-file /opt/sid/.env -f /opt/sid/infra/docker-compose.yml -p sid"
SID_ENV_FILE=/opt/sid/.env SID_CERTS_DIR=/opt/sid/certs $C ps
SID_ENV_FILE=/opt/sid/.env SID_CERTS_DIR=/opt/sid/certs $C logs -f --tail=100 api
SID_ENV_FILE=/opt/sid/.env SID_CERTS_DIR=/opt/sid/certs $C logs -f --tail=100 caddy
cat /opt/sid/.last_good_sha
curl -sk --resolve <host>:443:127.0.0.1 https://<host>/api/v1/health/ready
```

If `GHCR_OWNER` or `SITE_ADDRESS` errors appear, the `--env-file` flag is missing.

## Local dev commands

```bash
# Start the full stack (web on http://localhost:8080)
docker compose --env-file infra/dev.env -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up --build -d
# Migrations
docker compose --env-file infra/dev.env -f infra/docker-compose.yml -f infra/docker-compose.dev.yml run --rm migrate
# Only the datastores (for backend tests on 127.0.0.1:5432 / 6379)
docker compose --env-file infra/dev.env -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up -d postgres redis
# Backend checks
cd backend && uv run ruff check app tests migrations && uv run mypy app && uv run pytest -q
# Regenerate the committed OpenAPI file after API changes
cd backend && uv run python scripts/export_openapi.py ../frontend/src/lib/api/openapi.json
```

The dev api reads `backend/.env` (holds the CoinGecko key; never commit it).

## Backups (Task 3.3)

Placeholder. Postgres dump schedule, `/opt/sid/backups` retention and restore drill to be documented in Task 3.3.

## Ops hardening (Phase 6)

Placeholder. fail2ban, unattended-upgrades, log rotation and alerting to be added in Phase 6.
