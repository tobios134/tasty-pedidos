#!/bin/sh
# Arranque del contenedor. Si corre como root (como en Fly.io, donde el volumen se monta
# con dueño root), le da /data al usuario de la app y sigue sin privilegios.
set -e

if [ "$(id -u)" = "0" ]; then
    mkdir -p /data
    chown -R appuser:appuser /data
    exec setpriv --reuid=appuser --regid=appuser --init-groups "$0" "$@"
fi

alembic upgrade head
# Mantiene los cierres de las fechas ya cargadas al día con la regla configurada.
python -m app.cli recalcular-cierres
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*'
