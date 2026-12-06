#!/bin/sh
# Comandos de administración dentro del contenedor, con el usuario de la app
# (así los archivos que cree en /data no quedan de root). Ejemplo:
#   tasty listar-backups
set -e
cd /srv
if [ "$(id -u)" = "0" ]; then
    exec setpriv --reuid=appuser --regid=appuser --init-groups python -m app.cli "$@"
fi
exec python -m app.cli "$@"
