#!/bin/bash
# ============================================================
# AutoCall — Ubuntu 24.04 o'rnatish skripti
# Ishga tushirish: sudo bash scripts/setup.sh
# ============================================================

set -e

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC} $1"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

[ "$EUID" -ne 0 ] && error "Iltimos sudo bilan ishga tushiring"

info "=== AutoCall Setup ==="

# 1. Tizimni yangilash
info "[1/8] Tizim yangilanmoqda..."
apt-get update -qq && apt-get upgrade -y -qq

# 2. Asosiy paketlar
info "[2/8] Paketlar o'rnatilmoqda..."
apt-get install -y -qq asterisk postgresql postgresql-contrib redis-server \
    python3 python3-pip python3-venv git curl

# 3. Python virtual muhit
info "[3/8] Python muhiti tayyorlanmoqda..."
INSTALL_DIR="/opt/autocall"
mkdir -p "$INSTALL_DIR"
cp -r . "$INSTALL_DIR/"
cd "$INSTALL_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

# 4. PostgreSQL
info "[4/8] PostgreSQL sozlanmoqda..."
systemctl start postgresql
sudo -u postgres psql -c "CREATE DATABASE autocall_db;" 2>/dev/null || warn "DB allaqachon mavjud"
sudo -u postgres psql -c "ALTER USER postgres WITH PASSWORD 'password';"

# 5. Asterisk papkalari
info "[5/8] Asterisk papkalari tayyorlanmoqda..."
mkdir -p /var/lib/asterisk/sounds/autocall
mkdir -p /var/spool/asterisk/outgoing
chown asterisk:asterisk /var/lib/asterisk/sounds/autocall
chown asterisk:asterisk /var/spool/asterisk/outgoing
chmod 775 /var/spool/asterisk/outgoing

# 6. AGI skript
info "[6/8] AGI skript o'rnatilmoqda..."
cp "$INSTALL_DIR/asterisk_config/autocall_agi.py" /var/lib/asterisk/agi-bin/
chmod +x /var/lib/asterisk/agi-bin/autocall_agi.py
chown asterisk:asterisk /var/lib/asterisk/agi-bin/autocall_agi.py

# 7. Asterisk dialplan
info "[7/8] Asterisk konfiguratsiya..."
cat >> /etc/asterisk/extensions.conf << 'DIALPLAN'

#include /opt/autocall/asterisk_config/extensions.conf
DIALPLAN

systemctl restart asterisk

# 8. Systemd servis
info "[8/8] Systemd servis yaratilmoqda..."
cat > /etc/systemd/system/autocall.service << EOF
[Unit]
Description=AutoCall FastAPI
After=network.target postgresql.service redis.service

[Service]
Type=exec
User=root
WorkingDirectory=$INSTALL_DIR
ExecStart=$INSTALL_DIR/.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable autocall
systemctl start autocall

info ""
info "✅ O'rnatish tugadi!"
info ""
info "  API:    http://$(hostname -I | awk '{print $1}'):8000"
info "  Docs:   http://$(hostname -I | awk '{print $1}'):8000/docs"
info "  Admin:  admin / admin123"
info ""
info "Loglar: journalctl -u autocall -f"
