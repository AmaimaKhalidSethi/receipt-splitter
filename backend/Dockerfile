# Backend image for Render (free web service, Docker runtime). Build context: ./backend
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OMP_THREAD_LIMIT=1

# Tesseract is a system binary, not a pip package. Verify it at BUILD time so a missing binary
# or language pack fails the deploy instead of failing the first user's upload.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/* \
 && tesseract --version \
 && tesseract --list-langs | grep -qx eng

RUN useradd --create-home --uid 10001 appuser
WORKDIR /app

# Dependencies first: this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY migrations ./migrations
USER appuser

# Render injects $PORT (default 10000). ONE worker on purpose: 512 MB RAM, and the in-process
# OCR queue and rate limiter assume a single process. Render uses healthCheckPath (render.yaml);
# this HEALTHCHECK only matters for local `docker run`.
EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"10000\")}/api/v1/health', timeout=4)"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-server-header"]
