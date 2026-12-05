# syntax=docker/dockerfile:1
# Emma's speech service for a Linux host with an NVIDIA GPU (the Windows box, through Docker
# Desktop): Whisper, Smart Turn, the two voices and the pronunciation scorer behind a small HTTP
# API (server/src/tutor/speech). Slow to start (it loads the models), so it holds nothing that
# changes often: what it is made of is listed in deploy/speech.Dockerfile.dockerignore, and only
# a change to those files restarts it (scripts/windows/emma-deploy.ps1).
# The models are not in the image: deploy/speech-entrypoint.sh fetches them once into /hf.

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates build-essential tzdata \
 && rm -rf /var/lib/apt/lists/*
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never \
    HF_HOME=/hf PYTHONUNBUFFERED=1 TZ=Asia/Ho_Chi_Minh
WORKDIR /app/server
COPY server/pyproject.toml server/uv.lock ./
# the uv cache stays in a BuildKit cache, out of the image
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --group speech --no-install-project
# the part of the `tutor` package this service imports, no more (the ignore file)
COPY server/ ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --group speech
WORKDIR /app
COPY deploy/speech-entrypoint.sh ./deploy/speech-entrypoint.sh
COPY scripts/download_models.py ./scripts/download_models.py
RUN sed -i 's/\r$//' deploy/speech-entrypoint.sh && chmod +x deploy/speech-entrypoint.sh
HEALTHCHECK --interval=30s --timeout=5s --start-period=15m \
  CMD curl -sf http://127.0.0.1:8790/health || exit 1
ENTRYPOINT ["/app/deploy/speech-entrypoint.sh"]
