"""Vietnamese TTS: VieNeu-TTS v3 Turbo (fp32), streamed and resampled 48k -> 24k.
It picks its own device: on the NVIDIA box it runs on CUDA (~1.3 GB of the card, measured
2026-12-05), elsewhere on the CPU."""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator, Iterator
from typing import Any

import numpy as np
import soxr

from tutor.audio.pcm import pcm16_bytes
from tutor.threading_utils import SingleThreadModel
from tutor.tts.base import TtsChunk, stream_from_thread
from tutor.tts.level import louder

SOURCE_RATE = 48000
SAMPLE_RATE = 24000


def source_rate(pitch_semitones: float) -> float:
    """The rate her 48 kHz audio is read at: higher than it really is raises the voice and quickens
    it together (+2 semitones: ~12% quicker), the way a girl talks, with no artefacts."""
    return SOURCE_RATE * float(2 ** (pitch_semitones / 12))


class VieneuEngine:
    """No word timings: Vietnamese lip-sync is audio-driven on the client."""

    sample_rate = SAMPLE_RATE

    def __init__(self, voice: str, pitch_semitones: float = 0.0, gain_db: float = 0.0) -> None:
        self._voice = voice
        self._source_rate = source_rate(pitch_semitones)
        self._gain_db = gain_db  # level with the English voice (tts/level.py)
        self._model = SingleThreadModel("tts-vi", lambda: _load(voice))

    def wait_loaded(self) -> None:
        self._model.wait_loaded()

    def synthesize(self, text: str, pace: str) -> AsyncIterator[TtsChunk]:
        def produce(tts: Any, stop: threading.Event) -> Iterator[TtsChunk]:
            resampler = soxr.ResampleStream(self._source_rate, SAMPLE_RATE, 1, dtype="float32")
            for frame in tts.infer_stream(text, voice=self._voice):
                if stop.is_set():
                    return
                out = resampler.resample_chunk(np.asarray(frame, dtype=np.float32))
                if len(out):
                    yield TtsChunk(pcm16_bytes(louder(out, self._gain_db)))
            tail = resampler.resample_chunk(np.zeros(0, dtype=np.float32), last=True)
            if len(tail):
                yield TtsChunk(pcm16_bytes(louder(tail, self._gain_db)))

        return stream_from_thread(self._model, produce)


def _load(voice: str) -> Any:
    from vieneu import Vieneu

    tts = Vieneu(precision="fp32")
    list(tts.infer_stream("Xin chào.", voice=voice))
    return tts
