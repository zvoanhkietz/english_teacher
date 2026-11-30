"""End-of-turn detection with pipecat Smart Turn v3.2 (ONNX, CPU). Mirrors upstream inference.py."""

from __future__ import annotations

from typing import Protocol

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from transformers import WhisperFeatureExtractor

from tutor.audio.pcm import Audio
from tutor.threading_utils import SingleThreadModel

WINDOW_SECONDS = 8
SAMPLE_RATE = 16000


class TurnDetector(Protocol):
    async def completion_probability(self, turn_audio: Audio) -> float: ...


def last_window(audio: Audio, seconds: int = WINDOW_SECONDS) -> Audio:
    """Keep the last N seconds; pad with zeros at the *beginning* (as upstream does)."""
    n = seconds * SAMPLE_RATE
    if len(audio) >= n:
        return audio[-n:]
    return np.pad(audio, (n - len(audio), 0))


class _SmartTurn:
    def __init__(self, repo: str, filename: str) -> None:
        path = hf_hub_download(repo, filename)
        so = ort.SessionOptions()
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(path, sess_options=so)
        self._features = WhisperFeatureExtractor(chunk_length=WINDOW_SECONDS)  # type: ignore[no-untyped-call]

    def predict(self, audio: Audio) -> float:
        inputs = self._features(
            last_window(audio.astype(np.float32)),
            sampling_rate=SAMPLE_RATE,
            return_tensors="np",
            padding="max_length",
            max_length=WINDOW_SECONDS * SAMPLE_RATE,
            truncation=True,
            do_normalize=True,
        )
        feats = inputs.input_features.squeeze(0).astype(np.float32)[None]
        out = self._session.run(None, {"input_features": feats})
        return float(out[0][0].item())


class SmartTurnDetector:
    def __init__(self, repo: str, filename: str) -> None:
        self._model = SingleThreadModel("turn", lambda: _warm(_SmartTurn(repo, filename)))

    def wait_loaded(self) -> None:
        self._model.wait_loaded()

    async def completion_probability(self, turn_audio: Audio) -> float:
        return await self._model.call(lambda m: m.predict(turn_audio))


def _warm(model: _SmartTurn) -> _SmartTurn:
    model.predict(np.zeros(SAMPLE_RATE, dtype=np.float32))
    return model
