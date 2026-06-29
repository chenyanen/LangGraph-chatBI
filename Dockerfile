# ── Stage 1: Build Vue frontend ───────────────────────────────────────────
FROM node:20-alpine AS frontend-builder

WORKDIR /build

COPY frontend/package.json frontend/package-lock.json* ./
RUN npm config set registry https://registry.npmmirror.com && \
    npm install --production=false

COPY frontend/ .
RUN npm run build

# ── Stage 2: Python backend + serve frontend ──────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update --fix-missing && \
    apt-get install -y --no-install-recommends \
        gcc default-libmysqlclient-dev && \
    rm -rf /var/lib/apt/lists/*

# Copy dependency file first for layer caching
COPY pyproject.toml .

# Install dependencies in a virtual env for cleaner copying
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir \
        --index-url https://pypi.tuna.tsinghua.edu.cn/simple \
        --trusted-host pypi.tuna.tsinghua.edu.cn \
        .

# ── Stage 3: Final minimal image ─────────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# Install runtime dependencies only
RUN apt-get update --fix-missing && \
    apt-get install -y --no-install-recommends \
        default-libmysqlclient-dev \
        curl && \
    rm -rf /var/lib/apt/lists/*

# Copy virtual env from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code
COPY src/ ./src/
COPY config/ ./config/
COPY prompts/ ./prompts/
COPY run.py .
COPY pyproject.toml .

# Copy built frontend from stage 1
COPY --from=frontend-builder /build/dist /app/frontend/dist

# Create data directories (will be mounted as volumes)
RUN mkdir -p data/neo4j data/metrics data/sql_pairs data/ddl data/doc data/example

ENV OPENBLAS_NUM_THREADS=1

EXPOSE 8080

CMD ["python", "run.py"]
