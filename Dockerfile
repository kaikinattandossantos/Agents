FROM python:3.14.3-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000 \
    PORT=8000

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md alembic.ini main.py /app/
COPY app /app/app
COPY alembic /app/alembic
COPY scripts /app/scripts
COPY docs /app/docs
COPY docker /app/docker

RUN chmod +x /app/docker/entrypoint.sh \
    && python -m pip install --upgrade pip \
    && pip install .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD sh -c "PORT=${PORT:-8000}; python -c \"import os, urllib.request; port=os.getenv('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=3)\"" || exit 1

ENTRYPOINT ["/app/docker/entrypoint.sh"]
