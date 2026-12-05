"""Start the speech service:  python -m tutor.speech.main
(where it listens: TUTOR_SPEECH_HOST / TUTOR_SPEECH_PORT)."""

from __future__ import annotations

from pathlib import Path

import uvicorn

from tutor.logging_setup import configure_logging
from tutor.speech.server import create_speech_app
from tutor.speech.settings import SpeechSettings

# the checkout's .env on the Mac (server/src/tutor/speech/main.py -> four folders up); in the
# container there is none and the settings come from the environment
ENV_FILE = Path(__file__).resolve().parents[4] / ".env"


def load_settings(env_file: Path | None = ENV_FILE) -> SpeechSettings:
    if env_file is not None and env_file.exists():
        return SpeechSettings(_env_file=env_file)
    return SpeechSettings()


def run() -> None:
    settings = load_settings()
    configure_logging(log_file=settings.log_file)
    uvicorn.run(
        create_speech_app(settings),
        host=settings.speech_host,
        port=settings.speech_port,
        log_level="warning",
    )


if __name__ == "__main__":
    run()
