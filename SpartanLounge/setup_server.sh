#!/bin/bash
# =============================================================================
# SpartanLounge.gg - HaloCaster WebSocket Server Setup
# Run this on the SpartanLounge.gg server (66.85.74.142) as root
#
# What this script does:
#   1. Creates an SFTP user (halocaster) for deploying files
#   2. Installs Python dependencies
#   3. Sets up a systemd service for ws_server.py
#   4. Opens port 9090 in the firewall
# =============================================================================

set -e

# --- Configuration ---
SFTP_USER="halocaster"
SFTP_PASS="SpL-Hal0Cast3r-2025!"
INSTALL_DIR="/opt/halocaster-ws"
SERVICE_NAME="halocaster-ws"

echo "============================================"
echo " SpartanLounge.gg WebSocket Server Setup"
echo "============================================"
echo ""

# --- 1. Create SFTP user ---
echo "[1/4] Setting up SFTP user: ${SFTP_USER}"

if id "$SFTP_USER" &>/dev/null; then
    echo "  User ${SFTP_USER} already exists, updating password..."
    echo "${SFTP_USER}:${SFTP_PASS}" | chpasswd
else
    useradd -m -s /bin/bash "$SFTP_USER"
    echo "${SFTP_USER}:${SFTP_PASS}" | chpasswd
    echo "  Created user: ${SFTP_USER}"
fi

# Create deploy directory owned by the sftp user
mkdir -p "$INSTALL_DIR"
chown "$SFTP_USER":"$SFTP_USER" "$INSTALL_DIR"
echo "  Install directory: ${INSTALL_DIR}"
echo ""
echo "  ┌──────────────────────────────────────────┐"
echo "  │  SFTP Credentials                        │"
echo "  │                                          │"
echo "  │  Host: 66.85.74.142                      │"
echo "  │  Port: 22                                │"
echo "  │  User: ${SFTP_USER}                      │"
echo "  │  Pass: ${SFTP_PASS}                      │"
echo "  └──────────────────────────────────────────┘"
echo ""

# --- 2. Install Python dependencies ---
echo "[2/4] Installing Python dependencies..."

apt-get update -qq
apt-get install -y -qq python3 python3-pip python3-venv > /dev/null

# Create virtualenv
python3 -m venv "${INSTALL_DIR}/venv"
"${INSTALL_DIR}/venv/bin/pip" install --quiet aiohttp

echo "  Python venv ready at ${INSTALL_DIR}/venv"
echo ""

# --- 3. Copy server files ---
echo "[3/4] Setting up systemd service..."

# Copy ws_server.py if running from the repo directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "${SCRIPT_DIR}/ws_server.py" ]; then
    cp "${SCRIPT_DIR}/ws_server.py" "${INSTALL_DIR}/ws_server.py"
    chown "$SFTP_USER":"$SFTP_USER" "${INSTALL_DIR}/ws_server.py"
    echo "  Copied ws_server.py to ${INSTALL_DIR}/"
fi

# Create systemd service
cat > "/etc/systemd/system/${SERVICE_NAME}.service" << SERVICEEOF
[Unit]
Description=HaloCaster WebSocket Stats Server
After=network.target

[Service]
Type=simple
User=${SFTP_USER}
WorkingDirectory=${INSTALL_DIR}
ExecStart=${INSTALL_DIR}/venv/bin/python3 ${INSTALL_DIR}/ws_server.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
SERVICEEOF

systemctl daemon-reload
systemctl enable "$SERVICE_NAME"
systemctl restart "$SERVICE_NAME"

echo "  Service ${SERVICE_NAME} is running"
echo ""

# --- 4. Firewall ---
echo "[4/4] Opening port 9090..."

if command -v ufw &> /dev/null; then
    ufw allow 9090/tcp > /dev/null 2>&1
    echo "  ufw: port 9090 opened"
elif command -v firewall-cmd &> /dev/null; then
    firewall-cmd --permanent --add-port=9090/tcp > /dev/null 2>&1
    firewall-cmd --reload > /dev/null 2>&1
    echo "  firewalld: port 9090 opened"
else
    echo "  No firewall manager found (ufw/firewalld). Make sure port 9090 is open."
fi

echo ""
echo "============================================"
echo " Setup Complete!"
echo "============================================"
echo ""
echo " WebSocket server running on port 9090"
echo " Check status:  systemctl status ${SERVICE_NAME}"
echo " View logs:     journalctl -u ${SERVICE_NAME} -f"
echo ""
echo " Browser viewers connect to:  ws://spartanlounge.gg:9090/ws"
echo " HaloCaster dedi config:"
echo "   vps_host = 66.85.74.142"
echo "   vps_port = 9090"
echo ""
