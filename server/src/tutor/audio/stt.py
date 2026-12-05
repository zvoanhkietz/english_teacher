"""Speech-to-text: mlx-whisper (single encoder pass) on its own thread."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Protocol

import numpy as np
import structlog

from tutor.audio.pcm import STT_SAMPLE_RATE, Audio
from tutor.audio.whisper_single_pass import (
    RawTranscript,
    RawWord,
    WhisperSinglePass,
    has_vietnamese_diacritics,
)
from tutor.errors import SttError
from tutor.threading_utils import SingleThreadModel

log = structlog.get_logger(__name__)

# Whisper's well-known outputs on near-silence / noise.
HALLUCINATIONS = frozenset(
    {
        "thank you.",
        "thank you",
        "thanks for watching!",
        "thanks for watching.",
        "you",
        "bye.",
        "cảm ơn các bạn đã theo dõi.",
        "hãy subscribe cho kênh ghiền mì gõ để không bỏ lỡ những video hấp dẫn",
    }
)


@dataclass(frozen=True, slots=True)
class Word:
    w: str
    start: float
    end: float
    p: float


@dataclass(frozen=True, slots=True)
class SttResult:
    text: str
    language: str
    language_prob: float
    words: tuple[Word, ...]
    # diagnostics for the lesson journal (not part of equality)
    raw_text: str = field(default="", compare=False)
    drop_reason: str = field(default="", compare=False)
    no_speech_prob: float | None = field(default=None, compare=False)
    avg_logprob: float | None = field(default=None, compare=False)

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


EMPTY = SttResult("", "en", 0.0, ())


class SttEngine(Protocol):
    async def transcribe(
        self,
        audio: Audio,
        context: str = "",
        expected: tuple[str, ...] = (),
        short_answers: bool = False,
    ) -> SttResult: ...

    async def warm(self) -> None:
        """Get ready to answer quickly (called when a lesson starts)."""
        ...


_WORD = re.compile(r"[\w']+", re.UNICODE)


def words_of(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def context_overlap(heard: str, context: str) -> float:
    """Share of the heard words that also appear in `context` (0..1)."""
    heard_words = words_of(heard)
    if not heard_words:
        return 0.0
    said = set(words_of(context))
    return sum(1 for w in heard_words if w in said) / len(heard_words)


# A context decode wins only when the learner was clearly repeating the teacher (a drill): it
# must match her words better than the plain decode and keep about the same length, so
# "My purse is orange and red" -> "My bird is orange and red" but never
# "Why you want a bird?" -> "Why are you one of those?" (overlap 0.5).
CONTEXT_MIN_OVERLAP = 0.6
CONTEXT_MAX_LENGTH_RATIO = 1.35


def prefer_context(plain: str, with_context: str, context: str) -> bool:
    gained = context_overlap(with_context, context)
    if gained < CONTEXT_MIN_OVERLAP or gained <= context_overlap(plain, context):
        return False
    a, b = len(words_of(plain)), len(words_of(with_context))
    return max(a, b) <= CONTEXT_MAX_LENGTH_RATIO * max(1, min(a, b))


# Phrases from video subtitles that Whisper invents from noise, at any length.
HALLUCINATION_MARKERS = (
    "ghiền mì gõ",
    "subscribe cho kênh",
    "đăng ký kênh",
    "cảm ơn các bạn đã theo dõi",
    "thanks for watching",
    "like and subscribe",
    "subtitles by",
)


def has_hallucination_marker(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in HALLUCINATION_MARKERS)


# Whisper turns noise, coughs and "uh" into short low-confidence words ("me", "no"). Both the
# words and the whole decode must be unsure: real short answers from a child or next to a fan
# ("Yeah.", "Right.", "We're telling.") have unsure words but a decode above -0.9 (journals
# 2026-12-02), and were being dropped.
NOISE_MAX_WORDS = 2
NOISE_MEAN_PROBABILITY = 0.35
NOISE_MAX_LOGPROB = -0.9
# "Thank you." is Whisper's favourite invention on silence, but children say it too: it is kept
# when Whisper is sure of it (a confident decode, real speech in the recording).
HALLUCINATION_SURE_LOGPROB = -0.5
HALLUCINATION_SURE_NO_SPEECH = 0.3


def looks_like_noise(words: tuple[RawWord, ...], avg_logprob: float = -10.0) -> bool:
    if not words or len(words) > NOISE_MAX_WORDS or avg_logprob > NOISE_MAX_LOGPROB:
        return False
    return sum(w.probability for w in words) / len(words) < NOISE_MEAN_PROBABILITY


def invented(raw: RawTranscript) -> bool:
    """A phrase Whisper makes up from silence, unless it was clearly said."""
    text = raw.text.strip()
    if has_hallucination_marker(text):
        return True
    if text.lower() not in HALLUCINATIONS or len(raw.words) > 4:
        return False
    sure = (
        raw.avg_logprob > HALLUCINATION_SURE_LOGPROB
        and raw.no_speech_prob < HALLUCINATION_SURE_NO_SPEECH
    )
    return not sure


# Share of words that must carry Vietnamese diacritics for a turn to count as Vietnamese, so
# "I came to Hanoi, Đà Lạt and Vũng Tàu" (English with place names) stays English.
VIETNAMESE_WORD_SHARE = 0.5


def is_vietnamese(text: str) -> bool:
    words = words_of(text)
    if not words:
        return False
    marked = sum(1 for w in words if has_vietnamese_diacritics(w))
    return marked / len(words) >= VIETNAMESE_WORD_SHARE


# A one-word answer in a game ("Went!") is hard for Whisper: it hears "Wind." with low
# confidence. When the app knows which words may be the answer, a second decode primed with
# them is used if it contains one of them. Measured 2026-12-01: the primed decode stays
# faithful to other words ("Dog." stays "Dog."), so a wrong guess is not turned into the answer;
# its word probabilities are not usable (near 0), so the words get a nominal one.
EXPECTED_MAX_WORDS = 3  # only short answers are decoded again
EXPECTED_ANSWER_MAX_WORDS = 6  # "The word is went."
EXPECTED_PROBABILITY = 0.7
EXPECTED_AFTER = ("", "noise")  # never after silence, repetition or a hallucination


def expected_prompt(expected: tuple[str, ...]) -> str:
    return "The word is " + " or ".join(expected) + "."


def says_expected(raw: RawTranscript, expected: tuple[str, ...]) -> bool:
    if not raw.words or len(raw.words) > EXPECTED_ANSWER_MAX_WORDS:
        return False
    said = f" {' '.join(words_of(raw.text))} "
    return any(f" {' '.join(words_of(e))} " in said for e in expected if words_of(e))


def drop_reason(
    raw: RawTranscript, no_speech_drop: float, compression_drop: float, short_answers: bool = False
) -> str:
    """Why this transcript is likely not real speech ('' = keep it). `short_answers`: the
    learner is answering a quick question, so a short unsure word is kept (the teacher asks
    again) instead of being dropped as noise."""
    text = raw.text.strip()
    if not text:
        return "empty"
    if raw.no_speech_prob > no_speech_drop and raw.avg_logprob < -1.0:
        return "no_speech"
    if raw.compression_ratio > compression_drop:
        return "repetitive"
    if invented(raw):
        return "hallucination"
    if looks_like_noise(raw.words, raw.avg_logprob) and not short_answers:
        return "noise"
    return ""


def postprocess(
    raw: RawTranscript, no_speech_drop: float, compression_drop: float, short_answers: bool = False
) -> SttResult:
    """Drop likely hallucinations; label language by script, which beats Whisper's LID on L2."""
    reason = drop_reason(raw, no_speech_drop, compression_drop, short_answers)
    text = raw.text.strip()
    nsp, lp = round(raw.no_speech_prob, 3), round(raw.avg_logprob, 3)
    if reason:
        return replace(EMPTY, drop_reason=reason, raw_text=text, no_speech_prob=nsp, avg_logprob=lp)
    language = "vi" if is_vietnamese(text) else "en"
    words = tuple(Word(w.word.strip(), w.start, w.end, w.probability) for w in raw.words)
    return SttResult(
        text, language, raw.language_prob, words, raw_text=text, no_speech_prob=nsp, avg_logprob=lp
    )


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
