"""Pre-download every model the teacher needs, so the first lesson starts quickly.

Usage (from server/):  uv run python ../scripts/download_models.py
"""

from __future__ import annotations

import sys

from huggingface_hub import hf_hub_download, snapshot_download

from tutor.config import Settings


def main() -> int:
    s = Settings(_env_file=None)
    print(f"whisper: {snapshot_download(s.stt_repo)}")
    print(f"smart-turn: {hf_hub_download(s.smart_turn_repo, s.smart_turn_file)}")
    kokoro_files = ["*.json", "*.pth", f"voices/{s.voice_en}.pt"]
    print(f"kokoro: {snapshot_download('hexgrad/Kokoro-82M', allow_patterns=kokoro_files)}")

    from vieneu import Vieneu

    Vieneu(precision="fp32")  # downloads its ONNX weights on first construction
    print("vieneu: ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
