#!/usr/bin/env bash
# Deploy or update the app on the Lightsail server. Run from the repo root:  ./deploy/deploy.sh
# Normally run automatically by deploy/auto-deploy.sh after CI passes on main.
# First time only: create .env, backend/.env and deploy/n8n.env (see docker-compose.yml and deploy/n8n.env.example).
set -euo pipefail

cd "$(dirname "$0")/.."

for file in .env backend/.env deploy/n8n.env; do
  if [[ ! -f "$file" ]]; then
    echo "Missing $file - see the comments at the top of docker-compose.yml" >&2
    exit 1
  fi
done
chmod 600 backend/.env deploy/n8n.env  # server-only credentials: owner-only

# DEPLOY_REF (set by auto-deploy.sh) pins the exact commit that passed CI.
if [[ -n "${DEPLOY_REF:-}" ]]; then
  git merge --ff-only --quiet "$DEPLOY_REF"
else
  git pull --ff-only
fi
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 120
docker image prune -f >/dev/null

site=$(grep -E '^SITE_ADDRESS=' .env | cut -d= -f2)
echo "Waiting for https://${site}/api/health ..."
for _ in $(seq 1 30); do
  if curl -fsS "https://${site}/api/health" >/dev/null 2>&1; then
    echo "Live:  https://${site}"
    curl -sS "https://${site}/api/ready"; echo
    exit 0
  fi
  sleep 2
done
echo "Health check did not pass yet. Check: docker compose logs --tail 50" >&2
exit 1
