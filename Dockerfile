# syntax=docker/dockerfile:1
#
# Workbench application image (FastAPI server). The docs site, Ollama, OpenWebUI
# and diagram servers are separate services — see compose/docker-compose.yml.
#
# Build:  docker build -t archaitect-workbench .
# Run:    docker run -p 8000:8000 -v workbench_data:/app/data archaitect-workbench
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# Install dependencies first so Docker layer-caching skips reinstalls when only
# application code changes.
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt

COPY . .

# Run as a non-root user; pre-create the SQLite data dir it will own.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser /app
USER appuser

EXPOSE 8000

# Seed a demo project on first boot so a fresh instance isn't empty. Override
# with -e AW_SEED_DEMO=0 for a clean start.
ENV AW_SEED_DEMO=1

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"

CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8000"]
