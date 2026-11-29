# my-friend-is-a-coach

Tool to help nerd Athletes get faster.

A training engine for triathletes and single-sport endurance athletes. It reads your
data from Intervals.icu, estimates current fitness in each sport, and plans the next
week of workouts under a methodology you choose. The full specification is in
[docs/SPEC.md](docs/SPEC.md).

**Status:** stage 1, project skeleton. You can log in and see four empty screens.

## Run it locally

You need Docker with Compose.

1. Create your environment file. It is git-ignored; never commit it.

   ```bash
   cp .env.example .env
   ```

2. Fill in the two secrets in `.env`.

   `SESSION_SECRET`, the key that signs the session cookie:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   `PASSWORD_HASH`, the hash of your login password. This asks for a password of at
   least 12 characters and prints the whole line to paste. Keep its single quotes: the
   hash contains `$` characters.

   ```bash
   docker compose run --rm --no-deps backend python -m app.auth.cli
   ```

3. Start everything.

   ```bash
   docker compose up
   ```

4. Open <http://localhost:5173> and log in with your password.

| Service  | Address                 | Notes                                              |
| -------- | ----------------------- | -------------------------------------------------- |
| Frontend | <http://localhost:5173> | Vite dev server; forwards `/api` to the backend    |
| Backend  | <http://localhost:8000> | Reloads on change; `/health`, `/api/docs`          |
| Database | `localhost:5432`        | PostgreSQL 17; user, password and database `coach` |

The backend container applies database migrations each time it starts.

## Checks

These are the commands CI runs. The backend needs [uv](https://docs.astral.sh/uv/);
the frontend needs Node 24 and pnpm 10.

Backend, from `backend/`. The tests need PostgreSQL: `docker compose up -d db`.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

Frontend, from `frontend/`.

```bash
pnpm install
pnpm lint
pnpm format:check
pnpm typecheck
pnpm test
```

The database tests drop and recreate a database named `coach_test` on the server in
`TEST_DATABASE_URL` (default: the Compose database). Tests that need no database run
with `uv run pytest -m "not db"`.

## Database migrations

From `backend/`, with `DATABASE_URL` set or a `.env` at the repository root:

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "describe the change"
```

A test fails when the models and the migrations describe different schemas.

## Production image

One container serves the API and the built frontend (decision D21).

```bash
docker build -t my-friend-is-a-coach .
```

It listens on `$PORT` (default 8000) and reads the variables in `.env.example` from
the environment. `SESSION_COOKIE_SECURE` must stay unset or `true` anywhere but
localhost. Deployment to the free tier is the next step of stage 1.

## Layout

```text
backend/        FastAPI application, tests, migrations (backend/app/db/migrations)
frontend/       React and TypeScript application
methodologies/  one YAML file per methodology (from stage 2)
docs/SPEC.md    the specification: source of truth
```

## Rules for this repository

- This repository is public. Never commit secrets, personal data or health data.
- Every training number comes from deterministic, tested code (decisions D1 and D2).
- No paid services.
