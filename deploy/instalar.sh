#!/usr/bin/env bash
# Instalación / actualización de EntrenAR en el VPS de CoreX (Ubuntu 24.04).
#
#   scp entrenar-produccion.zip deploy@177.7.60.4:/tmp/
#   ssh deploy@177.7.60.4
#   cd /tmp && unzip -o entrenar-produccion.zip && sudo bash /tmp/entrenar/deploy/instalar.sh
#
# Se puede correr las veces que haga falta: no pisa el .env ni la base, y no toca corexit-web ni corexit-retail.
set -euo pipefail

DOMINIO=${DOMINIO:-entrenar.corexit.tech}
APP=/srv/entrenar
SRC=$(cd "$(dirname "$0")/.." && pwd)        # carpeta descomprimida (contiene backend/, frontend/, deploy/)
PUERTO=8082
LOG=/var/log/entrenar

paso() { echo; echo "==> $*"; }
[ "$(id -u)" = 0 ] || { echo "Corré el script con sudo."; exit 1; }
[ -d "$SRC/backend" ] || { echo "No encuentro $SRC/backend: descomprimí el zip primero."; exit 1; }

paso "1/9 Paquetes del sistema"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-dev build-essential libpq-dev postgresql postgresql-contrib \
    redis-server nginx unzip rsync curl certbot >/dev/null
if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 20 ]; then
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - >/dev/null
    apt-get install -y -qq nodejs >/dev/null
fi
timedatectl set-timezone America/Argentina/Buenos_Aires || true
echo "python $(python3 --version | cut -d' ' -f2) · node $(node --version) · postgres $(psql --version | awk '{print $3}')"

paso "2/9 Usuario y carpetas"
id entrenar >/dev/null 2>&1 || adduser --system --group --home "$APP" --shell /bin/bash entrenar
usermod -aG www-data entrenar
mkdir -p "$APP" "$LOG" /srv/backups/entrenar
if ss -ltn "( sport = :$PUERTO )" | grep -q LISTEN && ! systemctl is-active --quiet entrenar; then
    echo "El puerto $PUERTO ya lo usa otro programa:"; ss -ltnp "( sport = :$PUERTO )"; exit 1
fi

paso "3/9 Código"
rsync -a --delete --exclude ".env" --exclude ".venv" --exclude "media" --exclude "staticfiles" --exclude "pwa_dist" \
    --exclude "node_modules" "$SRC/backend/" "$APP/backend/"
rsync -a --delete --exclude "node_modules" "$SRC/frontend/" "$APP/frontend/"
rsync -a --delete "$SRC/deploy/" "$APP/deploy/"
cp "$SRC/DEPLOY.md" "$SRC/README.md" "$APP/" 2>/dev/null || true
chown -R entrenar:entrenar "$APP" "$LOG" /srv/backups/entrenar
# nginx (www-data) lee staticfiles/ y media/ por el grupo; el .env queda en 600
usermod -aG entrenar www-data
chmod 750 "$APP" "$APP/backend"
chmod +x "$APP/deploy/backup.sh"

paso "4/9 PostgreSQL y Redis"
systemctl enable --now postgresql redis-server >/dev/null
ENV="$APP/backend/.env"
if [ ! -f "$ENV" ]; then
    DBPASS=$(python3 -c "import secrets;print(secrets.token_urlsafe(24))")
else
    DBPASS=$(grep '^DB_PASSWORD=' "$ENV" | cut -d= -f2-)
fi
sudo -u postgres psql -qtc "SELECT 1 FROM pg_roles WHERE rolname='entrenar'" | grep -q 1 \
    || sudo -u postgres psql -qc "CREATE ROLE entrenar LOGIN PASSWORD '$DBPASS';"
sudo -u postgres psql -qc "ALTER ROLE entrenar PASSWORD '$DBPASS';"
sudo -u postgres psql -qtc "SELECT 1 FROM pg_database WHERE datname='entrenar'" | grep -q 1 \
    || sudo -u postgres createdb -O entrenar entrenar
sudo -u postgres psql -q -d entrenar -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"

paso "5/9 Configuración (.env)"
if [ ! -f "$ENV" ]; then
    gen() { python3 -c "import secrets;print(secrets.token_urlsafe($1))"; }
    cat > "$ENV" <<EOF
DEBUG=0
SECRET_KEY=$(gen 50)
BASE_DOMAIN=$DOMINIO
PUBLIC_PORT_SUFFIX=
ALLOWED_HOSTS=.$DOMINIO,127.0.0.1,localhost
CSRF_TRUSTED_ORIGINS=https://$DOMINIO,https://*.$DOMINIO
DB_NAME=entrenar
DB_USER=entrenar
DB_PASSWORD=$DBPASS
DB_HOST=localhost
DB_PORT=5432
REDIS_URL=redis://127.0.0.1:6379/3
LOG_DIR=$LOG
ADMINS=
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.hostinger.com
EMAIL_PORT=587
EMAIL_USE_TLS=1
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=EntrenAR <no-reply@corexit.tech>
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.8-flash
AI_PRICE_PER_1K_TOKENS=8
AI_DEFAULT_MAX_DAILY=10
GEMINI_PRICE_INPUT_USD=0.75
GEMINI_PRICE_OUTPUT_USD=3.75
AI_FX_ARS=1570
COREX_AGENT_TOKEN=$(gen 32)
HUB_URL=
HUB_INGEST_TOKEN=
INVITE_DAYS=7
SAAS_ALLOW_SIGNUP=1
EOF
    chown entrenar:entrenar "$ENV"; chmod 600 "$ENV"
    echo ".env creado con claves nuevas. Completá después: GEMINI_API_KEY, EMAIL_HOST_USER/PASSWORD, HUB_URL, HUB_INGEST_TOKEN."
else
    echo ".env existente: no se toca."
fi

paso "6/9 Entorno de Python y PWA"
sudo -u entrenar -H bash -c "cd $APP/backend && { [ -d .venv ] || python3 -m venv .venv; } \
    && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt"
sudo -u entrenar -H bash -c "cd $APP/frontend && npm install --no-audit --no-fund --loglevel=error && npm run build --silent"

paso "7/9 Base de datos y estáticos"
M="sudo -u entrenar -H bash -c"
PY="cd $APP/backend && .venv/bin/python manage.py"
$M "$PY makemigrations accounts tenants core members memberships billing classes crm training body nutrition foods"
$M "$PY migrate_schemas --shared"
$M "$PY migrate_schemas"
$M "$PY setup_public --domain $DOMINIO"
$M "$PY load_foods" || echo "(load_foods: revisar; no frena la instalación)"
$M "$PY collectstatic --noinput -v 0"
mkdir -p "$APP/backend/media" && chown entrenar:entrenar "$APP/backend/media"
chmod -R g+rX "$APP/backend/staticfiles" "$APP/backend/media"

paso "8/9 Servicio y tareas programadas"
cp "$APP/deploy/systemd/entrenar.service" /etc/systemd/system/entrenar.service
cp "$APP/deploy/systemd/entrenar-cron" /etc/cron.d/entrenar && chmod 644 /etc/cron.d/entrenar
systemctl daemon-reload
systemctl enable entrenar >/dev/null
systemctl restart entrenar
sleep 3
systemctl is-active --quiet entrenar && echo "entrenar: activo" || { journalctl -u entrenar -n 40 --no-pager; exit 1; }
curl -fsS -H "Host: $DOMINIO" "http://127.0.0.1:$PUERTO/healthz/" && echo

paso "9/9 nginx"
CERT=/etc/letsencrypt/live/$DOMINIO/fullchain.pem
if [ -f "$CERT" ]; then
    sed "s/entrenar\.corexit\.tech/$DOMINIO/g" "$APP/deploy/nginx/entrenar.conf" > /etc/nginx/sites-available/entrenar.conf
    ln -sf /etc/nginx/sites-available/entrenar.conf /etc/nginx/sites-enabled/entrenar.conf
    nginx -t && systemctl restart nginx
    echo "Listo: https://$DOMINIO"
else
    echo "Falta el certificado comodín de $DOMINIO (nginx todavía no publica EntrenAR). Corré:"
    echo "  sudo certbot certonly --manual --preferred-challenges dns -d $DOMINIO -d '*.$DOMINIO'"
    echo "y pasale a Claude el valor TXT que te muestra (lo carga en el DNS). Después volvé a correr este script."
fi

echo
echo "---- Chequeo de producción ----"
$M "$PY check_production" || true
echo
echo "Falta (una sola vez): sudo -u entrenar -H bash -c 'cd $APP/backend && .venv/bin/python manage.py createsuperuser'"
