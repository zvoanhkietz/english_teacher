"""Speech-to-text: mlx-whisper (single encoder pass) on its own thread. The rules that judge
what it heard are in tutor/audio/stt.py."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import structlog

from tutor.audio.pcm import STT_SAMPLE_RATE, Audio
from tutor.audio.stt import (
    EXPECTED_AFTER,
    EXPECTED_MAX_WORDS,
    EXPECTED_PROBABILITY,
    SttResult,
    context_overlap,
    drop_reason,
    expected_prompt,
    postprocess,
    prefer_context,
    says_expected,
)
from tutor.audio.transcript import RawTranscript
from tutor.errors import SttError
from tutor.speech.engines.whisper_single_pass import WhisperSinglePass
from tutor.threading_utils import SingleThreadModel

log = structlog.get_logger(__name__)


class MlxWhisperStt:
    def __init__(self, repo: str, no_speech_drop: float, compression_drop: float) -> None:
        self._model = SingleThreadModel("stt", lambda: _load(repo))
        self._no_speech_drop = no_speech_drop
        self._compression_drop = compression_drop

    def wait_loaded(self) -> None:
        self._model.wait_loaded()

    async def warm(self) -> None:
        """Runs the model once on silence. Unused for hours, its first answer took 8.6 s
        (journal 2026-12-02 19:29); done while Emma greets, the learner's first words do not
        wait for it."""
        silence = np.zeros(STT_SAMPLE_RATE, dtype=np.float32)
        try:
            await self._model.call(lambda m: m.transcribe(silence))
        except Exception:  # only a head start: the lesson goes on without it
            log.exception("stt.warm_failed")

    async def transcribe(
        self,
        audio: Audio,
        context: str = "",
        expected: tuple[str, ...] = (),
        short_answers: bool = False,
    ) -> SttResult:
        """`context`: the teacher's last English words, used only to fix a real English
        utterance that repeats them; noise is judged without it (with a context Whisper turns
        noise into plausible sentences). `expected`: words that may be the answer in a game."""
        drops = (self._no_speech_drop, self._compression_drop)

        def context_for(raw: RawTranscript) -> str:
            short = 0 < len(raw.words) <= EXPECTED_MAX_WORDS
            usable = short and drop_reason(raw, *drops) in EXPECTED_AFTER
            if expected and usable and not says_expected(raw, expected):
                return expected_prompt(expected)
            if not context or drop_reason(raw, *drops):
                return ""
            return context if context_overlap(raw.text, context) > 0 else ""

        try:
            plain_raw, context_raw = await self._model.call(
                lambda m: m.transcribe_twice(audio, context_for)
            )
        except Exception as exc:
            log.exception("stt.failed")
            raise SttError(str(exc)) from exc
        plain = postprocess(plain_raw, *drops, short_answers)
        if context_raw is None:
            return plain
        if expected and says_expected(context_raw, expected):
            log.info("stt.expected_heard", words=len(context_raw.words))
            heard = postprocess(context_raw, *drops, True)
            words = tuple(replace(w, p=EXPECTED_PROBABILITY) for w in heard.words)
            return replace(heard, words=words, raw_text=plain_raw.text.strip())
        if expected:  # primed with the answer but it was not said: the plain decode stands
            return plain
        alt = postprocess(context_raw, self._no_speech_drop, self._compression_drop)
        if not alt.is_empty and prefer_context(plain.text, alt.text, context):
            # lengths only: INFO lands in data/server.log; the words are in the lesson journal
            log.info("stt.context_used", plain_chars=len(plain.text), context_chars=len(alt.text))
            return replace(alt, raw_text=plain.text)
        return plain


def _load(repo: str) -> WhisperSinglePass:
    model = WhisperSinglePass(repo)
    model.transcribe(np.zeros(16000, dtype=np.float32))  # compile kernels now, not on turn 1
    return model
