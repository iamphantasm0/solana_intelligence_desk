# Runbook

Solo-operator guide for Solana Intelligence Desk (SID). Production is the Docker Compose project `sid` on a **shared VPS** that also runs a live, real-money app (Cypra). Deploys are manual and images are built on the VPS from the checked-out source: no registry, no GitHub Actions (parked in `infra/deferred/github-actions/`).

Layout on the VPS:

| Path / thing | Purpose |
|---|---|
| `/opt/sid/app` | git clone of this repo (deploys run from here) |
| `/opt/sid/.env` | production env file, mode 600 |
| `/opt/sid/.last_good_sha` | sha of the last healthy deploy |
| `/opt/sid/backups` | database dumps (Task 3.3) |
| `127.0.0.1:3310` | web (Next.js) |
| `127.0.0.1:8310` | api (FastAPI) |
| host Caddy (systemd, `/etc/caddy/Caddyfile`) | HTTPS and routing: `/api/*` to 8310, rest to 3310 |

Ports 8080 and 3000 belong to the other app and must never be used by SID.

## First-time setup

1. **DNS first.** Create an `A` record `sid.iamphantasm0.xyz` (or your chosen domain) pointing at the VPS IP. It must resolve before the Caddy reload in step 5, otherwise automatic HTTPS cannot get a certificate.
2. **Run setup** as the deploy user. It checks docker/compose, creates `/opt/sid`, clones the repo to `/opt/sid/app`, creates `/opt/sid/.env` (mode 600, never overwritten) and checks that ports 3310/8310 are free. It needs `sudo` only to create and chown `/opt/sid`.
   ```bash
   curl -fsSLO https://raw.githubusercontent.com/iamphantasm0/solana_intelligence_desk/main/infra/scripts/setup-vps.sh
   bash setup-vps.sh
   ```
3. **Fill `/opt/sid/.env`.** Set `COINGECKO_API_KEY`, `ENV=prod`, `PUBLIC_DOMAIN` (hostname only), `PUBLIC_BASE_URL` (`https://<hostname>`), and `POSTGRES_PASSWORD` (generate it with `openssl rand -hex 24`; it must be URL-safe, and `deploy.sh` refuses the placeholder). Leave `DATABASE_URL` and `REDIS_URL` alone: compose sets them for the api, worker and migrate containers, building `DATABASE_URL` from the `POSTGRES_*` values, so the password lives in one place. The password only takes effect when the database volume is first created; to change it later, also run `ALTER USER` inside Postgres. Keep `SID_WEB_PORT`/`SID_API_PORT` at 3310/8310 unless those are taken. Check `ls -l /opt/sid/.env` shows `-rw-------`.
4. **First deploy** (builds both images, needs about 1.5 GB free RAM):
   ```bash
   cd /opt/sid/app && infra/scripts/deploy.sh
   curl -fsS http://127.0.0.1:8310/api/v1/health/ready
   curl -fsSI http://127.0.0.1:3310/ | head -1
   ```
5. **Add the host Caddy site block** (next section), then check `https://<hostname>/`.

## Adding the host Caddy site block

The host Caddy is shared. **Never restart caddy, never edit the Cypra blocks, never replace the file.** Only append, validate, then reload.

The block to append is `infra/caddy/sid.caddy` (edit the hostname in a copy if you use a different domain). The DNS A record must already exist.

```bash
# 1. Back up the current config (timestamped)
BAK=/etc/caddy/Caddyfile.bak.$(date +%Y%m%d-%H%M%S)
sudo cp -p /etc/caddy/Caddyfile "$BAK"

# 2. APPEND the SID site block (never overwrite)
# Append once only (skip if the block is already there), with a blank line before it:
if sudo grep -q '^sid.iamphantasm0.xyz {' /etc/caddy/Caddyfile; then
  echo 'already present, not appending'
else
  echo '' | sudo tee -a /etc/caddy/Caddyfile > /dev/null
  sudo tee -a /etc/caddy/Caddyfile < /opt/sid/app/infra/caddy/sid.caddy > /dev/null
fi
# Check the end of the file: the SID block, and nothing else changed above it
sudo diff "$BAK" /etc/caddy/Caddyfile

# 3. Validate the whole config
sudo caddy validate --adapter caddyfile --config /etc/caddy/Caddyfile

# 4. Only if validate passed: graceful reload (NEVER restart)
sudo systemctl reload caddy

# 5. If validate FAILED: restore the backup and do not reload
sudo cp -p "$BAK" /etc/caddy/Caddyfile
```

Notes:

- Run step 5 only on a validate failure. After it, re-run `caddy validate` to confirm the restored file is valid.
- If the reload itself misbehaves, restore the backup with the same `cp` and run `sudo systemctl reload caddy` again. Still no restart.
- The block has no `tls` line and no global options: Caddy obtains certificates automatically. SID needs no certs.
- Check afterwards: `curl -fsS https://<hostname>/api/v1/health/ready`, and confirm the Cypra hosts still answer (read-only `curl -I`).

## Deploy

On the VPS as the deploy user:

```bash
cd /opt/sid/app
infra/scripts/deploy.sh              # origin/main
infra/scripts/deploy.sh <branch|tag|sha>
```

The script: checks guards (project `sid`, `/opt/sid/.env` exists with mode 600, ports not 8080/3000), fetches and checks out the ref detached, builds `sid-api:<sha>` and `sid-web:<sha>`, runs `alembic upgrade head`, starts the stack and polls readiness for 60 s (api `/api/v1/health/ready` and web `/` on loopback). On failure it brings the previous good sha back and exits 1. On success it records `.last_good_sha`, removes old `sid-api`/`sid-web` tags beyond the newest 3 (current and previous are always kept) and warns, without failing, if the public URL is not reachable yet.

Migrations are expand-only (enforced by `backend/scripts/lint_migrations.py`), so older images run against the current schema and no down-migration is needed.

## Rollback

```bash
cat /opt/sid/.last_good_sha           # current good sha
cd /opt/sid/app && git log --oneline -10
infra/scripts/deploy.sh <previous-sha>
```

The previous image tag is usually still present, but the script rebuilds from source anyway.

## Logs and status

```bash
C="docker compose -p sid --env-file /opt/sid/.env -f /opt/sid/app/infra/docker-compose.yml"
$C ps
$C logs -f --tail=100 api
$C logs -f --tail=100 web
cat /opt/sid/.last_good_sha
curl -fsS https://<hostname>/api/v1/health/ready
```

Always include `-p sid`. Host Caddy logs: `journalctl -u caddy -n 100 --no-pager` (read-only).

## Safety on the shared host

Checklist before touching anything on the VPS:

- [ ] SID publishes only on `127.0.0.1`, ports 3310 and 8310. Never 8080, 3000, 80 or 443.
- [ ] Compose project is `sid`, folder is `/opt/sid`. Never reference the other app's folder or project.
- [ ] Never run `docker compose down -v`, `docker system prune`, `docker volume prune`, `docker image prune`, or any blanket prune. Remove images only by explicit `sid-api:<tag>` / `sid-web:<tag>`.
- [ ] Never run `docker compose` without `-p sid` (and `down` without `-v` only for SID).
- [ ] Never change UFW, sshd or the host Caddy global options. Never restart caddy; append, validate, reload only.
- [ ] Host Caddy edits: backup first, append only, validate, then reload; restore the backup if validate fails.
- [ ] Memory is limited by `mem_limit` in the compose file (postgres 512m, redis 256m, api 512m, web 512m, migrate 256m). The image build needs about 1.5 GB: check `free -m` first, and deploy when the other app is quiet.
- [ ] Redis is capped (`maxmemory 200mb`, `volatile-ttl`: only keys with a TTL are evicted, soonest-expiring first). SIWS nonces and sessions live there; evicting a session only means signing in again.

## Local dev and checks

```bash
# Full stack with a local single-origin proxy: http://localhost:8080 (local machine only)
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up --build -d
# Migrations
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml run --rm migrate
# Only the datastores (for backend tests on 127.0.0.1:5432 / 6379)
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up -d postgres redis
# Stop (never add -v unless you really want to delete the local database)
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml down
```

The dev api reads `backend/.env` (holds the CoinGecko key; never commit it). The api and web are also on `127.0.0.1:8310` and `127.0.0.1:3310`.

Run worker jobs once (for example to fill `tracked:core` after a fresh start; these make real CoinGecko calls at scheduled priority). The worker service can stay stopped:

```bash
# inside the container (scripts/ is not in the image, so use the module)
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml run --rm worker   python -m app.worker.run_job refresh_token_registry refresh_core_market refresh_core_onchain
# or on the host, with backend/.env loaded and Postgres/Redis on localhost
cd backend && uv run python scripts/run_job.py refresh_core_market refresh_core_onchain
```

Jobs: `refresh_token_registry`, `refresh_watch_set`, `refresh_core_market`, `refresh_core_onchain`, `refresh_watch_rows`.

Scheduled budget: `CG_SCHEDULED_MONTHLY_CAP` (code default 30000, recommended 60000) covers the core set plus the watch set. `WATCH_REFRESH_CAP` (default 10, set in `/opt/sid/.env`) is the number of watchlisted non-core tokens refreshed on a schedule. A non-empty watch set costs about 96 scheduled calls a day (`refresh_watch_rows`, fixed) plus about 1 to 3 baseline calls per slot, so a full set of 10 is about 106 to 126 a day. With the core jobs the estimate is about 23,600 to 32,900 a month, which can exceed 30000: set `CG_SCHEDULED_MONTHLY_CAP=60000` in `/opt/sid/.env` (inside the 500k Analyst plan; `BudgetGuard` stays the hard stop). See `docs/capability-matrix.md` section 4.

Quality gates (these replace CI; run before merging):

```bash
scripts/check.sh              # everything, including frontend build and gitleaks (Docker)
scripts/check.sh --fast       # skip frontend build and gitleaks
scripts/check.sh --no-docker  # skip gitleaks
```

Integration tests run only if Postgres answers on `127.0.0.1:5432`, and only against the separate `sid_test` database (`TEST_DATABASE_URL=postgresql+asyncpg://sid:sid@127.0.0.1:5432/sid_test`). `check.sh` creates it when missing; a fresh dev volume also creates it from `infra/postgres-init/`. The test suite exits with an error if the database name does not end in `_test`, because the migration test downgrades to base. Regenerate the committed OpenAPI file after API changes:

```bash
cd backend && uv run python scripts/export_openapi.py ../frontend/src/lib/api/openapi.json
```

## Client IP and proxy trust

The api's `client_ip()` is the only code that interprets forwarding headers (uvicorn's `--proxy-headers` is off). It takes the first `X-Forwarded-For` value, and only when the direct peer is in `TRUSTED_PROXY_HOSTS` (loopback and the docker bridge). `infra/caddy/sid.caddy` sets `header_up X-Forwarded-For {remote_host}` so the header is always the real peer, whatever the shared Caddy's global `trusted_proxies` say. In Phase 2 the web container is also a trusted peer: Next.js server-side fetches to the api must forward the incoming request's client IP as `X-Forwarded-For`, otherwise all SSR traffic shares one READ rate-limit bucket.

## Backups (Task 3.3)

`infra/scripts/backup.sh` dumps the `sid` Postgres database (custom format), proves the dump is readable with `pg_restore --list`, then moves it into `/opt/sid/backups/sid-YYYYMMDD-HHMMSS.dump` (mode 600) and keeps the newest 7. It only touches compose project `sid` and files matching that exact name pattern. A failed dump, an empty file or an unreadable archive exits non-zero and leaves no partial file.

### Schedule (daily cron)

As the deploy user:

```bash
crontab -e
# add this line, save and exit:
17 3 * * * /opt/sid/app/infra/scripts/backup.sh >> /opt/sid/backups/backup.log 2>&1
crontab -l   # confirm
```

Run it once by hand first (`/opt/sid/app/infra/scripts/backup.sh`) and check that the printed path and size look sane. Check `tail /opt/sid/backups/backup.log` now and then; an `ERROR` line means that night's backup failed.

Optional failure alert: add `BACKUP_FAIL_PING_URL=https://hc-ping.com/<uuid>/fail` (for example a healthchecks.io URL) to `/opt/sid/.env`. On any failure the script calls it with `curl`. For a dead-man's-switch (alert when the backup does not run at all), also ping the plain check URL after success from the cron line.

### Verify a backup restores (monthly, and after schema changes)

```bash
/opt/sid/app/infra/scripts/restore-check.sh /opt/sid/backups/sid-YYYYMMDD-HHMMSS.dump
```

This starts a throwaway `postgres:16-alpine` container (no published ports, no volume, not part of any compose project), restores the dump into it, prints the `tokens` row count (and `volume_baselines` if present) and removes the container. It never touches the live database. Exit code 0 means the restore worked; compare the count with the live one if in doubt.

### Restoring during an incident

This affects only compose project `sid`. Other apps on the host are not touched.

```bash
cd /opt/sid/app
SID="docker compose -p sid --env-file /opt/sid/.env -f infra/docker-compose.yml"
$SID stop api worker                       # stop writers; postgres stays up
set -a; . <(grep -E '^POSTGRES_(USER|DB)=' /opt/sid/.env); set +a
$SID exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  --clean --if-exists --no-owner < /opt/sid/backups/sid-YYYYMMDD-HHMMSS.dump
$SID start api worker
curl -fsS http://127.0.0.1:8310/api/v1/health/ready
```

`--clean --if-exists` drops and recreates the objects in the `sid` database only. Take a fresh `backup.sh` first if the database is still readable. Run `infra/scripts/restore-check.sh` on the dump beforehand if you have time.

### Off-box copies (optional)

The backups live on the same VPS, so a lost disk loses them too. Copy them elsewhere now and then, for example from your own machine:

```bash
scp "deploy@<vps>:/opt/sid/backups/sid-*.dump" ./sid-backups/
```

## Ops hardening (Phase 6)

Placeholder. Log rotation, uptime monitoring and alerting to be added in Phase 6. Host-level hardening (fail2ban, unattended-upgrades) is out of scope for SID because the host is shared.

## CSP

The frontend sends `Content-Security-Policy-Report-Only` on every page (`frontend/src/proxy.ts`, policy in
`frontend/src/lib/csp.ts`). Report-Only never blocks anything; the browser only logs what it would have blocked.
Caddy (`infra/caddy/sid.caddy`) sets HSTS, `X-Content-Type-Options` and `Referrer-Policy` and no CSP, so the two do
not overlap. Scripts are allowed by a per-request nonce plus `'strict-dynamic'`, which is why the root layout renders
dynamically.

Reading violations during the production wallet walk (Phantom, Solflare, Backpack):

1. Open the site in a browser profile with the wallet extension, then open DevTools, Console.
2. Walk the demo spine: connect the wallet, sign in, add a token to the watchlist, generate a report.
3. Violations appear as `[Report Only] Refused to ...` lines with the directive (for example `script-src` or
   `connect-src`) and the blocked URL. Extension-injected scripts and `chrome-extension://` sources are expected
   noise and are not caused by the site; ignore those.
4. Anything from the site's own origin or a CoinGecko image host is a real gap. Fix it in `lib/csp.ts`.

Switching to enforcing, only after a walk with all three wallets shows no site-origin violations:
change `CSP_HEADER` in `frontend/src/lib/csp.ts` to `Content-Security-Policy` (also update the unit test), deploy,
and repeat the walk once. To roll back, change it back to the Report-Only name.
