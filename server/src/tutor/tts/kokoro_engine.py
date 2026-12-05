"""English TTS: Kokoro-82M on CPU, with word timings for lip-sync."""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator, Iterator
from typing import Any

import numpy as np
import soxr
import structlog

from tutor.audio.pcm import Audio, pcm16_bytes
from tutor.threading_utils import SingleThreadModel
from tutor.tts.base import TtsChunk, WordTiming, speed_of, stream_from_thread, tone_semitones
from tutor.tts.level import louder
from tutor.tts.stretch import stretch

log = structlog.get_logger(__name__)
SAMPLE_RATE = 24000
_PUNCT_ONLY = set(".,!?;:—–-…\"'()")
_SAME = 1e-6  # two speeds this close are the same speed


# Below this Kokoro drags its long vowels into a metallic buzz ("Oh" at 0.84x already did,
# heard by the owner 2026-12-04); 0.89x (her natural rate, raised 2 semitones) was clean.
MIN_SPEED = 0.89
# The slowness a pace asks for and Kokoro may not read is given to the finished audio instead:
# it is made longer at the same pitch (tts/stretch.py), up to this much. With the pause alone a
# beginner heard every word at her natural rate, and found her too fast (2026-12-04/05).
# 1.0 turns the stretching off.
MAX_STRETCH = 1.3
# share of the slowness still missing after that which becomes a pause after the sentence,
# capped: a beginner still gets time to take the sentence in
PAUSE_SHARE = 0.5
MAX_PAUSE_S = 1.0


def pitch_ratio(semitones: float) -> float:
    return float(2 ** (semitones / 12))


def _wanted_speed(pace: str, semitones: float) -> float:
    return speed_of(pace) / pitch_ratio(semitones + tone_semitones(pace))


def kokoro_speed(pace: str, semitones: float) -> float:
    """The speed Kokoro reads at (before the pitch raise speeds it up): never below MIN_SPEED."""
    return max(MIN_SPEED, _wanted_speed(pace, semitones))


def stretch_of(pace: str, semitones: float, limit: float = MAX_STRETCH) -> float:
    """How much longer the read audio is made, for the slowness Kokoro could not read."""
    missing = kokoro_speed(pace, semitones) / _wanted_speed(pace, semitones)
    return max(1.0, min(limit, missing))


def pause_after_s(seconds: float, pace: str, semitones: float, limit: float = MAX_STRETCH) -> float:
    """Silence after a sentence of `seconds`, for the slowness it still lacks when read and
    stretched."""
    wanted = _wanted_speed(pace, semitones)
    got = kokoro_speed(pace, semitones) / stretch_of(pace, semitones, limit)
    if got <= wanted * (1 + _SAME):
        return 0.0
    return round(min(MAX_PAUSE_S, PAUSE_SHARE * seconds * (got / wanted - 1)), 2)


def raise_pitch(audio: Audio, ratio: float) -> Audio:
    """Play `audio` `ratio` x faster: pitch and formants rise (a younger voice), length shrinks.

    Paired with synthesising at speed / ratio, the speaking rate stays the same. Unlike a phase
    vocoder this has no "robotic" artefacts.
    """
    if ratio == 1.0:
        return audio
    out: Audio = soxr.resample(audio, SAMPLE_RATE * ratio, SAMPLE_RATE).astype(np.float32)
    return out


def word_timings(
    tokens: list[Any] | None, offset_s: float, time_scale: float = 1.0
) -> tuple[WordTiming, ...]:
    """Kokoro tokens -> word timings in ms from the start of the segment (punctuation skipped)."""
    out: list[WordTiming] = []
    for tok in tokens or []:
        if tok.start_ts is None or tok.end_ts is None:
            continue
        text = (tok.text or "").strip()
        if not text or set(text) <= _PUNCT_ONLY:
            continue
        start = round((offset_s + tok.start_ts * time_scale) * 1000)
        end = round((offset_s + tok.end_ts * time_scale) * 1000)
        out.append(WordTiming(text, start, max(1, end - start)))
    return tuple(out)


class KokoroEngine:
    sample_rate = SAMPLE_RATE

    def __init__(
        self,
        voice: str,
        pitch_semitones: float = 0.0,
        max_stretch: float = MAX_STRETCH,
        gain_db: float = 0.0,
    ) -> None:
        self._voice = voice
        self._semitones = pitch_semitones
        self._max_stretch = max_stretch
        self._gain_db = gain_db  # Kokoro speaks quietly: made louder as sent (tts/level.py)
        self._model = SingleThreadModel("tts-en", lambda: _load(voice))
        self._count = 0

    def wait_loaded(self) -> None:
        self._model.wait_loaded()

    def synthesize(self, text: str, pace: str) -> AsyncIterator[TtsChunk]:
        ratio = pitch_ratio(self._semitones + tone_semitones(pace))
        speed = kokoro_speed(pace, self._semitones)  # slower now, sped back up by raise_pitch
        longer = stretch_of(pace, self._semitones, self._max_stretch)

        def produce(pipeline: Any, stop: threading.Event) -> Iterator[TtsChunk]:
            offset = 0.0
            for result in pipeline(text, voice=self._voice, speed=speed):
                if stop.is_set():
                    return
                raised = raise_pitch(np.asarray(result.audio, dtype=np.float32), ratio)
                audio = louder(stretch(raised, longer, SAMPLE_RATE), self._gain_db)
                scale = len(audio) / len(raised) / ratio if len(raised) else 1 / ratio
                timings = word_timings(result.tokens, offset, time_scale=scale)
                yield TtsChunk(pcm16_bytes(audio), timings)
                offset += len(audio) / SAMPLE_RATE
            pause = pause_after_s(offset, pace, self._semitones, self._max_stretch)
            if pause > 0 and not stop.is_set():
                yield TtsChunk(bytes(2 * round(SAMPLE_RATE * pause)))
            self._count += 1
            if self._count % 50 == 0:
                log.info("tts.kokoro_rss", sentences=self._count, rss_mb=_rss_mb())

        return stream_from_thread(self._model, produce)


def _load(voice: str) -> Any:
    from kokoro import KPipeline

    pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    list(pipeline("Warm up.", voice=voice))
    return pipeline


def _rss_mb() -> int:
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // (1024 * 1024)
