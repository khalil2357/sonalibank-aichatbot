# Backend API (FastAPI + RAG pipeline). Build context: repository root.
FROM python:3.12-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/models/hf
RUN apt-get update && apt-get install -y --no-install-recommends curl tini \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 sbl && useradd --system --uid 10001 --gid sbl --home /app sbl

WORKDIR /app
COPY backend/requirements.lock /tmp/requirements.lock
# CPU-only PyTorch for the reranker (the GPU build is several GB and unused in this image),
# then the exact versions tested in development. CUDA packages are dropped from the lock.
ARG INSTALL_RERANKER=true
RUN set -eux; \
    grep -vE '^(nvidia-|triton==)' /tmp/requirements.lock > /tmp/req.txt; \
    if [ "$INSTALL_RERANKER" = "true" ]; then \
      pip install --index-url https://download.pytorch.org/whl/cpu "torch==$(grep -E '^torch==' /tmp/req.txt | cut -d= -f3)"; \
    else \
      grep -vE '^(torch|sentence-transformers|transformers|tokenizers|safetensors|huggingface-hub)==' /tmp/req.txt > /tmp/r2 && mv /tmp/r2 /tmp/req.txt; \
    fi; \
    pip install -r /tmp/req.txt; rm -f /tmp/req.txt /tmp/requirements.lock

COPY backend/ /app/backend/
COPY scripts/collect.py scripts/create_admin.py /app/scripts/
COPY docker/backend/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 0755 /usr/local/bin/entrypoint.sh && mkdir -p /data /models/hf && chown -R sbl:sbl /data /models

USER sbl
WORKDIR /app/backend
ENV DATA_DIR=/data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/v1/health || exit 1
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
