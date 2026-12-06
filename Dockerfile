FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .

COPY alembic.ini ./
COPY alembic ./alembic
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint
COPY docker-tasty.sh /usr/local/bin/tasty
RUN chmod +x /usr/local/bin/docker-entrypoint /usr/local/bin/tasty

# La base SQLite vive en /data (montar ahí el disco persistente).
ENV TASTY_DATABASE_URL=sqlite:////data/tasty.db \
    TASTY_BACKUP_DIR=/data/backups
RUN useradd --create-home appuser && mkdir /data && chown appuser /data
# Arranca como root solo para darle /data a appuser; la app corre como appuser
# (ver docker-entrypoint.sh).

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status == 200 else 1)"

# Migra la base al arrancar y levanta la app.
ENTRYPOINT ["docker-entrypoint"]
