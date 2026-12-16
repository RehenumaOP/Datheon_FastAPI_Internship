# syntax=docker/dockerfile:1

# ---------- Stage 1: "builder" installs the packages ----------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build

# Copy ONLY requirements first. Docker caches this layer, so rebuilding after a
# code change does not download all the packages again.
COPY requirements.txt .
RUN pip install --prefix=/install -r requirements.txt


# ---------- Stage 2: the small image that actually runs ----------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite+aiosqlite:////data/bookstore.db

# A normal user instead of root, plus a folder for the database file
RUN useradd --create-home --uid 1000 appuser \
    && mkdir /data \
    && chown appuser:appuser /data

WORKDIR /app

# Take the installed packages from stage 1. The build tools stay behind.
COPY --from=builder /install /usr/local

# Copy only the application files (no tests, no screenshots)
COPY --chown=appuser:appuser database.py models.py schemas.py auth.py ratelimit.py notifications.py main.py ./

USER appuser

# The database lives here, so it survives when the container is replaced
VOLUME /data

EXPOSE 8000

# Docker marks the container "healthy" when this succeeds
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=3)"

# Exec form (a list) so Uvicorn receives stop signals and shuts down cleanly
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]