"""GPU memory on the NVIDIA box (Docker on Windows): how much is kept, and how much is in use.

Measured on an RTX 3070 8 GB (2026-12-05, scratch probe): Whisper (MLX) 1.5 GB plus a buffer
cache MLX keeps for itself, 1.2-1.3 GB and growing; Kokoro 0.6 GB; VieNeu 1.3 GB; torch's own
cache on top. In one lesson the card reached 7.9 of 8 GB. Capping MLX's cache at 256 MB and
torch's expandable segments (compose.emma.yaml) brought a 20-turn run from 6.6 to 5.7 GB with no
measurable change in speed. On the Mac (unified memory) nothing here is switched on.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import structlog

log = structlog.get_logger(__name__)

MB = 2**20
LOG_EVERY_S = 60.0


def limit_mlx_cache(megabytes: int | None) -> None:
    """Cap the memory MLX keeps cached after use (TUTOR_MLX_CACHE_MB); None leaves MLX as is."""
    if megabytes is None:
        return
    import mlx.core as mx

    mx.set_cache_limit(megabytes * MB)
    log.info("gpu.mlx_cache_limited", mb=megabytes)


def snapshot() -> dict[str, int]:
    """The card's memory in MB: in use on the whole card, and what torch and MLX hold.
    Empty where there is no CUDA (the Mac) or the libraries are missing."""
    out: dict[str, int] = {}
    try:
        import torch

        if not torch.cuda.is_available():
            return out
        free, total = torch.cuda.mem_get_info()
        out["used_mb"] = (total - free) // MB
        out["total_mb"] = total // MB
        out["torch_reserved_mb"] = torch.cuda.memory_reserved() // MB
    except Exception:
        return out
    try:
        import mlx.core as mx

        out["mlx_active_mb"] = mx.get_active_memory() // MB
        out["mlx_cache_mb"] = mx.get_cache_memory() // MB
    except Exception:
        pass
    return out


async def log_while_teaching(
    lessons_now: Callable[[], int],
    every_s: float = LOG_EVERY_S,
    take: Callable[[], dict[str, Any]] = snapshot,
) -> None:
    """While lessons go on, write the card's memory to the log once every `every_s`."""
    while True:
        await asyncio.sleep(every_s)
        lessons = lessons_now()
        if lessons <= 0:
            continue
        numbers = take()
        if numbers:
            log.info("gpu.memory", lessons=lessons, **numbers)
