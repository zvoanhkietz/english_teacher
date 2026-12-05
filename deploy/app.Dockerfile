# syntax=docker/dockerfile:1
# Emma's app: the API, the lesson socket, Claude and the database (server/src/tutor). No model
# and no GPU: her ears and voice are asked of the speech service (deploy/speech.Dockerfile,
# TUTOR_SPEECH_URL), and the web app is served by Caddy from a volume (deploy/web.Dockerfile).
# So this image is small and the app starts in a few seconds: it is the part that changes most.
# What it is made of: deploy/app.Dockerfile.dockerignore.

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/
# git: tutor reads the commit log (learner/code_links.py); tzdata: learners' hours are local time
RUN apt-get update \
 && apt-get install -y --no-install-recommends git curl ca-certificates build-essential tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory '*'
# TZ: badges count early, late and weekend lessons in the learners' time (Vietnam), not UTC
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 TZ=Asia/Ho_Chi_Minh
WORKDIR /app/server
COPY server/pyproject.toml server/uv.lock ./
# without the `speech` group: no torch, no MLX, no model library (server/pyproject.toml)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-group speech --no-install-project
COPY server/ ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-group speech
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s \
  CMD curl -sf http://127.0.0.1:8787/health || exit 1
CMD ["/app/server/.venv/bin/python", "-m", "tutor.main"]
