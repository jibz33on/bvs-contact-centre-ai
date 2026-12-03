#!/usr/bin/env bash
# One-time setup for a fresh Ubuntu 24.04 Lightsail server. Safe to run again.
# Run as root (e.g. from Lightsail's browser SSH):
#   curl -fsSL https://raw.githubusercontent.com/jibz33on/bvs-contact-centre-ai/main/deploy/server-setup.sh | sudo bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

echo "==> SSH on ports 22 and 2222 (some admin networks block outbound 22)"
mkdir -p /etc/ssh/sshd_config.d /etc/systemd/system/ssh.socket.d
printf 'Port 22\nPort 2222\n' > /etc/ssh/sshd_config.d/10-ports.conf
printf '[Socket]\nListenStream=\nListenStream=22\nListenStream=2222\n' \
  > /etc/systemd/system/ssh.socket.d/10-ports.conf
systemctl daemon-reload
systemctl restart ssh.socket

echo "==> 2 GB swap"
if [[ ! -f /swapfile ]]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
fi
swapon --show=NAME --noheadings | grep -qx /swapfile || swapon /swapfile
grep -qE '^/swapfile\s' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab

echo "==> Security updates"
apt-get update
apt-get upgrade -y
apt-get install -y git curl ca-certificates

echo "==> Docker Engine + compose plugin (Docker's official repository)"
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
cat > /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
usermod -aG docker ubuntu

echo "==> Done"
docker --version
docker compose version
swapon --show
ss -tln | grep -E ':(22|2222)\s'
