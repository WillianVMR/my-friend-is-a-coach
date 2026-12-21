# syntax=docker/dockerfile:1
#
# One deployable unit (decision D21): the frontend is built first, then copied
# into the Python image, which serves it next to the API.
#
#   docker build -t my-friend-is-a-coach .        # production image
#   docker compose up                             # development, uses `backend-dev`

# --- Frontend build -------------------------------------------------------------
FROM node:24-alpine AS frontend-build
WORKDIR /app/frontend
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# --- Python base: interpreter, uv and the lock file ------------------------------
FROM python:3.14-slim AS backend-base
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv
# The virtual environment lives outside /app/backend so that the development
# bind mount of ./backend does not hide it.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./

# --- Development image: dev dependencies, source mounted by Compose --------------
FROM backend-base AS backend-dev
RUN uv sync --frozen
COPY backend/ ./
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "app"]

# --- Production image (default target) ---------------------------------------------
FROM backend-base AS production
RUN uv sync --frozen --no-dev
COPY backend/alembic.ini ./
COPY backend/app ./app
COPY --from=frontend-build /app/frontend/dist /app/frontend_dist
ENV FRONTEND_DIST_DIR=/app/frontend_dist
# This image is the one that runs against a database on another machine.
# Everywhere else the application refuses one (see app/settings.py).
ENV ALLOW_REMOTE_DATABASE=true
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
# Migrate, then serve. Render's free tier has no pre-deploy command, so the
# container brings the schema up to date itself each time it starts, through
# app/db/migrate.py (spec 5.4). A migration that fails, or cannot get a lock
# within 30 seconds, stops the container, so the deploy fails and the version
# running is left as it was. A container that finds the database ahead of its
# code (a newer version migrated it) runs no migration and serves anyway. The
# step says on standard output where it is, so the log shows where a start stops.
#
# - $PORT: hosts such as Render say which port to listen on.
# - --no-proxy-headers: the application reads X-Forwarded-For itself and trusts
#   only as many proxies as TRUSTED_PROXY_HOPS says (app/auth/client.py).
CMD ["sh", "-c", "python -m app.db.migrate && exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers"]
