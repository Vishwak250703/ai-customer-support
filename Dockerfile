# ── Stage 1: Build React frontend ─────────────────────────────────────────────
FROM node:20-slim AS frontend-builder

WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --prefer-offline

COPY frontend/ ./
RUN npm run build


# ── Stage 2: Python backend + built frontend ───────────────────────────────────
FROM python:3.11-slim

# Non-root user required by HF Spaces (uid 1000)
RUN useradd -m -u 1000 -s /bin/bash appuser

WORKDIR /app

# System deps for fastembed (onnxruntime) and FAISS
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc g++ libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps (separate layer for cache efficiency)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# Copy backend source
COPY app/ ./app/
COPY data/ ./data/
COPY scripts/ ./scripts/

# Copy built frontend (vite outDir is '../static' relative to /build, so output is at /static)
COPY --from=frontend-builder /static/ ./static/

# Pre-download the embedding model so the first request isn't slow
RUN python -c "from fastembed import TextEmbedding; list(TextEmbedding('BAAI/bge-small-en-v1.5').embed(['warmup']))" 2>/dev/null || true

# Create data dirs and set ownership
RUN mkdir -p ./data/vector_store \
 && chown -R appuser:appuser /app

USER appuser

# HF Spaces requires port 7860
EXPOSE 7860

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:7860/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1", "--log-level", "info"]
