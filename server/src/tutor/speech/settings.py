"""Settings of the speech service: which models it loads, how they sound and what Whisper may
drop. The app's own Settings (tutor/config.py) inherit these, so one process can still load
the models itself (the Mac) and every TUTOR_* name stays what it was. Nothing of the app is
imported here: this file is part of the speech image."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SpeechSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TUTOR_", extra="ignore", frozen=True)

    # where the speech service listens (python -m tutor.speech.main). In its container it is
    # 0.0.0.0 on the compose network only: the port is never published
    speech_host: str = "127.0.0.1"
    speech_port: int = Field(default=8790, ge=1, le=65535)

    stt_repo: str = "mlx-community/whisper-large-v3-turbo"
    smart_turn_repo: str = "pipecat-ai/smart-turn-v3"
    smart_turn_file: str = "smart-turn-v3.2-cpu.onnx"
    # Chosen by ear on 2026-12-04 from every Kokoro US voice at its own pitch and +2: af_bella
    # raised a little (the earlier af_heart +4 sounded shrill, "chói tai"); and from every VieNeu
    # female voice at +0/+1/+2: Ngọc Linh +2, which also speaks ~12% quicker
    # (speech/engines/vieneu.py).
    voice_en: str = "af_bella"
    voice_en_pitch_semitones: float = 2.0
    # how much longer her English may be made after it is read, for the slowness a beginner's
    # pace asks for (tts/stretch.py); 1.0 turns it off and gives a pause after the sentence
    voice_en_max_stretch: float = Field(default=1.3, ge=1.0, le=1.6)
    voice_vi: str = "Ngọc Linh"
    voice_vi_pitch_semitones: float = 2.0
    # how much louder each voice is sent (dB; tts/level.py): learners on phones found her quiet
    # at full volume; English was 5 dB softer than Vietnamese (measured 2026-12-05)
    voice_en_gain_db: float = Field(default=6.0, ge=-12.0, le=12.0)
    voice_vi_gain_db: float = Field(default=2.0, ge=-12.0, le=12.0)
    # pronunciation scoring of practice sentences (a phoneme recogniser, ~1.3 GB of memory)
    pronunciation: bool = True
    pron_repo: str = "facebook/wav2vec2-lv-60-espeak-cv-ft"
    # what Whisper heard is dropped as noise above these (tutor/audio/stt.py drop_reason)
    no_speech_drop: float = 0.6
    compression_ratio_drop: float = 2.4

    # the server log also to this file (rotated, tutor/logging_setup.py); unset: stdout only.
    # compose.emma.yaml sets it: a container's stdout is gone after each deploy
    log_file: Path | None = None
    # GPU memory (tutor/speech/gpu_memory.py): cap on the buffers MLX keeps cached, in MB (unset: no
    # cap, as on the Mac; compose.emma.yaml sets 256 for the 8 GB card), and how often the card's
    # memory is logged while lessons go on (0: never)
    mlx_cache_mb: int | None = Field(default=None, ge=0)
    gpu_log_every_s: float = Field(default=60.0, ge=0)
