# Parked GitHub Actions workflows

`ci.yml` and `deploy.yml` are parked here. GitHub Actions is not used for now: checks run locally
via `scripts/check.sh` and deploys are manual (`infra/scripts/deploy.sh` on the VPS).

They are kept for possible later use, but were written for the previous model (GHCR images,
Cloudflare Origin cert, the bundled Caddy container, `/opt/sid/deploy.sh`) and will need adapting
to the current shared-VPS, build-on-VPS setup before use.

To re-enable:

1. `git mv infra/deferred/github-actions/*.yml .github/workflows/` (create the directory first).
2. Add repo secrets `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`, `VPS_SSH_KNOWN_HOSTS` and a `production` environment.
3. Rework `deploy.yml` so it SSHes in and runs `/opt/sid/app/infra/scripts/deploy.sh <sha>` instead of pushing to GHCR.
