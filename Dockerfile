# ── Dashboard ─────────────────────────────────────────────────────────────────
FROM node:22-slim AS dashboard
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ── App ───────────────────────────────────────────────────────────────────────
FROM python:3.11-slim

# Semantic search is optional: it needs about 1 GB RAM.
#   docker build --build-arg WITH_DENSE=true .   and run with RETRIEVAL_MODE=hybrid
ARG WITH_DENSE=false
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ENVIRONMENT=production HF_HOME=/app/models FASTEMBED_CACHE_PATH=/app/models

# Hugging Face Spaces runs containers as uid 1000
RUN useradd -m -u 1000 app
WORKDIR /app

COPY requirements.txt requirements-dense.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$WITH_DENSE" = "true" ]; then pip install --no-cache-dir -r requirements-dense.txt; fi

COPY app/ ./app/
COPY shops/ ./shops/
COPY scripts/ ./scripts/
COPY --from=dashboard /build/static/ ./static/

RUN if [ "$WITH_DENSE" = "true" ]; then python -c "from app.core.retrieval import DenseIndex; DenseIndex.embed(['warm up'])"; fi \
 && mkdir -p data && chown -R app:app /app
USER app

# Render sets PORT; Hugging Face Spaces expects 7860
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://localhost:{os.getenv(\"PORT\", \"7860\")}/health')"

# One worker: SQLite and the in-memory rate limits belong to one process
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --proxy-headers --forwarded-allow-ips '*'"]
