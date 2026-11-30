"""Single-encoder-pass Whisper transcription for short utterances (<= 30 s).

mlx_whisper.transcribe() re-runs the audio encoder for language detection, decoding and
word alignment (~0.45 s each on an M4 Pro). For one short learner utterance we run the
encoder once and reuse the features for all three steps.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import mlx.core as mx
import numpy as np
from mlx_whisper.audio import N_FRAMES, N_SAMPLES, SAMPLE_RATE, log_mel_spectrogram, pad_or_trim
from mlx_whisper.decoding import DecodingOptions, decode, detect_language
from mlx_whisper.timing import add_word_timestamps
from mlx_whisper.tokenizer import get_tokenizer
from mlx_whisper.transcribe import ModelHolder

from tutor.audio.pcm import Audio

ALLOWED_LANGUAGES = ("en", "vi")
VIETNAMESE_DIACRITICS = set("ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ")


@dataclass(frozen=True, slots=True)
class RawWord:
    word: str
    start: float
    end: float
    probability: float


@dataclass(frozen=True, slots=True)
class RawTranscript:
    text: str
    language: str
    language_prob: float
    words: tuple[RawWord, ...]
    avg_logprob: float
    no_speech_prob: float
    compression_ratio: float


@dataclass(frozen=True, slots=True)
class _Pass:
    """One utterance's encoder output, shared by the plain and the context decode."""

    features: Any
    mel: Any
    num_frames: int
    seconds: float


class _FeatureModel:
    """Model proxy whose cross-attention pass reuses precomputed encoder features."""

    def __init__(self, model: Any, features: mx.array) -> None:
        self._model = model
        self._features = features

    def forward_with_cross_qk(self, mel: mx.array, tokens: mx.array) -> tuple[Any, Any]:
        logits, _, cross_qk = self._model.decoder(tokens, self._features)
        return logits, cross_qk

    def __getattr__(self, name: str) -> Any:
        return getattr(self._model, name)


def pick_language(probs: dict[str, float]) -> tuple[str, float]:
    """Renormalise Whisper's language distribution over English and Vietnamese only."""
    en, vi = probs.get("en", 0.0), probs.get("vi", 0.0)
    total = en + vi
    if total <= 0:
        return "en", 0.5
    return ("en", en / total) if en >= vi else ("vi", vi / total)


def has_vietnamese_diacritics(text: str) -> bool:
    return any(ch in VIETNAMESE_DIACRITICS for ch in text.lower())


class WhisperSinglePass:
    def __init__(self, repo: str) -> None:
        self._model = ModelHolder.get_model(repo, mx.float16)
        self._tokenizer_cache: dict[str, Any] = {}

    def _tokenizer(self, language: str) -> Any:
        if language not in self._tokenizer_cache:
            self._tokenizer_cache[language] = get_tokenizer(
                self._model.is_multilingual,
                num_languages=self._model.num_languages,
                language=language,
                task="transcribe",
            )
        return self._tokenizer_cache[language]

    def transcribe(self, audio: Audio) -> RawTranscript:
        return self.transcribe_twice(audio)[0]

    def transcribe_twice(
        self, audio: Audio, context_for: Callable[[RawTranscript], str] | None = None
    ) -> tuple[RawTranscript, RawTranscript | None]:
        """Decode once plainly; if `context_for(plain)` returns text, decode again with it as
        Whisper's previous-text prompt (encoder output reused, so the second pass is cheap).

        The context (what the teacher just said) lets a repetition drill be heard as such
        ("bird", not "purse"). English only: an English prompt makes Whisper translate
        Vietnamese speech into English.
        """
        clipped = audio[:N_SAMPLES].astype(np.float32)
        num_frames = max(1, len(clipped) * N_FRAMES // N_SAMPLES)
        mel = log_mel_spectrogram(clipped, n_mels=self._model.dims.n_mels, padding=N_SAMPLES)
        mel_segment = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        features = self._model.encoder(mel_segment[None])

        _, lang_probs = detect_language(self._model, features, self._tokenizer("en"))
        language, language_prob = pick_language(lang_probs[0])
        pass_ = _Pass(features, mel_segment, num_frames, len(clipped) / SAMPLE_RATE)

        plain = self._decode(pass_, language, language_prob, prompt=None)
        context = context_for(plain) if context_for is not None and language == "en" else ""
        if not context.strip():
            return plain, None
        return plain, self._decode(pass_, language, language_prob, prompt=context.strip())

    def _decode(
        self, p: _Pass, language: str, language_prob: float, prompt: str | None
    ) -> RawTranscript:
        result = decode(
            self._model,
            p.features[0],
            DecodingOptions(language=language, without_timestamps=True, fp16=True, prompt=prompt),
        )
        tokens = [t for t in result.tokens if t < self._tokenizer(language).eot]
        segment = {"seek": 0, "start": 0.0, "end": p.seconds, "text": result.text, "tokens": tokens}
        add_word_timestamps(
            segments=[segment],
            model=_FeatureModel(self._model, p.features),
            tokenizer=self._tokenizer(language),
            mel=p.mel,
            num_frames=p.num_frames,
            last_speech_timestamp=0.0,
        )
        words = tuple(
            RawWord(w["word"], float(w["start"]), float(w["end"]), float(w["probability"]))
            for w in segment.get("words", [])
        )
        return RawTranscript(
            text=result.text.strip(),
            language=language,
            language_prob=language_prob,
            words=words,
            avg_logprob=float(result.avg_logprob),
            no_speech_prob=float(result.no_speech_prob),
            compression_ratio=float(result.compression_ratio),
        )
