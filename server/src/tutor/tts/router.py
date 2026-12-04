"""Pick the TTS engine by segment language. All engines output the same PCM16 rate."""

from __future__ import annotations

from collections.abc import AsyncIterator

from tutor.tts.base import TtsChunk, TtsEngine, WordTiming
from tutor.tts.sentence_chunker import Segment
from tutor.tts.voices import split_voices


class TtsRouter:
    def __init__(
        self, en: TtsEngine, vi: TtsEngine, sample_rate: int, english_quotes_in_vi: bool = True
    ) -> None:
        # On by default since 2026-12-04: VieNeu read the quoted English with a Vietnamese accent
        # ("Vietlish", the owner); a short switch of voice is the lesser evil for a learner.
        self._english_quotes_in_vi = english_quotes_in_vi
        for engine in (en, vi):
            if engine.sample_rate != sample_rate:
                raise ValueError(f"engine rate {engine.sample_rate} != {sample_rate}")
        self._engines = {"en": en, "vi": vi}
        self.sample_rate = sample_rate

    def synthesize(self, segment: Segment, pace: str) -> AsyncIterator[TtsChunk]:
        if segment.lang == "vi" and self._english_quotes_in_vi:
            return self._mixed(segment.text, pace)
        engine = self._engines.get(segment.lang, self._engines["en"])
        return engine.synthesize(segment.text.strip(), pace)

    async def _mixed(self, text: str, pace: str) -> AsyncIterator[TtsChunk]:
        """Vietnamese with quoted English: each part in its own voice, one audio stream."""
        offset_ms = 0
        for lang, part in split_voices(text):
            if not part.strip():
                continue
            async for chunk in self._engines[lang].synthesize(part.strip(), pace):
                yield TtsChunk(
                    chunk.pcm16,
                    tuple(
                        WordTiming(w.word, w.start_ms + offset_ms, w.duration_ms)
                        for w in chunk.words
                    ),
                )
                offset_ms += len(chunk.pcm16) * 1000 // (2 * self.sample_rate)
