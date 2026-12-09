# Local authentication setup

Set DATABASE_URL and JWT_SECRET as environment variables (do not commit actual values). Generate a secret with python -c "import secrets; print(secrets.token_urlsafe(48))". From backend, install requirements, initialize the development schema with python db.py, then run uvicorn main:app. Run pytest to exercise API tests using an isolated SQLite database.

Routes: POST /api/v1/auth/register, POST /api/v1/auth/login, GET /api/v1/auth/me (Bearer token). JSON registration/login payload includes email and password (12–128 characters). Tokens expire after 30 minutes.

Before public deployment: add migrations, email verification, login/register rate limits, HTTPS, secret rotation, and account recovery. PostgreSQL integration tests remain required.
