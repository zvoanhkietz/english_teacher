"""GPU memory: the MLX cache cap and the log of the card's memory while the models are asked
(speech/gpu_memory.py)."""

import asyncio
import sys
import types

import pytest
from structlog.testing import capture_logs

from tutor.speech import gpu_memory


def fake_mlx(monkeypatch):
    calls = []
    core = types.SimpleNamespace(set_cache_limit=calls.append)
    package = types.ModuleType("mlx")
    package.core = core
    monkeypatch.setitem(sys.modules, "mlx", package)
    monkeypatch.setitem(sys.modules, "mlx.core", core)
    return calls


def test_the_mlx_cache_is_capped_only_when_asked(monkeypatch):
    calls = fake_mlx(monkeypatch)
    gpu_memory.limit_mlx_cache(None)  # the Mac: MLX left as it is
    assert calls == []
    gpu_memory.limit_mlx_cache(256)
    assert calls == [256 * 2**20]


def test_without_cuda_there_is_nothing_to_report(monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    assert gpu_memory.snapshot() == {}


async def test_the_memory_is_logged_only_while_lessons_go_on():
    live = {"lessons": 0}
    taken = []

    def take():
        taken.append(1)
        return {"used_mb": 6000}

    task = asyncio.create_task(gpu_memory.log_while_teaching(lambda: live["lessons"], 0.01, take))
    with capture_logs() as logs:
        await asyncio.sleep(0.05)
        assert taken == []  # no lesson: the card is not even asked
        live["lessons"] = 2
        await asyncio.sleep(0.05)
    task.cancel()
    rows = [e for e in logs if e["event"] == "gpu.memory"]
    assert rows and rows[0]["used_mb"] == 6000 and rows[0]["lessons"] == 2
