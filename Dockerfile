# Build context: studio/ (parent of studio-courses/) — run from studio-courses/:
#   docker compose up --build  (per-service)
# or from studio/ (parent):
#   docker compose up --build  (umbrella)

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /workspace

# studio-core first for layer caching (changes less often than app code)
COPY studio-shared/python/studio-core/ ./studio-shared/python/studio-core/

# Dependency manifest
COPY studio-courses/pyproject.toml studio-courses/uv.lock ./studio-courses/

WORKDIR /workspace/studio-courses
RUN uv sync --frozen --no-dev

# App source
COPY studio-courses/app/ ./app/
COPY studio-courses/migrations/ ./migrations/
COPY studio-courses/alembic.ini ./

EXPOSE 5001
# -w 1: the Todoist background reconcile scheduler starts one thread per
# gunicorn worker; keep workers=1 so only one reconcile loop runs per pod.
# Scale via replicas (with TODOIST_RECONCILE_ENABLED=true on exactly one).
CMD ["sh", "-c", "uv run --no-sync alembic upgrade head && uv run --no-sync gunicorn -w 1 -b 0.0.0.0:5001 'app:create_app()'"]
