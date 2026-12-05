"""What the app and the speech service send each other: contract v1.

The app (tutor/remote_speech.py) asks, the speech service (speech/server.py) answers, over HTTP on
the compose network. Both sides read this one file, so a change here redeploys both.

- audio in: mono float32, little-endian, 16 kHz (as the lesson holds it)
- her voice out: mono PCM16, `TTS_SAMPLE_RATE`
- a frame: a 4-byte little-endian length, that many bytes of JSON (the head), then raw bytes.
  The same shape as the lesson socket's binary frames (tutor/protocol.py encode_binary).
- her voice is a stream of parts: a 4-byte length, then one frame (head: the word timings, raw
  bytes: the audio). A head holding "error" ends a stream that failed half way.

Rules: fields are only ever added, never given a new meaning. A change that breaks the other side
gets a new number in `CONTRACT` and new paths (/v2/...).
"""

from __future__ import annotations

import json
import struct
from typing import Any

import numpy as np

from tutor.audio.pcm import Audio
from tutor.audio.pronunciation import PhoneScore, PronResult, WordScore
from tutor.audio.stt import SttResult, Word
from tutor.tts.base import TtsChunk, WordTiming

CONTRACT = 1
TTS_SAMPLE_RATE = 24000
VOICES = ("en", "vi")

MAX_HEAD_BYTES = 64 * 1024
# 60 s of 16 kHz float32: Whisper reads 30 s, the turn detector 8 s, a practice sentence 20 s
MAX_AUDIO_BYTES = 60 * 16000 * 4
# one part of her voice: a sentence is cut into parts of a second or two (48 kB per second)
MAX_PART_BYTES = 8 * 1024 * 1024

_LEN = struct.Struct("<I")


class WireError(ValueError):
    """What arrived is not what the contract says."""


class SpeechFailed(Exception):
    """The speech service said so itself: the model failed while answering."""


# ---------- frames ----------
def pack(head: dict[str, Any], payload: bytes = b"") -> bytes:
    raw = json.dumps(head, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > MAX_HEAD_BYTES:
        raise WireError("frame head too large")
    return _LEN.pack(len(raw)) + raw + payload


def unpack(frame: bytes) -> tuple[dict[str, Any], bytes]:
    if len(frame) < _LEN.size:
        raise WireError("frame too short")
    (head_len,) = _LEN.unpack_from(frame)
    end = _LEN.size + head_len
    if head_len > MAX_HEAD_BYTES or end > len(frame):
        raise WireError("bad frame head length")
    try:
        head = json.loads(frame[_LEN.size : end])
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WireError("frame head is not JSON") from exc
    if not isinstance(head, dict):
        raise WireError("frame head must be an object")
    return head, frame[end:]


# ---------- audio in ----------
def audio_to_bytes(audio: Audio) -> bytes:
    return np.ascontiguousarray(audio, dtype="<f4").tobytes()


def audio_from_bytes(payload: bytes) -> Audio:
    if len(payload) % 4 or len(payload) > MAX_AUDIO_BYTES:
        raise WireError("audio must be float32 samples, at most a minute of them")
    return np.frombuffer(payload, dtype="<f4").astype(np.float32)


# ---------- what was heard ----------
def stt_to_json(result: SttResult) -> dict[str, Any]:
    return {
        "text": result.text,
        "language": result.language,
        "language_prob": result.language_prob,
        "words": [[w.w, w.start, w.end, w.p] for w in result.words],
        "raw_text": result.raw_text,
        "drop_reason": result.drop_reason,
        "no_speech_prob": result.no_speech_prob,
        "avg_logprob": result.avg_logprob,
    }


def stt_from_json(data: Any) -> SttResult:
    try:
        return SttResult(
            str(data["text"]),
            str(data["language"]),
            float(data["language_prob"]),
            tuple(Word(str(w), float(a), float(b), float(p)) for w, a, b, p in data["words"]),
            raw_text=str(data.get("raw_text", "")),
            drop_reason=str(data.get("drop_reason", "")),
            no_speech_prob=_maybe_float(data.get("no_speech_prob")),
            avg_logprob=_maybe_float(data.get("avg_logprob")),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise WireError(f"not a transcript: {exc!r}") from exc


def _maybe_float(value: Any) -> float | None:
    return None if value is None else float(value)


# ---------- how clearly it was said ----------
def pron_to_json(result: PronResult | None) -> dict[str, Any]:
    if result is None:
        return {"result": None}
    words = [
        {"word": w.word, "phones": [[p.ipa, p.score, p.heard] for p in w.phones]}
        for w in result.words
    ]
    return {"result": {"text": result.text, "words": words}}


def pron_from_json(data: Any) -> PronResult | None:
    try:
        result = data["result"]
        if result is None:
            return None
        words = tuple(
            WordScore(
                str(w["word"]),
                tuple(PhoneScore(str(i), float(s), str(h)) for i, s, h in w["phones"]),
            )
            for w in result["words"]
        )
        return PronResult(str(result["text"]), words)
    except (KeyError, TypeError, ValueError) as exc:
        raise WireError(f"not a pronunciation result: {exc!r}") from exc


# ---------- her voice ----------
def chunk_to_frame(chunk: TtsChunk) -> bytes:
    words = [[w.word, w.start_ms, w.duration_ms] for w in chunk.words]
    return pack({"words": words}, chunk.pcm16)


def error_frame(message: str) -> bytes:
    return pack({"error": message[:500]})


def chunk_from_frame(frame: bytes) -> TtsChunk:
    head, pcm16 = unpack(frame)
    if "error" in head:
        raise SpeechFailed(str(head["error"]))
    try:
        words = tuple(WordTiming(str(w), int(a), int(d)) for w, a, d in head.get("words", ()))
    except (TypeError, ValueError) as exc:
        raise WireError(f"not word timings: {exc!r}") from exc
    return TtsChunk(pcm16, words)


def stream_part(frame: bytes) -> bytes:
    return _LEN.pack(len(frame)) + frame


class FrameReader:
    """Puts the stream's parts back together, whatever the size of the pieces they arrive in."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    @property
    def pending(self) -> int:
        """Bytes of a part that has not arrived whole (not 0 at the end: the stream was cut)."""
        return len(self._buffer)

    def feed(self, data: bytes) -> list[bytes]:
        self._buffer += data
        frames: list[bytes] = []
        while len(self._buffer) >= _LEN.size:
            (size,) = _LEN.unpack_from(self._buffer)
            if size > MAX_PART_BYTES:
                raise WireError("stream part too large")
            end = _LEN.size + size
            if len(self._buffer) < end:
                break
            frames.append(bytes(self._buffer[_LEN.size : end]))
            del self._buffer[:end]
        return frames
