# Run it locally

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

4. Open <http://localhost:5173> and log in with your password. The name can stay
   empty: that is the owner's account.

| Service  | Address                 | Notes                                              |
| -------- | ----------------------- | -------------------------------------------------- |
| Frontend | <http://localhost:5173> | Vite dev server; forwards `/api` to the backend    |
| Backend  | <http://localhost:8000> | Reloads on change; `/health`, `/api/docs`          |
| Database | `localhost:5433`        | PostgreSQL 18; user, password and database `coach` |

The backend container applies database migrations each time it starts.
