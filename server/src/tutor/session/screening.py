"""Decide whether a learner utterance is real speech before it can affect the conversation.

The mic hears more than the learner: the teacher's own voice leaking from the speakers (echo),
breathing, keyboard, room noise. Only an utterance Whisper turns into words that the teacher is
not saying herself may interrupt the teacher or cancel a reply being prepared.
"""

from __future__ import annotations

import wave
from datetime import datetime
from pathlib import Path

import numpy as np
import structlog

from tutor.audio.pcm import Audio, pcm16_bytes
from tutor.audio.stt import words_of
from tutor.audio.whisper_single_pass import has_vietnamese_diacritics

log = structlog.get_logger(__name__)

# share of the heard words that the teacher is saying right now -> it is her own echo
ECHO_OVERLAP = 0.6


def is_echo(heard: str, teacher_text: str) -> bool:
    """True when what the mic heard is mostly the teacher's own words."""
    heard_words = words_of(heard)
    if not heard_words or not teacher_text:
        return False
    said = set(words_of(teacher_text))
    shared = sum(1 for w in heard_words if w in said)
    return shared / len(heard_words) >= ECHO_OVERLAP


# Short words that do ask the teacher to stop, even as a one-word reply.
STOP_WORDS = frozenset(
    {
        "wait",
        "stop",
        "sorry",
        "pardon",
        "what",
        "repeat",
        "again",
        "excuse",
        "hold",
        "slow",
        "khoan",
        "dừng",
        "chờ",
        "gì",
    }
)
BACKCHANNEL_MAX_WORDS = 2


# Over the teacher, only clearly heard words may stop her (a TV or people talking nearby comes
# out of Whisper as low-confidence text). The learner's real speech is usually 0.7-0.97.
OVER_TEACHER_MIN_PROBABILITY = 0.5


def is_unclear(probabilities: list[float]) -> bool:
    return bool(probabilities) and sum(probabilities) / len(probabilities) < (
        OVER_TEACHER_MIN_PROBABILITY
    )


def is_backchannel(heard: str) -> bool:
    """'Hi Emma', 'yeah', 'okay': a friendly reply over the teacher, not a request to stop."""
    heard_words = words_of(heard)
    if not heard_words or len(heard_words) > BACKCHANNEL_MAX_WORDS:
        return False
    if has_vietnamese_diacritics(heard):
        return False  # "ủa lộn", "khoan đã": short Vietnamese is usually a real request
    return not any(w in STOP_WORDS for w in heard_words)


DEBUG_AUDIO_KEEP_DAYS = 7


def prune_debug_audio(directory: Path | None, keep_days: float = DEBUG_AUDIO_KEEP_DAYS) -> int:
    """Delete debug recordings older than `keep_days`; returns how many were removed."""
    if directory is None or not directory.is_dir():
        return 0
    cutoff = datetime.now().timestamp() - keep_days * 86400
    removed = 0
    for path in directory.glob("*.wav"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError:
            log.warning("debug_audio.prune_failed", file=path.name)
    return removed


def save_wav(directory: Path, utterance_id: str, audio: Audio, sample_rate: int) -> Path | None:
    """Keep a learner utterance on this Mac for debugging turn-taking (never uploaded)."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{datetime.now():%Y%m%d-%H%M%S}-{utterance_id[:8]}.wav"
        with wave.open(str(path), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(sample_rate)
            f.writeframes(pcm16_bytes(np.asarray(audio, dtype=np.float32)))
        return path
    except OSError:
        log.exception("debug_audio.write_failed", directory=str(directory))
        return None
