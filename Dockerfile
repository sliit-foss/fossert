# syntax=docker/dockerfile:1
FROM node:24-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim

# FreeType and TrueType fonts for certificate rendering
RUN apt-get update && apt-get install -y --no-install-recommends \
    libfreetype6 \
    fonts-dejavu-core \
    fonts-liberation \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# pyproject.toml finds the package under backend/, so the source must be present to install
COPY pyproject.toml .
COPY backend/app ./backend/app

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir .

# Run as an unprivileged user that owns only the data directory
COPY --from=frontend /frontend/dist ./static

RUN groupadd --system --gid 10001 fossert && \
    useradd --system --uid 10001 --gid 10001 --home-dir /app fossert && \
    mkdir -p /app/data/uploads /app/data/generated && \
    chown -R fossert:fossert /app/data
USER fossert

# Behind a reverse proxy, set FORWARDED_ALLOW_IPS to the proxy's address so login
# limits see the real client address. It is not trusted by default.
ENV PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data \
    STATIC_DIR=/app/static \
    MONGODB_URI=mongodb://localhost:27017 \
    MONGODB_DB_NAME=certloop \
    PORT=8000

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}"]
