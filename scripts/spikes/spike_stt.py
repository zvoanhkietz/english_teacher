"""Spike 0.3 — mlx-whisper latency, language ID and word probabilities.

Usage (from server/):  uv run python ../scripts/spikes/spike_stt.py WAV [WAV ...]
"""

from __future__ import annotations

import statistics
import sys
import time

import mlx_whisper
import numpy as np
import soundfile as sf
import soxr

MODEL = "mlx-community/whisper-large-v3-turbo"


def load_16k(path: str) -> np.ndarray:
    audio, sr = sf.read(path, dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return soxr.resample(audio, sr, 16000).astype(np.float32)


def main() -> int:
    t = time.perf_counter()
    mlx_whisper.transcribe(np.zeros(16000, dtype=np.float32), path_or_hf_repo=MODEL)
    print(f"load+warmup {time.perf_counter() - t:.1f}s")
    for path in sys.argv[1:]:
        audio = load_16k(path)
        times = []
        out: dict = {}
        for _ in range(4):
            t0 = time.perf_counter()
            out = mlx_whisper.transcribe(
                audio,
                path_or_hf_repo=MODEL,
                word_timestamps=True,
                condition_on_previous_text=False,
            )
            times.append(time.perf_counter() - t0)
        words = [w for s in out["segments"] for w in s.get("words", [])]
        low = [
            (w["word"].strip(), round(w["probability"], 2)) for w in words if w["probability"] < 0.6
        ]
        print(
            f"\n{path.split('/')[-1]}  audio={len(audio) / 16000:.1f}s  "
            f"median={statistics.median(times[1:]) * 1000:.0f} ms  lang={out['language']}"
        )
        print(f"  text: {out['text'].strip()}")
        print(f"  low-probability words: {low}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
