#!/usr/bin/env bash
# OpenClaw on Jetson Orin Nano — sudo-required bootstrap steps.
# Run once with:    sudo bash 01-sudo-bootstrap.sh
# Re-running is safe (idempotent checks).

set -euo pipefail

echo "========================================"
echo " Step 1/3: Create 16GB swap file"
echo "========================================"
if [[ -f /var/swapfile ]]; then
  echo "/var/swapfile already exists, skipping creation."
else
  fallocate -l 16G /var/swapfile
  chmod 600 /var/swapfile
  mkswap /var/swapfile
fi
if ! swapon --show | grep -q "/var/swapfile"; then
  swapon /var/swapfile
fi
if ! grep -q "/var/swapfile" /etc/fstab; then
  echo '/var/swapfile none swap sw 0 0' >> /etc/fstab
fi
echo "Swap status:"
swapon --show
echo ""

echo "========================================"
echo " Step 2/3: Install Ollama"
echo "========================================"
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
else
  echo "ollama already installed: $(ollama --version 2>&1 | head -1)"
fi
echo ""

echo "========================================"
echo " Step 3/3: Configure Ollama systemd memory tuning"
echo "========================================"
mkdir -p /etc/systemd/system/ollama.service.d
cat > /etc/systemd/system/ollama.service.d/environment.conf <<'EOF'
[Service]
Environment="OLLAMA_FLASH_ATTENTION=1"
Environment="OLLAMA_KV_CACHE_TYPE=q8_0"
Environment="OLLAMA_KEEP_ALIVE=1h"
EOF
systemctl daemon-reload
systemctl restart ollama
sleep 2
systemctl is-active ollama && echo "Ollama service is active."

echo ""
echo "========================================"
echo " Bootstrap complete. Free memory + swap:"
echo "========================================"
free -h

# Allow $SUDO_USER (the user that invoked sudo) to keep services running after SSH logout
if [[ -n "${SUDO_USER:-}" ]]; then
  loginctl enable-linger "$SUDO_USER" || true
  echo "Enabled linger for user: $SUDO_USER"
fi

echo ""
echo "Done. You can now return to Claude Code to continue."
