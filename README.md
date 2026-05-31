# Draftly

Draftly is a lightweight email draft assistant API built with FastAPI. It provides endpoints to manage drafts, integrate with Google for email/calendar access, and uses background workers (Celery) for async dispatch tasks. The project includes a simple frontend served from `frontend-js` and is set up for local development using Python or Docker.

This README covers how to set up the project locally, run it with Docker, run the background worker, run tests, and troubleshoot common issues.

- Project: Draftly (FastAPI + SQLAlchemy + Celery + Redis + PostgreSQL)
- Main app entry: `app.main:app`
- API docs: http://localhost:8000/docs (when running locally)
- Health check: GET /health

Checklist (what this README contains):
- Prerequisites
- Environment variables (.env)
- Local development (venv + pip)
- Database migrations (Alembic)
- Running with Docker / docker-compose
- Running the Celery worker
- Running tests
- Troubleshooting & tips

## Prerequisites

- Python 3.11
- pip
- (Optional) Docker & docker-compose for containerized setup
- (Optional) Postgres and Redis if you prefer running them locally instead of via Docker

## Quick start (Docker - recommended for a consistent environment)

1. Copy or create a `.env` file in the project root. See the "Environment variables" section below for required keys.
2. Build and start all services (web, worker, postgres, redis, frontend):

   ```bash
   docker-compose up --build
   ```

3. The API will be available at http://localhost:8000 and the frontend at http://localhost:3000.

## Local development (Python virtualenv)

1. Create and activate a virtual environment:

   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Create a `.env` file (see below) and ensure Postgres and Redis are running and reachable by the values you set in `DATABASE_URL` and `REDIS_URL`.

4. Run database migrations:

   ```bash
   alembic upgrade head
   ```

5. Start the development server (reload enabled):

   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

## Environment variables (.env)

Place a `.env` in the project root (the project uses `pydantic-settings` and will load `.env`). Required keys (as defined in `app/config.py`) with example placeholders:

```dotenv
APP_NAME="Draftly API"
ENV=development
API_V1_PREFIX=/api/v1

SECRET_KEY=your-secret-key-here
FERNET_KEY=your-fernet-key-here

DATABASE_URL=postgresql+asyncpg://draftly:draftly@localhost:5432/draftly
REDIS_URL=redis://localhost:6379/0

GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/api/v1/auth/google/callback
GOOGLE_SCOPES="email profile"

OPENROUTER_API_KEY=your-openrouter-api-key
OPENROUTER_MODEL=openai/gpt-4o-mini
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1

LOG_LEVEL=INFO
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=10080
```

Helpful commands to generate secrets:

- Generate a Fernet key:

  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```

- Generate a random SECRET_KEY:

  ```bash
  python -c "import secrets; print(secrets.token_hex(32))"
  ```

## Database migrations (Alembic)

The project uses Alembic for database migrations. To apply migrations locally (ensure `DATABASE_URL` points to your Postgres instance):

```bash
alembic upgrade head
```

Note: The repository contains an `alembic.ini` and `alembic/versions/` folder with migrations. The Docker image runs migrations automatically at container start using the `docker-entrypoint.sh`.

## Running Celery worker locally

If running via Python environment, start the Celery worker like this (make sure `REDIS_URL` is set):

```bash
celery -A app.core.celery_app.celery_app worker --loglevel=info
```

When using Docker, the `worker` service (defined in `docker-compose.yml`) uses `Dockerfile.worker` and will run a worker process.

## Running tests

The project includes unit and integration tests. Run the test suite with:

```bash
pytest -q
```

The tests set several environment variables in `tests/conftest.py` (e.g. using an SQLite test DB). For local development, you can run individual tests or the full suite.

## Docker notes

- `docker-compose.yml` defines services: `frontend-js`, `web`, `worker`, `redis`, `postgres`.
- Web server will be available at port 8000. Frontend at port 3000.
- Postgres container credentials (used in the compose file):
  - POSTGRES_USER=draftly
  - POSTGRES_PASSWORD=draftly
  - POSTGRES_DB=draftly

## Troubleshooting

- Database connection errors: Verify `DATABASE_URL` and that Postgres is running. If using Docker Compose, ensure `postgres` is healthy before starting `web`.
- Redis connection errors: Verify `REDIS_URL` and Redis status.
- Alembic migration errors: Inspect `alembic/versions` and run `alembic current` / `alembic history` to debug.
- Missing environment variables: Make sure your `.env` contains all required keys (see the "Environment variables" section above).
- To view container logs (Docker):

  ```bash
  docker-compose logs -f web
  ```

## Development tips

- API docs are available at `/docs` (Swagger) and `/redoc` when the server is running.
- Use the `/health` endpoint to confirm the app is up: `curl http://localhost:8000/health`
- The project includes a small frontend in `frontend-js/` that expects the API at `http://localhost:8000` by default.
