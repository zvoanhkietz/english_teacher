"""PCM helpers (all audio inside the server is float32 mono unless named pcm16)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

Audio = npt.NDArray[np.float32]
STT_SAMPLE_RATE = 16000


def f32_from_bytes(payload: bytes) -> Audio:
    if len(payload) % 4:
        raise ValueError("float32 payload length must be a multiple of 4")
    return np.frombuffer(payload, dtype="<f4").astype(np.float32)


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
