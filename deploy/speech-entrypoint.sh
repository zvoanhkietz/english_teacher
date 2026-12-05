#!/bin/sh
# Start Emma's speech service in its container (deploy/speech.Dockerfile).
# The models live in the /hf volume. Once they are all there, the service starts without asking
# Hugging Face anything (HF_HUB_OFFLINE=1), like `make start` on the Mac: some forty requests
# per start only to hear "no change". A marker in the volume names what was fetched: the model
# settings (speech/settings.py, download_models.py, TUTOR_* overrides). When they change, or the
# first time, every model is fetched again first (only what is missing is downloaded).
# TUTOR_HF_ONLINE=1 skips the marker: the service asks the hub, e.g. to pick up a newer model.
set -eu

PY=/app/server/.venv/bin/python
HF_HOME="${HF_HOME:-/hf}"
want="$( { cat /app/server/src/tutor/speech/settings.py /app/scripts/download_models.py; env | grep '^TUTOR_' | sort; } | sha256sum | cut -c1-16)"
marker="$HF_HOME/.emma-models-$want"

if [ "${TUTOR_HF_ONLINE:-}" != "1" ]; then
  if [ ! -f "$marker" ]; then
    echo "emma: fetching the models into $HF_HOME (the first time takes a few minutes)"
    if (cd /app/server && "$PY" /app/scripts/download_models.py); then
      rm -f "$HF_HOME"/.emma-models-*
      touch "$marker"
    else
      # no network, or the hub is down: try with what the volume already has
      echo "emma: could not fetch the models; starting with the ones already in $HF_HOME" >&2
    fi
  fi
  export HF_HUB_OFFLINE=1
fi

cd /app/server
exec "$PY" -m tutor.speech.main
