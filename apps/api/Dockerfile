# Freight Audit API. Build from the REPO ROOT (the demo loader reads data/synthetic):
#   docker build -f apps/api/Dockerfile -t kanta-api .
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=0 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/srv/repo/apps/api/.venv \
    PATH="/srv/repo/apps/api/.venv/bin:$PATH"

# app/config.py resolves the repo root as three levels above app/, so keep the repo layout.
WORKDIR /srv/repo/apps/api

COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/api/alembic.ini ./
COPY apps/api/alembic ./alembic
COPY apps/api/app ./app
COPY apps/api/scripts ./scripts
COPY data/synthetic/master.json /srv/repo/data/synthetic/master.json
COPY data/synthetic/cases /srv/repo/data/synthetic/cases

RUN useradd --system --create-home --uid 10001 kanta \
    && mkdir -p /srv/repo/data/uploads \
    && chown -R kanta:kanta /srv/repo/data \
    && chmod +x scripts/start.sh
USER kanta

ENV PORT=8000 STORAGE_BACKEND=db
EXPOSE 8000
CMD ["sh", "scripts/start.sh"]
