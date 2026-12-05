# syntax=docker/dockerfile:1.7

# ============================================================
# Stage 1: Builder
# ============================================================
FROM python:3.12.13-slim-bookworm AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Install uv only in the builder stage (pinned by CI via --build-arg).
ARG UV_VERSION=0.12.8
RUN python -m pip install --no-cache-dir "uv==${UV_VERSION}"

# Install project dependencies.
COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN uv sync --frozen --no-dev --no-editable

# ============================================================
# Stage 2: Runtime
# ============================================================
FROM python:3.12.13-slim-bookworm AS runtime

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Create non-root user.
RUN groupadd --system --gid 10001 app \
    && useradd \
        --system \
        --uid 10001 \
        --gid app \
        --home /app \
        app

WORKDIR /app

# Copy installed Python environment.
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# Copy runtime resources.
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app scripts/entrypoint.sh ./scripts/entrypoint.sh

# Ensure entrypoint is executable.
RUN chmod 755 /app/scripts/entrypoint.sh

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s \
            --timeout=5s \
            --start-period=15s \
            --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"

ENTRYPOINT ["/app/scripts/entrypoint.sh"]
