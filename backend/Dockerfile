# ── Backend Dockerfile ────────────────────────────────────────────────────────
# Multi-stage build: builder installs deps, final image runs the app.
# Build from the repo root:
#   docker build -f backend/Dockerfile -t fitai-backend .

# ── Stage 1: dependency install ───────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app

# System deps needed to compile psycopg2 (not needed for psycopg2-binary, but
# included as a safeguard for any future native extension).
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# ── Stage 2: runtime image ────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini

# Non-root user for security
RUN addgroup --system fitai && adduser --system --ingroup fitai fitai
USER fitai

EXPOSE 8000

# Run Alembic migrations then start Uvicorn.
# In production, run migrations as a separate one-off task before deploying
# the main process — this CMD is a convenience for single-container deploys.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2"]
