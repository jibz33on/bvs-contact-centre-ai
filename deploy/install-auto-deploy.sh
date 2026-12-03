#!/usr/bin/env bash
# One-time: install the systemd timer that runs deploy/auto-deploy.sh every minute.
# Run on the server from the repo root:  sudo ./deploy/install-auto-deploy.sh
# Watch it with:  journalctl -u bvs-auto-deploy -f
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
user=$(stat -c %U "$repo_dir")

cat > /etc/systemd/system/bvs-auto-deploy.service <<EOF
[Unit]
Description=BVS demo: deploy main when CI has passed
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
User=${user}
WorkingDirectory=${repo_dir}
ExecStart=${repo_dir}/deploy/auto-deploy.sh
EOF

cat > /etc/systemd/system/bvs-auto-deploy.timer <<EOF
[Unit]
Description=BVS demo: check for new CI-passed commits every minute

[Timer]
OnBootSec=1min
OnUnitActiveSec=1min

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now bvs-auto-deploy.timer
systemctl list-timers bvs-auto-deploy.timer --no-pager
