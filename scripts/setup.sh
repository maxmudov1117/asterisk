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

# 3b. .env va maxfiy kalitlar (faqat birinchi marta yaratiladi)
DB_PASSWORD="$(openssl rand -hex 16)"
SECRET_KEY="$(openssl rand -hex 32)"
AGI_API_KEY="$(openssl rand -hex 24)"
ADMIN_PASSWORD="$(openssl rand -hex 8)"

if [ ! -f "$INSTALL_DIR/.env" ]; then
    info "  .env yaratilmoqda (maxfiy kalitlar generatsiya qilindi)..."
    cat > "$INSTALL_DIR/.env" << EOF
DATABASE_URL=postgresql+asyncpg://autocall:${DB_PASSWORD}@localhost:5432/autocall_db
SECRET_KEY=${SECRET_KEY}
AGI_API_KEY=${AGI_API_KEY}
CORS_ORIGINS=*
ASTERISK_SPOOL_DIR=/var/spool/asterisk/outgoing
ASTERISK_SOUNDS_DIR=/var/lib/asterisk/sounds/autocall
ASTERISK_SIP_TRUNK=SIP/trunk
ADMIN_USERNAME=admin
ADMIN_PASSWORD=${ADMIN_PASSWORD}
EOF
    chmod 600 "$INSTALL_DIR/.env"
else
    warn ".env allaqachon mavjud — saqlab qolindi"
    # Mavjud qiymatlarni o'qiymiz (AGI config va DB uchun)
    AGI_API_KEY="$(grep -E '^AGI_API_KEY=' "$INSTALL_DIR/.env" | cut -d= -f2-)"
    ADMIN_PASSWORD="$(grep -E '^ADMIN_PASSWORD=' "$INSTALL_DIR/.env" | cut -d= -f2-)"
    DB_PASSWORD="$(grep -E '^DATABASE_URL=' "$INSTALL_DIR/.env" | sed -E 's#.*://[^:]+:([^@]+)@.*#\1#')"
fi

# 4. PostgreSQL
info "[4/8] PostgreSQL sozlanmoqda..."
systemctl start postgresql
sudo -u postgres psql -c "CREATE DATABASE autocall_db;" 2>/dev/null || warn "DB allaqachon mavjud"
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='autocall'" | grep -q 1 \
    || sudo -u postgres psql -c "CREATE USER autocall WITH PASSWORD '${DB_PASSWORD}';"
sudo -u postgres psql -c "ALTER USER autocall WITH PASSWORD '${DB_PASSWORD}';"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE autocall_db TO autocall;"
sudo -u postgres psql -d autocall_db -c "GRANT ALL ON SCHEMA public TO autocall;"

# 5. Asterisk papkalari
info "[5/8] Asterisk papkalari tayyorlanmoqda..."
mkdir -p /var/lib/asterisk/sounds/autocall
mkdir -p /var/spool/asterisk/outgoing
chown asterisk:asterisk /var/lib/asterisk/sounds/autocall
chown asterisk:asterisk /var/spool/asterisk/outgoing
chmod 775 /var/spool/asterisk/outgoing

# 6. AGI skript + maxfiy kalit
info "[6/8] AGI skript o'rnatilmoqda..."
cp "$INSTALL_DIR/asterisk_config/autocall_agi.py" /var/lib/asterisk/agi-bin/
chmod +x /var/lib/asterisk/agi-bin/autocall_agi.py
chown asterisk:asterisk /var/lib/asterisk/agi-bin/autocall_agi.py

# AGI FastAPI bilan bir xil kalitdan foydalanishi uchun config fayl
mkdir -p /etc/autocall
cat > /etc/autocall/agi.env << EOF
AUTOCALL_API_BASE=http://127.0.0.1:8000/api/v1
AUTOCALL_AGI_KEY=${AGI_API_KEY}
EOF
chmod 640 /etc/autocall/agi.env
chown root:asterisk /etc/autocall/agi.env

# 7. Asterisk dialplan
info "[7/8] Asterisk konfiguratsiya..."
cat >> /etc/asterisk/extensions.conf << 'DIALPLAN'

#include /opt/autocall/asterisk_config/extensions.conf
DIALPLAN

systemctl restart asterisk

# 8. Systemd servis (root emas — asterisk foydalanuvchisi spool papkasiga yoza oladi)
info "[8/8] Systemd servis yaratilmoqda..."
chown -R asterisk:asterisk "$INSTALL_DIR"
chmod 600 "$INSTALL_DIR/.env"
chown asterisk:asterisk "$INSTALL_DIR/.env"

cat > /etc/systemd/system/autocall.service << EOF
[Unit]
Description=AutoCall FastAPI
After=network.target postgresql.service

[Service]
Type=exec
User=asterisk
Group=asterisk
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$INSTALL_DIR/.env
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
info "  Admin:  admin / ${ADMIN_PASSWORD}"
info ""
warn "Admin paroli yuqorida — uni saqlab qo'ying! (.env: $INSTALL_DIR/.env)"
info "Loglar: journalctl -u autocall -f"
