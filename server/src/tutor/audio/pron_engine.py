"""Pronunciation scoring: what the lesson asks of a scorer, and how a sentence is cut into
the words whose sounds are compared. The model that listens (a wav2vec2 phoneme recogniser) is
in tutor/speech/engines/wav2vec_pron.py."""

from __future__ import annotations

import re
from typing import Protocol

from tutor.audio.pcm import Audio
from tutor.audio.pronunciation import EN_PHONES, PronResult

MAX_SECONDS = 20.0  # longer is not one practice sentence
MIN_SECONDS = 0.25
MAX_WORDS = 30
# quiet added before and after: a recording cut right at the first or last sound makes the
# recogniser miss that sound
EDGE_SILENCE_S = 0.25
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’-]*")

Words = tuple[tuple[str, tuple[str, ...]], ...]


class PronScorer(Protocol):
    async def score(self, audio: Audio, text: str) -> PronResult | None:
        """How clearly `text` was said in `audio` (16 kHz), or None when it cannot be judged."""
        ...

    async def warm(self) -> None:
        """Get ready to answer quickly (called when a lesson starts)."""
        ...


def spoken_words(text: str) -> tuple[str, ...]:
    """The words of a sentence as they are written, without punctuation."""
    return tuple(_WORD.findall(text))


def pair_words(written: tuple[str, ...], sounds: list[list[str]]) -> Words | None:
    """Give each written word its sounds; None when espeak split the sentence differently."""
    if len(written) != len(sounds):
        return None
    known = set(EN_PHONES)
    return tuple(
        (word, tuple(p for p in phones if p in known))
        for word, phones in zip(written, sounds, strict=True)
    )
