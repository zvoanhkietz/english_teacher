"""The pronunciation scorer that listens: a wav2vec2 phoneme recogniser on its own thread.

`facebook/wav2vec2-lv-60-espeak-cv-ft` writes speech as espeak's IPA sounds; espeak (through
phonemizer) writes the sentence the learner was asked to say in the same sounds, so the two can
be compared sound by sound (tutor.audio.pronunciation). About 50-150 ms per sentence on an
M-series GPU; the model takes ~1.3 GB of memory.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import structlog

from tutor.audio.pcm import STT_SAMPLE_RATE, Audio
from tutor.audio.pronunciation import (
    EN_PHONES,
    PronResult,
    assemble,
    english_view,
    score_phones,
)
from tutor.threading_utils import SingleThreadModel

log = structlog.get_logger(__name__)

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


@dataclass(slots=True)
class _Loaded:
    model: Any
    extractor: Any
    columns: list[int]  # the recogniser's column of blank, then of each EN_PHONES sound
    espeak: Any
    separator: Any
    device: str

    def phonemes(self, text: str) -> Words | None:
        written = spoken_words(text)[:MAX_WORDS]
        if not written:
            return None
        whole = self._phonemize([" ".join(written)])[0]
        paired = pair_words(written, whole)
        if paired is None:
            # "thirty-three" or "don't" was read as two words: sound each written word out on
            # its own and keep all of its sounds together
            alone = [
                [p for part in parts for p in part] for parts in self._phonemize(list(written))
            ]
            paired = pair_words(written, alone)
        return paired

    def _phonemize(self, texts: list[str]) -> list[list[list[str]]]:
        lines = self.espeak.phonemize(texts, separator=self.separator, strip=True)
        return [[word.split() for word in line.split("|") if word.strip()] for line in lines]

    def logprobs(self, audio: Audio) -> np.ndarray[Any, Any]:
        import torch

        inputs = self.extractor(audio, sampling_rate=STT_SAMPLE_RATE, return_tensors="pt")
        with torch.no_grad():
            logits = self.model(inputs.input_values.to(self.device)).logits[0]
        return np.asarray(torch.log_softmax(logits.float(), dim=-1).cpu().numpy())

    def score(self, audio: Audio, text: str) -> PronResult | None:
        seconds = len(audio) / STT_SAMPLE_RATE
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            return None
        words = self.phonemes(text)
        phones = [p for _, sounds in words or () for p in sounds]
        if words is None or not phones:
            return None
        edge = np.zeros(round(EDGE_SILENCE_S * STT_SAMPLE_RATE), dtype=np.float32)
        padded = np.concatenate((edge, audio.astype(np.float32), edge))
        view = english_view(self.logprobs(padded), self.columns)
        return assemble(text.strip(), words, score_phones(view, phones))


def _load(repo: str) -> _Loaded:
    import espeakng_loader
    import torch
    from huggingface_hub import hf_hub_download
    from phonemizer.backend import EspeakBackend
    from phonemizer.backend.espeak.wrapper import EspeakWrapper
    from phonemizer.separator import Separator
    from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC

    with open(hf_hub_download(repo, "vocab.json"), encoding="utf-8") as f:
        vocab: dict[str, int] = json.load(f)
    missing = [p for p in EN_PHONES if p not in vocab]
    if missing:
        raise RuntimeError(f"{repo} does not know these sounds: {missing}")
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model: Any = Wav2Vec2ForCTC.from_pretrained(repo)
    model = model.eval().to(device)
    # espeak ships inside the espeakng_loader wheel; each backend loads a private copy of the
    # library, so this one never meets the English voice's own espeak on another thread
    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    loaded = _Loaded(
        model=model,
        extractor=Wav2Vec2FeatureExtractor.from_pretrained(repo),
        columns=[vocab["<pad>"], *(vocab[p] for p in EN_PHONES)],
        espeak=EspeakBackend(
            "en-us", with_stress=False, preserve_punctuation=False, language_switch="remove-flags"
        ),
        separator=Separator(phone=" ", word=" | ", syllable=""),
        device=device,
    )
    loaded.score(np.zeros(STT_SAMPLE_RATE, dtype=np.float32), "hello")  # warm up
    log.info("pron.loaded", repo=repo, device=device)
    return loaded


class Wav2VecPronScorer:
    def __init__(self, repo: str) -> None:
        self._model = SingleThreadModel("pron", lambda: _load(repo))

    def wait_loaded(self) -> None:
        self._model.wait_loaded()

    async def warm(self) -> None:
        """Unused for hours, its first measurement missed its 2 s limit and was skipped
        (journal 2026-12-02 19:29): run it once on silence when a lesson starts."""
        silence = np.zeros(STT_SAMPLE_RATE, dtype=np.float32)
        try:
            await self._model.call(lambda loaded: loaded.score(silence, "hello"))
        except Exception:  # only a head start
            log.exception("pron.warm_failed")

    async def score(self, audio: Audio, text: str) -> PronResult | None:
        try:
            return await self._model.call(lambda loaded: loaded.score(audio, text))
        except Exception:  # a failed measurement must never cost the learner their turn
            log.exception("pron.failed", chars=len(text))
            return None
