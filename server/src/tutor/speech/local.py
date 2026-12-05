"""The models, loaded in this process: Whisper, Smart Turn, the two voices and the pronunciation
scorer. The speech service loads them this way (speech/server.py), and so does an app that has no
speech service to ask (the Mac: tutor/main.py build_real_engines)."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.audio.pron_engine import PronScorer
from tutor.audio.stt import SttEngine
from tutor.audio.turn_detector import TurnDetector
from tutor.speech.settings import SpeechSettings
from tutor.tts.base import TtsEngine


@dataclass(frozen=True, slots=True)
class SpeechEngines:
    stt: SttEngine
    turn: TurnDetector
    en: TtsEngine
    vi: TtsEngine
    pron: PronScorer | None = None  # None: pronunciation is not measured


def build_local_engines(settings: SpeechSettings) -> SpeechEngines:
    """Blocks until every model is loaded (their loaders run in parallel, each on its thread)."""
    from tutor.speech.engines.kokoro import KokoroEngine
    from tutor.speech.engines.smart_turn import SmartTurnDetector
    from tutor.speech.engines.vieneu import VieneuEngine
    from tutor.speech.engines.wav2vec_pron import Wav2VecPronScorer
    from tutor.speech.engines.whisper_stt import MlxWhisperStt
    from tutor.speech.gpu_memory import limit_mlx_cache

    limit_mlx_cache(settings.mlx_cache_mb)  # before Whisper loads: its warm-up fills the cache
    stt = MlxWhisperStt(settings.stt_repo, settings.no_speech_drop, settings.compression_ratio_drop)
    turn = SmartTurnDetector(settings.smart_turn_repo, settings.smart_turn_file)
    en = KokoroEngine(
        settings.voice_en,
        settings.voice_en_pitch_semitones,
        settings.voice_en_max_stretch,
        settings.voice_en_gain_db,
    )
    vi = VieneuEngine(
        settings.voice_vi, settings.voice_vi_pitch_semitones, settings.voice_vi_gain_db
    )
    pron = Wav2VecPronScorer(settings.pron_repo) if settings.pronunciation else None
    for engine in (stt, turn, en, vi, pron):
        if engine is not None:
            engine.wait_loaded()
    return SpeechEngines(stt, turn, en, vi, pron)
