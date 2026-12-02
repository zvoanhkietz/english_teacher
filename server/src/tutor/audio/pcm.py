"""PCM helpers (all audio inside the server is float32 mono unless named pcm16)."""

from __future__ import annotations

import io

import numpy as np
import numpy.typing as npt
import soundfile as sf
import soxr

Audio = npt.NDArray[np.float32]
STT_SAMPLE_RATE = 16000


def f32_from_bytes(payload: bytes) -> Audio:
    if len(payload) % 4:
        raise ValueError("float32 payload length must be a multiple of 4")
    return np.frombuffer(payload, dtype="<f4").astype(np.float32)


def opus_from_bytes(payload: bytes, max_seconds: float) -> Audio:
    """An Ogg Opus recording (how the app sends the learner's voice: a thirteenth of the raw
    samples) as float32 mono at the speech rate. Never reads more than `max_seconds`."""
    try:
        with sf.SoundFile(io.BytesIO(payload)) as file:
            if file.format != "OGG" or file.subtype != "OPUS":
                raise ValueError("not an Ogg Opus recording")
            rate = file.samplerate
            limit = int(max_seconds * rate)
            data = file.read(frames=limit + 1, dtype="float32", always_2d=True)
    except (sf.LibsndfileError, RuntimeError) as exc:
        raise ValueError(f"unreadable Opus recording: {exc}") from exc
    if len(data) > limit:
        raise ValueError("recording too long")
    mono = data.mean(axis=1)
    if rate != STT_SAMPLE_RATE:
        mono = soxr.resample(mono, rate, STT_SAMPLE_RATE)
    return np.ascontiguousarray(mono, dtype=np.float32)


def pcm16_bytes(audio: Audio) -> bytes:
    clipped = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


def seconds(audio: Audio, sample_rate: int = STT_SAMPLE_RATE) -> float:
    return len(audio) / sample_rate


def concat(chunks: tuple[Audio, ...]) -> Audio:
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    out: Audio = np.concatenate(chunks).astype(np.float32)
    return out
