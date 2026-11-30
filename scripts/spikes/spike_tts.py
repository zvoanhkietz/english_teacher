"""Spike 0.2 — Kokoro (English, word timings) and VieNeu (Vietnamese, streaming) latency.

Usage (from server/):  uv run python ../scripts/spikes/spike_tts.py OUT_DIR
Writes WAV files (and Kokoro word timings as JSON) to OUT_DIR for listening.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

EN_SENTENCES = [
    "Hi Kiet, it's so nice to see you today.",
    "Yesterday I went to the market and bought some fish.",
    "Good try! We say it makes me relax, with an s on makes.",
    "Tell me more about your favorite dish.",
    "What did you do last weekend?",
]
VI_SENTENCES = [
    "Không sao đâu, mình giải thích lại bằng tiếng Việt nhé.",
    "Từ market nghĩa là cái chợ, bạn thử nói lại câu đó bằng tiếng Anh xem.",
    "Relax nghĩa là thư giãn, cảm thấy thoải mái.",
]


def spike_kokoro(out: Path) -> None:
    from kokoro import KPipeline

    t = time.perf_counter()
    pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    list(pipeline("Warm up.", voice="af_heart"))
    print(f"[kokoro] load+warmup {time.perf_counter() - t:.1f}s")
    for i, text in enumerate(EN_SENTENCES):
        t0 = time.perf_counter()
        audio_parts, words = [], []
        offset = 0.0
        for r in pipeline(text, voice="af_heart", speed=1.0):
            audio = r.audio.numpy() if hasattr(r.audio, "numpy") else np.asarray(r.audio)
            for tok in r.tokens or []:
                if tok.start_ts is not None and tok.end_ts is not None:
                    words.append(
                        {
                            "w": tok.text,
                            "start": round(offset + tok.start_ts, 3),
                            "end": round(offset + tok.end_ts, 3),
                        }
                    )
            offset += len(audio) / 24000
            audio_parts.append(audio)
        dt = time.perf_counter() - t0
        audio = np.concatenate(audio_parts)
        sf.write(out / f"en_{i}.wav", audio, 24000)
        (out / f"en_{i}.json").write_text(json.dumps(words, ensure_ascii=False))
        print(
            f"[kokoro] {dt * 1000:.0f} ms for {len(audio) / 24000:.2f}s audio, "
            f"{len(words)} timed words, first={words[:2]}"
        )


def spike_vieneu(out: Path, precision: str) -> None:
    from vieneu import Vieneu

    t = time.perf_counter()
    tts = Vieneu(precision=precision)
    print(f"[vieneu:{precision}] load {time.perf_counter() - t:.1f}s")
    voices = tts.list_preset_voices()
    print(f"[vieneu:{precision}] {len(voices)} voices: {voices}")
    voice = voices[0][1] if voices and isinstance(voices[0], tuple) else None
    list(tts.infer_stream("Xin chào.", voice=voice))  # warm-up
    for i, text in enumerate(VI_SENTENCES):
        t0 = time.perf_counter()
        first = None
        chunks = []
        for chunk in tts.infer_stream(text, voice=voice):
            if first is None:
                first = time.perf_counter() - t0
            chunks.append(np.asarray(chunk, dtype=np.float32))
        total = time.perf_counter() - t0
        audio = np.concatenate(chunks)
        dur = len(audio) / 48000
        sf.write(out / f"vi_{precision}_{i}.wav", audio, 48000)
        print(
            f"[vieneu:{precision}] first={first * 1000:.0f} ms total={total:.2f}s "
            f"audio={dur:.2f}s RTF={total / dur:.2f}"
        )


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    spike_kokoro(out)
    spike_vieneu(out, "fp32")
    if "--int8" in sys.argv:
        spike_vieneu(out, "int8")
    print(f"WAVs in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
