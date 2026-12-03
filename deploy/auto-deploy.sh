#!/usr/bin/env bash
# Pull-based continuous deployment. Run every minute by the bvs-auto-deploy systemd timer.
# If main has a new commit AND its GitHub Actions CI passed, deploy exactly that commit.
# Nothing connects into the server and no credentials are needed (the repo is public).
set -euo pipefail

cd "$(dirname "$0")/.."
STATE_DIR="$HOME/.bvs-auto-deploy"
mkdir -p "$STATE_DIR"

# Only one run at a time (a build takes a few minutes).
exec 9>"$STATE_DIR/lock"
flock -n 9 || exit 0

git fetch --quiet origin main
target=$(git rev-parse origin/main)
current=$(git rev-parse HEAD)
[[ "$target" == "$current" ]] && exit 0

# Skip commits already found to have failed CI (avoids re-checking every minute).
grep -qx "$target" "$STATE_DIR/failed" 2>/dev/null && exit 0

repo=$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')
ci=$(curl -fsS --max-time 15 -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/${repo}/commits/${target}/check-runs" \
  | python3 -c '
import json, sys
runs = json.load(sys.stdin).get("check_runs", [])
if not runs or any(r["status"] != "completed" for r in runs):
    print("pending")
elif all(r["conclusion"] in ("success", "skipped") for r in runs):
    print("success")
else:
    print("failure")
')

short=${target:0:7}
case "$ci" in
  pending) echo "CI still running for $short, will check again"; exit 0 ;;
  failure) echo "CI failed for $short, not deploying"; echo "$target" >> "$STATE_DIR/failed"; exit 0 ;;
esac

echo "CI passed for $short, deploying"
DEPLOY_REF="$target" ./deploy/deploy.sh
