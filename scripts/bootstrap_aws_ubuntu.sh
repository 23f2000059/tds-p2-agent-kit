#!/usr/bin/env bash
# Generic AWS Ubuntu 24.04 EC2 provisioning template for the TDS P2 Autonomous Agent.
# Replace placeholder paths/users as needed before running as root on a fresh VM.
set -euo pipefail

AGENT_USER="${AGENT_USER:-tds-agent}"
APP_DIR="${APP_DIR:-/opt/tds-p2-agent}"

echo "[1/7] Updating packages & installing core dependencies..."
apt-get update -y
apt-get install -y --no-install-recommends \
  ca-certificates curl git ufw chrony unattended-upgrades \
  python3 python3-venv python3-pip docker.io bubblewrap apparmor-utils

echo "[2/7] Creating unprivileged service account ($AGENT_USER)..."
id -u "$AGENT_USER" >/dev/null 2>&1 || useradd --system --create-home --shell /bin/bash "$AGENT_USER"
usermod -aG docker "$AGENT_USER"

echo "[3/7] Configuring 2 GB swap..."
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "[4/7] Creating isolated internal Docker network (tds-isolated)..."
docker network inspect tds-isolated >/dev/null 2>&1 || docker network create --internal tds-isolated

echo "[5/7] Enabling Ubuntu 24.04 AppArmor profile for bwrap unprivileged userns..."
cat >/etc/apparmor.d/bwrap <<'EOF'
abi <abi/4.0>,
include <tunables/global>
profile bwrap /usr/bin/bwrap flags=(unconfined) {
  userns,
  include if exists <local/bwrap>
}
EOF
apparmor_parser -r /etc/apparmor.d/bwrap || true

echo "[6/7] Hardening firewall (default deny incoming; SSH allowed), time sync, cron cleanup & journald..."
ufw default deny incoming
ufw allow OpenSSH
ufw --force enable
systemctl enable --now chrony docker || true
mkdir -p /etc/systemd/journald.conf.d
printf "[Journal]\nSystemMaxUse=200M\n" >/etc/systemd/journald.conf.d/tds-limit.conf
systemctl restart systemd-journald || true
printf "#!/bin/sh\ndocker image prune -f >/dev/null 2>&1 || true\n" >/etc/cron.weekly/tds-docker-prune
chmod 0755 /etc/cron.weekly/tds-docker-prune

echo "[7/7] Preparing directories & strict permissions under $APP_DIR..."
mkdir -p "$APP_DIR/secrets" "$APP_DIR/data"
chown -R "$AGENT_USER:$AGENT_USER" "$APP_DIR"
chmod 700 "$APP_DIR/secrets" "$APP_DIR/data"

echo "Bootstrap complete. Next: populate secrets (chmod 600), authenticate CLI providers headless as $AGENT_USER, build Docker images, and start in --dry-run mode first."
