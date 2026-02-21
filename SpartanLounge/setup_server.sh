#!/bin/bash
# =============================================================================
# SpartanLounge.gg - HaloCaster Server Setup
# Run this on the SpartanLounge.gg server (66.85.74.142) as root
#
# What this script does:
#   1. Creates SFTP user (halocaster) for stats uploads
#   2. Creates stats directories (public, private, theater)
#   3. Installs Python dependencies & deploys ws_server.py
#   4. Sets up systemd service for WebSocket relay
#   5. Opens firewall ports (22 for SFTP, 9090 for WebSocket)
# =============================================================================

set -e

# --- Configuration ---
SFTP_USER="halocaster"
SFTP_PASS="halocaster"
STATS_BASE="/home/SpartanLounge/stats"
INSTALL_DIR="/opt/halocaster-ws"
SERVICE_NAME="halocaster-ws"

echo "============================================"
echo " SpartanLounge.gg - HaloCaster Server Setup"
echo "============================================"
echo ""

# --- 1. Create SFTP user ---
echo "[1/5] Setting up SFTP user: ${SFTP_USER}"

if id "$SFTP_USER" &>/dev/null; then
    echo "  User ${SFTP_USER} already exists, updating password..."
    echo "${SFTP_USER}:${SFTP_PASS}" | chpasswd
else
    useradd -m -s /usr/sbin/nologin "$SFTP_USER"
    echo "${SFTP_USER}:${SFTP_PASS}" | chpasswd
    echo "  Created user: ${SFTP_USER} (SFTP-only, no shell)"
fi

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

# --- 2. Create stats directories ---
echo "[2/5] Creating stats directories..."

mkdir -p "${STATS_BASE}/public"
mkdir -p "${STATS_BASE}/private"
mkdir -p "${STATS_BASE}/theater"

# Give halocaster user write access
chown -R "${SFTP_USER}:${SFTP_USER}" "${STATS_BASE}"
chmod -R 755 "${STATS_BASE}"

echo "  ${STATS_BASE}/public   (scoreboard/stats XLSX)"
echo "  ${STATS_BASE}/private  (identity/IP XLSX)"
echo "  ${STATS_BASE}/theater  (movement/theater files)"
echo ""

# --- 3. Install Python dependencies & deploy ---
echo "[3/5] Installing Python dependencies..."

apt-get update -qq
apt-get install -y -qq python3 python3-pip python3-venv > /dev/null

mkdir -p "$INSTALL_DIR"
chown "$SFTP_USER":"$SFTP_USER" "$INSTALL_DIR"

python3 -m venv "${INSTALL_DIR}/venv"
"${INSTALL_DIR}/venv/bin/pip" install --quiet aiohttp

# Copy ws_server.py if running from the repo directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "${SCRIPT_DIR}/ws_server.py" ]; then
    cp "${SCRIPT_DIR}/ws_server.py" "${INSTALL_DIR}/ws_server.py"
    chown "$SFTP_USER":"$SFTP_USER" "${INSTALL_DIR}/ws_server.py"
    echo "  Copied ws_server.py to ${INSTALL_DIR}/"
fi

echo "  Python venv ready at ${INSTALL_DIR}/venv"
echo ""

# --- 4. Set up systemd service ---
echo "[4/5] Setting up systemd service..."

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

# --- 5. Firewall ---
echo "[5/5] Opening firewall ports..."

if command -v ufw &> /dev/null; then
    ufw allow 22/tcp > /dev/null 2>&1
    ufw allow 9090/tcp > /dev/null 2>&1
    echo "  ufw: ports 22 (SFTP) and 9090 (WebSocket) opened"
elif command -v firewall-cmd &> /dev/null; then
    firewall-cmd --permanent --add-port=22/tcp > /dev/null 2>&1
    firewall-cmd --permanent --add-port=9090/tcp > /dev/null 2>&1
    firewall-cmd --reload > /dev/null 2>&1
    echo "  firewalld: ports 22 (SFTP) and 9090 (WebSocket) opened"
else
    echo "  No firewall manager found. Make sure ports 22 and 9090 are open."
fi

echo ""
echo "============================================"
echo " Setup Complete!"
echo "============================================"
echo ""
echo " SFTP stats upload directories:"
echo "   ${STATS_BASE}/public"
echo "   ${STATS_BASE}/private"
echo "   ${STATS_BASE}/theater"
echo ""
echo " WebSocket server running on port 9090"
echo "   Check status:  systemctl status ${SERVICE_NAME}"
echo "   View logs:     journalctl -u ${SERVICE_NAME} -f"
echo ""
echo " HaloCaster dedi config.json should be:"
echo "   host       = 66.85.74.142"
echo "   port       = 22"
echo "   username   = ${SFTP_USER}"
echo "   password   = ${SFTP_PASS}"
echo "   public_path  = ${STATS_BASE}/public"
echo "   private_path = ${STATS_BASE}/private"
echo "   theater_path = ${STATS_BASE}/theater"
echo "   vps_host   = 66.85.74.142"
echo "   vps_port   = 9090"
echo ""
